"""Limit the requests to the language model, so the free allowance is never exceeded.

Each request takes its place in one MongoDB document before it is sent, in a single atomic step.
The document survives restarts and -ResetDemo. If it cannot be read or written, nothing is sent.
"""

import uuid
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from pymongo import ReturnDocument, WriteConcern
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.config import get_settings
from app.database.mongo import Document, get_mongo_database

logger = structlog.get_logger(__name__)

# Kept apart from the four collections that hold customer data
MODEL_USAGE = "model_usage"
_ID = "requests"
_DAY = timedelta(hours=24)
_MINUTE = timedelta(seconds=60)
# Stop when the provider says that this few are left, as the key may also be used elsewhere.
_RESERVE = 10


class BudgetError(Exception):
    """No request may be sent now."""

    def __init__(self, message: str, *, retry_at: datetime | None = None) -> None:
        super().__init__(message)
        self.retry_at = retry_at


@dataclass(frozen=True, slots=True)
class Usage:
    used: int
    limit: int
    # Why no request can be sent now, if so
    paused: str | None


def reserve(purpose: str) -> str:
    """Take one place, or raise. A place is never given back, also when the request fails."""
    settings = get_settings()
    now, entry_id = datetime.now(UTC), uuid.uuid4().hex
    entry = {"id": entry_id, "at": now, "purpose": purpose, "tokens": 0}
    recent = _since("$entries", now - _DAY)
    allowed = {
        "$and": [
            {"$lt": [{"$size": "$entries"}, settings.llm_daily_request_budget]},
            {
                "$lt": [
                    {"$size": _since("$entries", now - _MINUTE)},
                    settings.llm_requests_per_minute,
                ]
            },
            {"$lte": [{"$ifNull": ["$paused_until", now]}, now]},
            {
                "$eq": [
                    {"$ifNull": ["$provider_limit", settings.llm_provider_daily_limit]},
                    settings.llm_provider_daily_limit,
                ]
            },
        ]
    }
    added = {"$cond": [allowed, {"$concatArrays": ["$entries", [entry]]}, "$entries"]}
    try:
        usage = _usage()
        with suppress(DuplicateKeyError):  # Another request created it at the same moment
            usage.update_one({"_id": _ID}, {"$setOnInsert": {"entries": []}}, upsert=True)
        document = usage.find_one_and_update(
            {"_id": _ID},
            [{"$set": {"entries": recent}}, {"$set": {"entries": added}}],
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as exc:
        raise BudgetError("The request budget cannot be read, so nothing is sent") from exc
    if document and any(item["id"] == entry_id for item in document["entries"]):
        return entry_id
    raise _refusal(document or {}, now)


def record_tokens(entry_id: str, tokens: int) -> None:
    """Add what a request used. Losing this number does not matter for the limits."""
    try:
        _usage().update_one(
            {"_id": _ID, "entries.id": entry_id}, {"$set": {"entries.$.tokens": tokens}}
        )
    except PyMongoError:
        logger.warning("token_usage_not_saved")


def pause(seconds: float, reason: str) -> None:
    """Stop requests for a while, because the provider asked for it."""
    until = datetime.now(UTC) + timedelta(seconds=seconds)
    _save({"paused_until": until, "paused_reason": reason})
    logger.warning("model_paused", seconds=round(seconds), reason=reason)


def note_provider_limits(limit: int | None, remaining: int | None, reset: float | None) -> None:
    """Compare what the provider reports with what the free plan allows.

    Another daily limit, or none, can mean a paid plan. Requests then stop until someone has
    checked the account and corrected LLM_PROVIDER_DAILY_LIMIT.
    """
    _save({"provider_limit": limit if limit is not None else 0})
    if limit != get_settings().llm_provider_daily_limit:
        logger.error("unexpected_provider_limit", limit=limit)
    if remaining is not None and remaining <= _RESERVE:
        pause(reset or 3600, "Almost no free requests are left at the provider")


def get_usage() -> Usage:
    """For the dashboard. Never raises."""
    settings, now = get_settings(), datetime.now(UTC)
    limit = settings.llm_daily_request_budget
    try:
        document = _usage().find_one({"_id": _ID}) or {"entries": []}
    except PyMongoError:
        return Usage(limit, limit, "The request budget cannot be read")
    used = sum(item["at"] > now - _DAY for item in document["entries"])
    paused = _why_not(document, now)
    if used >= limit:
        paused = paused or "The daily request budget is used up"
    return Usage(used, limit, paused)


def _usage() -> Collection[Document]:
    safe = WriteConcern(w=1, j=True)
    return get_mongo_database().get_collection(MODEL_USAGE, write_concern=safe)


def _save(values: Document) -> None:
    try:
        _usage().update_one({"_id": _ID}, {"$set": values}, upsert=True)
    except PyMongoError as exc:
        # The next reservation reads the same document, so it fails too and nothing is sent.
        logger.error("model_usage_not_saved", error=type(exc).__name__)


def _since(entries: str, start: datetime) -> dict[str, Any]:
    kept = {"$filter": {"input": entries, "cond": {"$gt": ["$$this.at", start]}}}
    return {"$ifNull": [kept, []]}


def _why_not(document: Document, now: datetime) -> str | None:
    limit = document.get("provider_limit")
    expected = get_settings().llm_provider_daily_limit
    if limit is not None and limit != expected:
        reported = f"a daily limit of {limit}" if limit else "no daily limit"
        return f"The provider reports {reported}, not {expected}. Check that the plan is free"
    until = document.get("paused_until")
    if until and until > now:
        return f"{document.get('paused_reason', 'Paused')}, until {until:%d %b %H:%M}"
    return None


def _refusal(document: Document, now: datetime) -> BudgetError:
    if why := _why_not(document, now):
        return BudgetError(why, retry_at=document.get("paused_until"))
    times = sorted(item["at"] for item in document.get("entries", []))
    settings = get_settings()
    if len(times) >= settings.llm_daily_request_budget:
        budget = settings.llm_daily_request_budget
        message = f"The budget of {budget} requests in 24 hours is used up"
        return BudgetError(message, retry_at=times[0] + _DAY)
    first = [at for at in times if at > now - _MINUTE]
    message = f"More than {settings.llm_requests_per_minute} requests in one minute"
    return BudgetError(message, retry_at=first[0] + _MINUTE if first else None)
