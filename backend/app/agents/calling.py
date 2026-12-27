"""Calling agent: checks the registry, plays the menu and reads the customer's choice."""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from langgraph.types import interrupt

from app.agents import messages, reader
from app.agents.types import DecisionType, Intent, Language, ReplyReading
from app.core.enums import CallOutcome
from app.database.postgres import get_session_factory
from app.graph.state import AgentError, CallState, Turn, service_day
from app.models import Visit
from app.services import call_records

_KEYS = {"1": Intent.CONFIRM, "2": Intent.CANCEL, "3": Intent.RESCHEDULE}

OUTCOMES = {
    Intent.CONFIRM: CallOutcome.CONFIRMED,
    Intent.CANCEL: CallOutcome.CANCELLED,
    Intent.RESCHEDULE: CallOutcome.RESCHEDULE_REQUESTED,
    Intent.DO_NOT_CALL: CallOutcome.DO_NOT_CALL,
    Intent.DECLINE: CallOutcome.UNCLEAR,
}
CHOICES = (Intent.CONFIRM, Intent.CANCEL, Intent.RESCHEDULE)
CALL_ENDED = ("no_answer", "hang_up")


def now() -> str:
    return datetime.now(UTC).isoformat()


def agent_says(text: str) -> Turn:
    return {"speaker": "agent", "text": text, "at": now()}


def customer_turn(last_input: dict[str, str]) -> Turn:
    value = last_input.get("value", "")
    if last_input["type"] == "no_answer":
        return {"speaker": "system", "text": "No answer", "at": now()}
    if last_input["type"] == "blocked":
        text = "No call: the number is on the do-not-call registry"
        return {"speaker": "system", "text": text, "at": now()}
    if last_input["type"] == "hang_up":
        return {"speaker": "system", "text": "The customer hung up", "at": now()}
    text = f"Pressed {value}" if last_input["type"] == "key" else value
    return {"speaker": "customer", "text": text, "at": now()}


def error(step: str, message: str) -> AgentError:
    return {"step": step, "message": message, "at": now()}


def reply_language(
    current: Literal["en", "hi"], reading: ReplyReading, text: str
) -> Literal["en", "hi"]:
    """Follow the customer's language, but not because of one short word such as "ok"."""
    if len(text.split()) < 4:
        return current
    return "en" if reading.language is Language.ENGLISH else "hi"


def check_registry(state: CallState) -> dict[str, Any]:
    """Never call a number on the do-not-call registry."""
    with get_session_factory()() as session:
        visit = session.get_one(Visit, uuid.UUID(state["visit_id"]))
        blocked = call_records.is_do_not_call(session, visit.customer)
    if not blocked:
        return {"call_status": "in_progress"}
    reason = "The number is on the do-not-call registry, so no call was made"
    call_records.log_decision(
        state, "registry", agent="calling", decision=DecisionType.DO_NOT_CALL, reason=reason
    )
    return {"call_status": "not_called", "decision_reason": reason}


def play_menu(state: CallState) -> dict[str, Any]:
    text = messages.say(state["conversation_language"], "menu")
    return {"conversation_history": [agent_says(text)]}


def wait_for_key(state: CallState) -> dict[str, Any]:
    """Pause until the customer responds. Nothing else happens here, as this step runs again."""
    last_input = interrupt({"expects": "key"})
    return {"last_input": last_input, "conversation_history": [customer_turn(last_input)]}


def read_key(state: CallState) -> dict[str, Any]:
    kind, value = state["last_input"]["type"], state["last_input"].get("value", "")
    sequence = state.get("responses", 0) + 1
    language = state["conversation_language"]
    update: dict[str, Any] = {"responses": sequence}
    method = "rules"
    intent: Intent | None = None

    if kind == "key":
        intent = _KEYS.get(value)
        reason = f"The customer pressed {value}"
        outcome = OUTCOMES[intent] if intent else CallOutcome.INVALID_KEY
    elif kind in CALL_ENDED:
        reason, outcome = "The customer did not choose an option", CallOutcome.NO_ANSWER
    else:
        saved_as = f"{state['call_session_id']}:{sequence}"
        reading = reader.read_reply(value, "menu", service_day(state), state["visit_id"], saved_as)
        method = reading.method
        call_records.save_extraction(
            state,
            sequence,
            value,
            reading.details.model_dump(mode="json"),
            method,
            **reading.to_document(),
        )
        update["model_failure"] = reading.error
        intent = reading.details.intent
        reason = "The customer spoke instead of pressing a key"
        outcome = OUTCOMES[intent] if intent else CallOutcome.UNCLEAR
        language = reply_language(language, reading.details, value)
        update["safety_risk"] = reading.details.safety_risk
        update["new_location"] = reading.details.new_location
        update["other_request"] = reading.details.other_request
        update["cancels_and_rearranges"] = reading.details.cancels_and_rearranges
        update["refuses_service"] = reading.details.refuses_service
        # "Yes, but at 10" must not be taken as a yes to the booked time.
        spoken = reading.details.model_dump(mode="json")
        update |= {
            name: spoken[name]
            for name in ("preferred_time_slot", "possible_slots", "time_is_vague")
        }
        update["requested_day"] = spoken["preferred_date"]
        if question := reading.details.question:
            update["questions"] = [*state.get("questions", []), question]
            if method == "language_model":
                english = reading.details.question_in_english
                update["pending_question"] = {"said": question, "english": english}
        if reading.error:
            update["errors"] = [error("read_key", reading.error)]

    with get_session_factory().begin() as session:
        call_records.save_response(
            session,
            state,
            sequence,
            outcome,
            key_pressed=value if kind == "key" else None,
            reply_text=value if kind == "text" else None,
        )
    call_records.log_decision(
        state,
        f"response-{sequence}",
        agent="calling",
        decision=outcome.value,
        reason=reason,
        method=method,
    )

    update |= {"intent": intent.value if intent else None, "conversation_language": language}
    if intent and intent in CHOICES:
        update["customer_choice"] = intent.value
    elif intent is None and kind not in CALL_ENDED and not _is_request(update):
        update["invalid_attempts"] = state.get("invalid_attempts", 0) + 1
    if intent in (Intent.CONFIRM, Intent.RESCHEDULE) and not update.get("safety_risk"):
        text = messages.say(language, f"chose_{intent}")
        update["conversation_history"] = [agent_says(text)]
    return update


def _is_request(state: Any) -> bool:
    return bool(
        state.get("new_location")
        or state.get("other_request")
        or state.get("cancels_and_rearranges")
        or state.get("model_failure")
    )


def after_registry(state: CallState) -> str:
    return "end" if state["call_status"] == "not_called" else "play_menu"


def after_key(state: CallState) -> str:
    """A yes or a new time needs details. Everything else goes straight to the decision agent."""
    if state["last_input"]["type"] in CALL_ENDED or state.get("safety_risk"):
        return "decide"
    if state.get("pending_question"):
        return "answer_question"
    if _is_request(state):
        return "decide"
    if state["intent"] in (Intent.CONFIRM, Intent.RESCHEDULE):
        return "ask_details"
    return "decide"
