"""Detail agent: asks for the problem, landmark and time, and turns the replies into JSON."""

import uuid
from typing import Any, Literal

from langgraph.types import interrupt

from app.agents import messages, reader
from app.agents.calling import (
    CALL_ENDED,
    CHOICES,
    OUTCOMES,
    after_key,
    agent_says,
    customer_turn,
    error,
    reply_language,
)
from app.agents.types import ExtractedDetails, Intent, ReplyReading
from app.core.enums import CallOutcome, Priority
from app.database.postgres import get_session_factory
from app.graph.state import CallState, service_day
from app.models import Visit
from app.rag import answer as rag
from app.services import call_records
from app.services.scheduling import free_slots

# Below this, a reply is not used and the question is asked again.
MIN_CONFIDENCE = 0.5
MAX_FOLLOW_UPS = 2

Question = Literal["all", "problem", "landmark", "time"]
_FIELDS: dict[Question, str] = {
    "problem": "problem_description",
    "landmark": "address_landmark",
    "time": "preferred_time_slot",
}


def missing_fields(state: CallState) -> list[str]:
    """Details still unknown. A customer who keeps the visit does not have to name a time."""
    details = state.get("extracted_details", {})
    missing = [name for name in _FIELDS.values() if not details.get(name)]
    confirmed = state.get("customer_choice") == Intent.CONFIRM.value
    if confirmed and not state.get("possible_slots") and "preferred_time_slot" in missing:
        missing.remove("preferred_time_slot")
    return missing


def next_question(state: CallState) -> Question | None:
    """What to ask next, or None when everything is known or was asked often enough."""
    asked = state.get("times_asked", {})
    if not asked:
        return "all"
    missing = missing_fields(state)
    if sum(asked.values()) == 1 and len(missing) == 3 and _confidence(state) < MIN_CONFIDENCE:
        return "all"  # Nothing at all was understood
    # A time that is vague, or that the agent did not offer, goes to the executive. Asking again
    # would only annoy the customer.
    time_is_for_executive = (
        state.get("time_is_vague") or state.get("possible_slots") or _wants_another_day(state)
    )
    questions: tuple[Question, ...] = ("time", "problem", "landmark")
    for question in questions:
        if question == "time" and time_is_for_executive:
            continue
        if _FIELDS[question] in missing and asked.get(question, 0) < MAX_FOLLOW_UPS:
            return question
    return None


def _confidence(state: CallState) -> float:
    return float(state.get("extracted_details", {}).get("confidence", 0))


def _wants_another_day(state: CallState) -> bool:
    day = state.get("requested_day")
    return day is not None and day != service_day(state).isoformat()


def ask_details(state: CallState) -> dict[str, Any]:
    question = next_question(state)
    assert question is not None  # The routing below comes here only when something is left to ask
    language, asked = state["conversation_language"], state.get("times_asked", {})
    with get_session_factory()() as session:
        visit = session.get_one(Visit, uuid.UUID(state["visit_id"]))
        appliance = messages.appliance(language, visit.appliance_type)
        current = messages.period(language, visit.starts_at.time(), visit.ends_at.time())
        free = free_slots(session, visit, service_day(state))

    key = f"ask_all_{state['customer_choice']}" if question == "all" else f"ask_{question}"
    slots = messages.slot_list(language, free)
    text = messages.say(language, key, appliance=appliance, period=current, slots=slots)
    if asked.get(question):
        text = f"{messages.say(language, 'not_understood')} {text}"
    update: dict[str, Any] = {
        "asking": question,
        "times_asked": {**asked, question: asked.get(question, 0) + 1},
        "conversation_history": [agent_says(text)],
    }
    if key in ("ask_all_reschedule", "ask_time"):
        update["offered_slots"] = [code.value for code in free]
    return update


def wait_for_reply(state: CallState) -> dict[str, Any]:
    """Pause until the customer responds. Nothing else happens here, as this step runs again."""
    last_input = interrupt({"expects": "reply"})
    return {"last_input": last_input, "conversation_history": [customer_turn(last_input)]}


