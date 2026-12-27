"""Read conversations and agent activity from MongoDB, with names from PostgreSQL."""

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import ConnectionFailure
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.agents.budget import get_usage
from app.agents.model import get_chat_model
from app.core.config import Settings
from app.core.enums import ReviewStage
from app.database.mongo import (
    AGENT_DECISION_LOGS,
    CALL_TRANSCRIPTS,
    EXTRACTED_CUSTOMER_DETAILS,
    Document,
    get_mongo_database,
)
from app.graph.workflow import AGENT_OF_STEP
from app.models import HumanEscalation, Visit
from app.schemas.calls import (
    AgentDecisionOut,
    AgentInfo,
    AgentStatusOut,
    ConversationOut,
)


def list_conversations(session: Session, limit: int, *, active: bool) -> list[ConversationOut]:
    """The latest calls, or with active only those in which the customer can say something."""
    documents = _latest(CALL_TRANSCRIPTS, limit, _active_calls(session) if active else {})
    names = _names(session, documents)
    # Later replies overwrite earlier ones, which leaves the most complete details of each call.
    calls = [document["call_session_id"] for document in documents]
    found = get_mongo_database()[EXTRACTED_CUSTOMER_DETAILS].find(
        {"call_session_id": {"$in": calls}}
    )
    extractions = {item["call_session_id"]: item for item in found.sort("created_at")}
    return [
        ConversationOut.model_validate(
            {
                **document,
                **names[document["visit_id"]],
                "call_id": document["call_session_id"],
                "customer_choice": document.get("customer_choice"),
                "extracted_details": extraction.get("extracted"),
                "extraction_method": extraction.get("method"),
            }
        )
        for document in documents
        for extraction in [extractions.get(document["call_session_id"], {})]
    ]


def list_decisions(session: Session, limit: int) -> list[AgentDecisionOut]:
    documents = _latest(AGENT_DECISION_LOGS, limit)
    names = _names(session, documents)
    return [
        AgentDecisionOut.model_validate(
            {
                **document,
                **names[document["visit_id"]],
                "id": str(document["_id"]),
                "call_id": document["call_session_id"],
                "method": document.get("method"),
            }
        )
        for document in documents
    ]


def get_transcripts(call_ids: list[uuid.UUID]) -> dict[str, Document]:
    """The transcript of each call. Empty when MongoDB is down.

    Open cases must stay visible then, even without their conversations.
    """
    query = {"call_session_id": {"$in": [str(call_id) for call_id in call_ids]}}
    try:
        documents = list(get_mongo_database()[CALL_TRANSCRIPTS].find(query))
    except ConnectionFailure:
        return {}
    return {document["call_session_id"]: document for document in documents}


def get_agent_status(settings: Settings) -> AgentStatusOut:
    model = get_chat_model()
    usage = get_usage()
    note = usage.paused if model else "No language model is configured"
    groups = get_mongo_database()[CALL_TRANSCRIPTS].aggregate(
        [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
    )
    return AgentStatusOut(
        mode="language_model" if model else "deterministic_fallback",
        provider=settings.llm_provider if model else None,
        model=settings.llm_model if model else None,
        note=note,
        requests_used=usage.used,
        requests_allowed=usage.limit,
        tracing=settings.langsmith_configured,
        agents=[
            AgentInfo(
                name=name,
                # The decision agent follows fixed rules only.
                uses_language_model=model is not None and name != "decision",
                steps=[step for step, agent in AGENT_OF_STEP.items() if agent == name],
            )
            for name in ("calling", "detail", "decision")
        ],
        calls_by_status={group["_id"]: group["count"] for group in groups},
    )


def _active_calls(session: Session) -> Document:
    """Cases in PostgreSQL count too, as their transcript is saved last and can be behind."""
    pending = session.scalars(
        select(HumanEscalation.call_session_id).where(
            HumanEscalation.stage == ReviewStage.PENDING_CUSTOMER_ACCEPTANCE,
            HumanEscalation.call_session_id.is_not(None),
        )
    )
    return {
        "$or": [
            {"status": {"$in": ["in_progress", "calling_back"]}},
            {"call_session_id": {"$in": [str(call_id) for call_id in pending]}},
        ]
    }


def _latest(collection: str, limit: int, query: Document | None = None) -> list[Document]:
    found = get_mongo_database()[collection].find(query or {})
    return list(found.sort("created_at", DESCENDING).limit(limit))


def _names(session: Session, documents: list[Document]) -> dict[str | None, dict[str, Any]]:
    ids = {document.get("visit_id") for document in documents}
    rows = session.scalars(
        select(Visit)
        .where(Visit.id.in_([uuid.UUID(value) for value in ids if value]))
        .options(joinedload(Visit.customer))
    )
    visits = {str(visit.id): visit for visit in rows}
    return {
        value: {
            "visit_reference": visits[value].reference if value in visits else None,
            "customer_name": visits[value].customer.full_name if value in visits else None,
        }
        for value in ids
    }
