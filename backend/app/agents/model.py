"""The language model, if one is configured, and structured answers from it.

Every request goes through ask_model, which respects the budget and repeats at most once. Only the
free plan of Groq is supported, and there is no other provider or model to fall back to.
"""

import os
import re
import time
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any, TypeVar

import httpx
import structlog
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from pydantic import BaseModel

from app.agents import budget
from app.agents.budget import BudgetError
from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

MAX_ATTEMPTS = 2
MAX_WAIT_SECONDS = 5.0
MAX_ANSWER_TOKENS = 700
# The key or the model is wrong, so asking again cannot help.
_PERMANENT = (401, 403, 404)

Answer = TypeVar("Answer", bound=BaseModel)


class ModelError(Exception):
    """The model gave no usable answer. The case then goes to a person."""


@lru_cache
def get_chat_model() -> BaseChatModel | None:
    """Return the configured model, or None when the rule-based reader must be used."""
    settings = get_settings()
    if not settings.llm_configured:
        return None
    return ChatGroq(
        model_name=settings.llm_model,
        api_key=settings.llm_api_key,
        temperature=0,
        max_tokens=MAX_ANSWER_TOKENS,
        timeout=settings.llm_timeout_seconds,
        # Repeating is decided in ask_model, where it is counted.
        max_retries=0,
        reasoning_effort=settings.llm_reasoning_effort,
        reasoning_format="hidden",
        http_client=httpx.Client(event_hooks={"response": [_read_limits]}),
    )


def ask_model(
    model: BaseChatModel, messages: list[BaseMessage], answer_type: type[Answer], purpose: str
) -> Answer:
    """Get a validated answer. After a failure that may pass, ask once more."""
    structured = model.with_structured_output(answer_type, method="json_schema", include_raw=True)
    messages, problem = describe_form(messages, answer_type), ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        entry_id = _reserve(purpose)
        started = time.monotonic()
        try:
            result = structured.invoke(messages)
        except Exception as exc:
            # The type and the status say enough. The text could repeat what the customer said.
            problem, wait = _explain(exc)
            _log(purpose, attempt, started, problem=problem)
            if wait is None or attempt == MAX_ATTEMPTS:
                break
            _wait(wait)
            continue
        answer, problem = _unpack(result, answer_type)
        _log(purpose, attempt, started, raw=_raw(result), problem=problem)
        budget.record_tokens(entry_id, _tokens(_raw(result)))
        if answer is not None:
            return answer
        messages = [*messages, HumanMessage(f"That failed ({problem}). Fill in the form again.")]
    raise ModelError(problem)


def describe_form(messages: list[BaseMessage], answer_type: type[BaseModel]) -> list[BaseMessage]:
    """Add the fields to the instructions, because the provider does not show the form itself."""
    schema = answer_type.model_json_schema()
    kinds = schema.get("$defs", {})
    lines = [
        f"- {name} ({_kind(field, kinds)})" + (f": {text}" if (text := _text(field)) else "")
        for name, field in schema["properties"].items()
    ]
    form = "Answer with one JSON object that has every one of these fields:\n" + "\n".join(lines)
    return [SystemMessage(f"{messages[0].content}\n\n{form}"), *messages[1:]]


def _kind(field: dict[str, Any], kinds: dict[str, Any]) -> str:
    """Describe the values that a field accepts, such as "morning | evening | null"."""
    if "$ref" in field:
        return _kind(kinds[field["$ref"].rsplit("/", 1)[-1]], kinds)
    if "anyOf" in field:
        return " | ".join(_kind(option, kinds) for option in field["anyOf"])
    if "enum" in field:
        return " | ".join(field["enum"])
    if field.get("type") == "array":
        return f"list of {_kind(field['items'], kinds)}"
    if "format" in field:
        return "YYYY-MM-DD" if field["format"] == "date" else str(field["format"])
    return str(field.get("type", "any"))


def _text(field: dict[str, Any]) -> str:
    return str(field.get("description", ""))


def _reserve(purpose: str) -> str:
    """Take a place in the budget. A short wait for the limit per minute is acceptable."""
    try:
        return budget.reserve(purpose)
    except BudgetError as exc:
        wait = (exc.retry_at - datetime.now(UTC)).total_seconds() if exc.retry_at else None
        if wait is None or wait > MAX_WAIT_SECONDS:
            raise ModelError(str(exc)) from exc
    _wait(max(wait, 0) + 0.05)
    try:
        return budget.reserve(purpose)
    except BudgetError as exc:
        raise ModelError(str(exc)) from exc


def _wait(seconds: float) -> None:
    time.sleep(seconds)


def _explain(exc: Exception) -> tuple[str, float | None]:
    """What went wrong, and how long to wait before asking once more. None means do not repeat."""
    name, status = type(exc).__name__, getattr(exc, "status_code", None)
    if status is None:
        return name, 1.0
    problem = f"{name}, status {status}"
    if status == 429:
        headers = getattr(getattr(exc, "response", None), "headers", {})
        wait = _seconds(headers.get("retry-after")) or 60.0
        if wait <= MAX_WAIT_SECONDS:
            return problem, wait
        budget.pause(wait, "The free limit of the provider is reached")
        return problem, None
    if status in _PERMANENT:
        budget.pause(3600, f"The provider refused the key or the model (status {status})")
        return problem, None
    return problem, 1.0


def _unpack(result: Any, answer_type: type[Answer]) -> tuple[Answer | None, str]:
    if isinstance(result, dict) and "parsed" in result:
        if error := result.get("parsing_error"):
            return None, f"the answer did not fit the form: {type(error).__name__}"
        result = result["parsed"]
    if isinstance(result, answer_type):
        if not result.model_fields_set:
            return None, "the form was empty"
        return result, ""
    return None, "the answer did not use the required form"


def _raw(result: Any) -> Any:
    return result.get("raw") if isinstance(result, dict) else None


def _tokens(raw: Any) -> int:
    return int((getattr(raw, "usage_metadata", None) or {}).get("total_tokens", 0))


def _log(purpose: str, attempt: int, started: float, *, problem: str, raw: Any = None) -> None:
    metadata = getattr(raw, "response_metadata", None) or {}
    logger.info(
        "model_request",
        purpose=purpose,
        attempt=attempt,
        seconds=round(time.monotonic() - started, 2),
        finish_reason=metadata.get("finish_reason"),
        tokens=_tokens(raw),
        problem=problem or None,
    )


def _read_limits(response: httpx.Response) -> None:
    """The provider reports the daily limit of the plan with every answer."""
    if response.status_code != 200:
        return
    headers = response.headers
    budget.note_provider_limits(
        _number(headers.get("x-ratelimit-limit-requests")),
        _number(headers.get("x-ratelimit-remaining-requests")),
        _seconds(headers.get("x-ratelimit-reset-requests")),
    )


def _number(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def _seconds(value: str | None) -> float | None:
    """Read "7", "7.66s", "2m59.56s" or "1h2m3s"."""
    if not value:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", value):
        return float(value)
    units = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}
    parts = re.findall(r"(\d+(?:\.\d+)?)(ms|[smhd])", value)
    return sum(float(number) * units[unit] for number, unit in parts) if parts else None


def configure_tracing(settings: Settings) -> None:
    """LangSmith reads environment variables, and values in .env do not get there by themselves."""
    os.environ["LANGSMITH_TRACING"] = "true" if settings.langsmith_configured else "false"
    if settings.langsmith_configured:
        os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