def read_details(state: CallState) -> dict[str, Any]:
    if state["last_input"]["type"] in CALL_ENDED:
        return {}
    text = state["last_input"]["value"]
    sequence = state.get("responses", 0) + 1
    saved_as = f"{state['call_session_id']}:{sequence}"
    reading = reader.read_reply(
        text, state["asking"], service_day(state), state["visit_id"], saved_as
    )
    new = reading.details

    update: dict[str, Any] = {
        "responses": sequence,
        "conversation_language": reply_language(state["conversation_language"], new, text),
        **merge(state, new),
        "model_failure": reading.error,
    }
    if reading.method == "rules" and state["asking"] == "landmark":
        # Naming a place says nothing about how well the earlier replies were understood.
        details = update["extracted_details"]
        details["confidence"] = min(_confidence(state), details["confidence"])
    after: CallState = {**state, **update}  # type: ignore[typeddict-item]
    update["extracted_details"]["missing_fields"] = missing_fields(after)

    call_records.save_extraction(
        state,
        sequence,
        text,
        {**update["extracted_details"], "reply": _reply_only(new)},
        reading.method,
        **reading.to_document(),
    )
    with get_session_factory().begin() as session:
        call_records.save_response(session, state, sequence, _outcome(after, new), reply_text=text)
    call_records.log_decision(
        state,
        f"response-{sequence}",
        agent="detail",
        decision="DETAILS_EXTRACTED" if new.confidence >= MIN_CONFIDENCE else "NOT_UNDERSTOOD",
        reason=reading.error or _describe(new, update["extracted_details"]["missing_fields"]),
        method=reading.method,
        confidence=new.confidence,
        model_failure=reading.error,
    )
    if reading.error:
        update["errors"] = [error("read_details", reading.error)]
    if new.question and reading.method == "language_model" and not new.safety_risk:
        update["pending_question"] = {"said": new.question, "english": new.question_in_english}
    elif new.question and not new.safety_risk:
        update["conversation_history"] = [
            agent_says(messages.say(update["conversation_language"], "question_noted"))
        ]
    return update


def answer_question(state: CallState) -> dict[str, Any]:
    """Answer from the approved FAQ and price list, or say that a person must answer."""
    assert state["pending_question"]
    said, english = state["pending_question"]["said"] or "", state["pending_question"]["english"]
    language = state["conversation_language"]
    key = f"{state['call_session_id']}:question-{state['responses']}"
    log = call_records.find_question(key)
    if log is None:
        with get_session_factory()() as session:
            booked = session.get_one(Visit, uuid.UUID(state["visit_id"])).appliance_type
        result = rag.answer_question(said, english, language, booked, state["visit_id"])
        log = call_records.save_question(
            key,
            state,
            said,
            question_in_english=english,
            language=language,
            answered=result.answer is not None,
            answer=result.answer,
            entries=result.entry_ids,
            score=result.score,
            reason=result.reason,
        )
    answer: str | None = log["answer"]
    call_records.log_decision(
        state,
        f"question-{state['responses']}",
        agent="detail",
        decision="QUESTION_ANSWERED" if answer else "QUESTION_PASSED_ON",
        reason=f"From the approved list: {', '.join(log['entries'])}" if answer else log["reason"],
        method="language_model" if answer else "rules",
    )
    if not answer:
        text = messages.say(language, "question_noted")
        return {"pending_question": None, "conversation_history": [agent_says(text)]}
    text = f"{answer} {messages.say(language, 'faq_sample')}"
    return {
        "pending_question": None,
        "rag_answer": answer,
        # An answered question needs no person any more.
        "questions": state.get("questions", [])[:-1],
        "conversation_history": [agent_says(text)],
    }


def after_question(state: CallState) -> str:
    """Return to where the question interrupted the conversation."""
    return after_reply(state) if state.get("asking") else after_key(state)


def merge(state: CallState, new: ReplyReading) -> dict[str, Any]:
    """Combine a reply with what is known. Later answers win, and nothing is filled in by us."""
    details = {
        **ExtractedDetails().model_dump(mode="json"),
        # The customer may have named a time instead of pressing a key.
        "preferred_time_slot": state.get("preferred_time_slot"),
        **state.get("extracted_details", {}),
    }
    understood = new.confidence >= MIN_CONFIDENCE
    values = new.model_dump(mode="json")
    if understood:
        for name in ("appliance_type", "problem_description", "address_landmark"):
            details[name] = values[name] or details[name]
    details |= {
        "language": values["language"],
        "confidence": values["confidence"],
        "requires_human": details["requires_human"] or new.requires_human or new.safety_risk,
        "urgency_level": _higher(details["urgency_level"], values["urgency_level"]),
    }

    choice = state.get("customer_choice")
    offered = state.get("offered_slots", [])
    agrees = new.intent is Intent.CONFIRM and choice == Intent.RESCHEDULE.value
    if agrees and not new.preferred_time_slot and not new.keeps_booked_time and len(offered) == 1:
        # "Yes" to the only time on offer
        values["preferred_time_slot"] = offered[0]
    gives_time = bool(values["preferred_time_slot"] or new.possible_slots or new.time_is_vague)
    if new.intent in CHOICES and (not agrees or new.keeps_booked_time):
        # After pressing 3, a plain "yes" answers the question. It does not undo the request.
        choice = new.intent.value  # type: ignore[assignment]
    if gives_time or new.intent is Intent.RESCHEDULE or new.keeps_booked_time:
        details["preferred_time_slot"] = values["preferred_time_slot"]

    questions = state.get("questions", [])
    return {
        "customer_choice": choice,
        "intent": values["intent"] or state.get("intent"),
        "extracted_details": details,
        "appliance_problem": details["problem_description"],
        "address_landmark": details["address_landmark"],
        "preferred_time_slot": details["preferred_time_slot"],
        "urgency_level": details["urgency_level"],
        "possible_slots": values["possible_slots"]
        if gives_time or new.keeps_booked_time
        else state.get("possible_slots", []),
        "time_is_vague": new.time_is_vague if gives_time else state.get("time_is_vague", False),
        "requested_day": values["preferred_date"] or state.get("requested_day"),
        "safety_risk": new.safety_risk or state.get("safety_risk", False),
        "questions": [*questions, new.question] if new.question else questions,
        "new_location": new.new_location or state.get("new_location"),
        "other_request": new.other_request or state.get("other_request"),
        "cancels_and_rearranges": new.cancels_and_rearranges
        or state.get("cancels_and_rearranges", False),
        "refuses_service": new.refuses_service,
    }


def _higher(old: str, new: str) -> str:
    order = [Priority.NORMAL, Priority.HIGH, Priority.URGENT]
    return max(old, new, key=lambda level: order.index(Priority(level)))


def _reply_only(new: ReplyReading) -> dict[str, Any]:
    """The parts of the reading that are not in the combined details."""
    return new.model_dump(mode="json", exclude=set(ExtractedDetails.model_fields))


def _outcome(after: CallState, new: ReplyReading) -> CallOutcome:
    """The result saved with this reply in call_responses."""
    if new.intent in (Intent.DO_NOT_CALL, Intent.DECLINE):
        return OUTCOMES[new.intent]
    if new.confidence < MIN_CONFIDENCE or new.time_is_vague:
        return CallOutcome.UNCLEAR
    return OUTCOMES[Intent(after["customer_choice"] or Intent.DECLINE)]


def _describe(new: ReplyReading, missing: list[str]) -> str:
    if new.safety_risk:
        return "The reply mentions a possible danger"
    if new.time_is_vague:
        return "The reply gives no definite time"
    if new.confidence < MIN_CONFIDENCE:
        return "The reply could not be understood with enough confidence"
    names = ", ".join(name.replace("_", " ") for name in missing)
    return f"Understood. Still missing: {names}" if missing else "Understood. Nothing is missing"


def after_reply(state: CallState) -> str:
    """Go to the decision agent when the call ended, something urgent was said, or all is known."""
    if state["last_input"]["type"] in CALL_ENDED:
        return "decide"
    if state.get("model_failure"):
        return "decide"
    if state.get("pending_question"):
        return "answer_question"
    if state.get("safety_risk") or state["extracted_details"]["requires_human"]:
        return "decide"
    if state["urgency_level"] == Priority.URGENT.value or state.get("new_location"):
        return "decide"
    if state.get("other_request") or state.get("cancels_and_rearranges"):
        return "decide"
    if state["intent"] in (Intent.CANCEL, Intent.DO_NOT_CALL, Intent.DECLINE):
        return "decide"
    return "ask_details" if next_question(state) else "decide"
