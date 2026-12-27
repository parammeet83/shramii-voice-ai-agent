"""Executive review: wait for a decision, call the customer back, and apply what both agreed.

    executive_review -> start_callback -> pending_customer_acceptance -> read_customer_answer
        -> apply_final_decision, or back to executive_review

The booked appointment stays as it is until apply_final_decision, which checks availability again.
"""

import uuid
from datetime import date, datetime
from typing import Any

from langgraph.types import interrupt
from sqlalchemy.orm import Session

from app.agents import messages, reader
from app.agents.calling import CALL_ENDED, agent_says, customer_turn, error
from app.agents.decision import (
    booking_result,
    cancel_visit,
    closing,
    move_visit,
    safety_message,
)
from app.agents.policy import DO_NOT_PHONE, OPTED_OUT_AND_REFUSED
from app.agents.types import AssignedSlot, Decision, DecisionType, Intent, ReplyReading
from app.core.config import get_settings
from app.core.enums import (
    CallbackStatus,
    CallOutcome,
    EscalationReason,
    Priority,
    ReviewAction,
    ReviewStage,
    SlotCode,
    VisitStatus,
)
from app.core.errors import ShramiiError
from app.core.slots import tomorrow
from app.database.postgres import get_session_factory
from app.graph.state import CallState
from app.models import ExecutiveDecision, HumanEscalation, Visit
from app.services import call_records
from app.services.reviews import move_to, proposed_period
from app.services.scheduling import free_slots

MAX_CALLBACK_ATTEMPTS = 3

_DECISIONS = {
    "keep": DecisionType.CONFIRM_VISIT,
    "move": DecisionType.RESCHEDULE_VISIT,
    "cancel": DecisionType.CANCEL_VISIT,
}
# Answers that end the call back without an agreement
_BACK_TO_EXECUTIVE = (CallbackStatus.REJECTED, CallbackStatus.ANSWERED, CallbackStatus.OPTED_OUT)
_OUTCOMES = {
    CallbackStatus.ACCEPTED: CallOutcome.CONFIRMED,
    CallbackStatus.REJECTED: CallOutcome.UNCLEAR,
    CallbackStatus.ANSWERED: CallOutcome.UNCLEAR,
    CallbackStatus.NO_ANSWER: CallOutcome.NO_ANSWER,
    CallbackStatus.OPTED_OUT: CallOutcome.DO_NOT_CALL,
}


def executive_review(state: CallState) -> dict[str, Any]:
    """Pause until the executive decides. This can take hours, and survives a restart."""
    plan = interrupt({"expects": "operator", "escalation_id": state["escalation_id"]})
    return {
        "operator_input": plan,
        "operator_error": None,
        "callbacks": state.get("callbacks", 0) + 1,
        "callback_attempts": 0,
    }


def after_review(state: CallState) -> str:
    return "apply_final_decision" if state["operator_input"]["agreed"] else "start_callback"


def start_callback(state: CallState) -> dict[str, Any]:
    """Store the decision and its proposal, then call the customer about it."""
    plan, language = state["operator_input"], state["conversation_language"]
    try:
        with get_session_factory().begin() as session:
            visit = session.get_one(Visit, uuid.UUID(state["visit_id"]))
            if problem := _why_not(session, visit, plan):
                return _refuse(state, problem)
            case = _case(session, state)
            move_to(case, ReviewStage.PENDING_CUSTOMER_ACCEPTANCE)
            case.assigned_to = plan["operator"]
            case.customer_update = None
            case.human_call_at = (
                datetime.fromisoformat(plan["call_at"]) if plan["call_at"] else None
            )
            _store_decision(session, state, visit, CallbackStatus.PENDING)
            text = _proposal(language, visit, plan)
    except ShramiiError as exc:
        return _refuse(state, exc.message)

    call_records.log_decision(
        state,
        f"callback-{state['callbacks']}",
        agent="calling",
        decision="CALL_BACK",
        reason=f"{plan['operator']} decided to {plan['action'].replace('_', ' ')}: {plan['notes']}",
        method="human",
    )
    return {
        "call_status": "calling_back",
        "conversation_history": [
            {**agent_says("The agent calls the customer back"), "speaker": "system"},
            agent_says(text),
        ],
    }


def _why_not(session: Session, visit: Visit, plan: dict[str, Any]) -> str | None:
    """The reason a decision cannot be offered to the customer, if there is one."""
    if call_records.is_do_not_call(session, visit.customer):
        return "This customer asked not to be called, so the agent cannot call back"
    if plan["change"] != "move":
        return None
    day, slot = date.fromisoformat(plan["day"]), SlotCode(plan["slot"])
    if day < tomorrow(get_settings().tz):
        return "Choose tomorrow or a later day"
    if slot not in free_slots(session, visit, day):
        return f"No suitable technician is free on {day:%d %b}, {messages.slot_period('en', slot)}"
    return None


def _refuse(state: CallState, problem: str) -> dict[str, Any]:
    return {
        "operator_error": problem,
        "callbacks": state["callbacks"] - 1,
        "errors": [error("start_callback", problem)],
    }


def after_start(state: CallState) -> str:
    return "executive_review" if state.get("operator_error") else "pending_customer_acceptance"


def _case(session: Session, state: CallState) -> HumanEscalation:
    return session.get_one(HumanEscalation, uuid.UUID(state["escalation_id"] or ""))


def _store_decision(
    session: Session, state: CallState, visit: Visit, status: CallbackStatus
) -> ExecutiveDecision:
    """Save the decision once. Its id is fixed, so a repeated step finds the same row."""
    stored = session.get(ExecutiveDecision, _decision_id(state))
    if stored is None:
        plan = state["operator_input"]
        period = proposed_period(visit, plan)
        stored = ExecutiveDecision(
            id=_decision_id(state),
            escalation_id=uuid.UUID(state["escalation_id"] or ""),
            action=ReviewAction(plan["action"]),
            decided_by=plan["operator"],
            notes=plan["notes"],
            proposed_starts_at=period[0] if period else None,
            proposed_ends_at=period[1] if period else None,
            proposed_address=plan["address"],
            message=plan["message"],
            callback_status=status,
            callback_attempts=0,
        )
        session.add(stored)
    return stored


def _decision_id(state: CallState) -> uuid.UUID:
    return uuid.uuid5(uuid.UUID(state["call_session_id"]), f"executive-{state['callbacks']}")


def _proposal(language: str, visit: Visit, plan: dict[str, Any]) -> str:
    """What the agent says when the customer picks up."""
    if plan["action"] == ReviewAction.CLARIFY:
        return f"{messages.say(language, 'callback_clarify')} {plan['message']}"
    tz = get_settings().tz
    parts = [messages.say(language, "callback_intro")]
    if plan["action"] == ReviewAction.REJECT:
        parts.append(messages.say(language, "callback_reject"))
    if plan["message"]:
        parts.append(plan["message"])  # The executive's own words
    if plan["address"]:
        parts.append(messages.say(language, "callback_address", address=plan["address"]))
    if plan["action"] == ReviewAction.HUMAN_CALL:
        call_at = datetime.fromisoformat(plan["call_at"]).astimezone(tz)
        day = messages.day(language, call_at.date())
        time = messages.clock(language, call_at.time())
        parts.append(messages.say(language, "callback_human_call", day=day, time=time))
    else:
        start, end = proposed_period(visit, plan) or (visit.starts_at, visit.ends_at)
        start, end = start.astimezone(tz), end.astimezone(tz)
        day = messages.day(language, start.date())
        period = messages.period(language, start.time(), end.time())
        parts.append(messages.say(language, f"callback_{plan['change']}", day=day, period=period))
    parts.append(messages.say(language, "callback_keys"))
    return " ".join(parts)


def pending_customer_acceptance(state: CallState) -> dict[str, Any]:
    """Pause until the customer answers the call back."""
    clarify = state["operator_input"]["action"] == ReviewAction.CLARIFY
    last_input = interrupt({"expects": "callback_reply" if clarify else "callback"})
    return {"last_input": last_input, "conversation_history": [customer_turn(last_input)]}


def read_customer_answer(state: CallState) -> dict[str, Any]:
    """Only pressing 1 or a plain yes accepts. Anything else goes back to the executive."""
    kind, value = state["last_input"]["type"], state["last_input"].get("value", "")
    plan = state["operator_input"]
    sequence = state.get("responses", 0) + 1
    attempts = state.get("callback_attempts", 0) + 1
    method, new, danger = "rules", None, None
    if kind == "text":
        saved_as = f"{state['call_session_id']}:{sequence}"
        first_day = tomorrow(get_settings().tz)
        reading = reader.read_reply(value, "time", first_day, state["visit_id"], saved_as)
        method, new = reading.method, reading.details
        if reading.sent_text:
            call_records.save_extraction(
                state,
                sequence,
                value,
                new.model_dump(mode="json"),
                method,
                **reading.to_document(),
            )
    status = _status_of(kind, value, new, clarify=plan["action"] == ReviewAction.CLARIFY)
    if status is CallbackStatus.ACCEPTED and new and _names_other_day(state, new):
        status = CallbackStatus.REJECTED  # "Yes, but on Friday"
    if method == "fallback_model_error":
        status = CallbackStatus.ANSWERED  # Never taken as a yes. The executive reads the words.

    # No status: the customer pressed a key that means nothing here
    gives_up = status in (None, CallbackStatus.NO_ANSWER) and attempts >= MAX_CALLBACK_ATTEMPTS
    announced = plan["action"] == ReviewAction.HUMAN_CALL and status is CallbackStatus.ACCEPTED
    # No danger, no more calls and no repair wanted: the visit is cancelled and the case settled.
    refused = status is CallbackStatus.OPTED_OUT and bool(new and new.refuses_service)
    refused = refused and not (new and new.safety_risk)
    returns = status in _BACK_TO_EXECUTIVE or gives_up
    note = _note(status, kind, value, attempts, announced=announced)

    with get_session_factory().begin() as session:
        if kind != "blocked":
            call_records.save_response(
                session,
                state,
                sequence,
                _OUTCOMES[status] if status else CallOutcome.INVALID_KEY,
                key_pressed=value if kind == "key" else None,
                reply_text=value if kind == "text" else None,
            )
        visit = session.get_one(Visit, uuid.UUID(state["visit_id"]))
        stored = _store_decision(session, state, visit, CallbackStatus.PENDING)
        stored.callback_attempts = attempts
        if status or gives_up:
            stored.callback_status = status or CallbackStatus.NO_ANSWER
        if kind == "text":
            stored.customer_answer = value
        case = _case(session, state)
        refused = refused and case.reason is not EscalationReason.SAFETY_RISK
        returns = returns and not refused
        if returns or announced or status is CallbackStatus.NO_ANSWER:
            case.customer_update = note
        if returns:
            move_to(case, ReviewStage.EXECUTIVE_REVIEW)
        elif announced:
            move_to(case, ReviewStage.EXECUTIVE_WILL_CALL)
        if new and new.safety_risk:
            case.priority = Priority.URGENT
        if status is CallbackStatus.OPTED_OUT:
            call_records.add_do_not_call(session, visit.customer, "Asked during a call back")
            danger = _keep_safety_case(case, value, new)
    call_records.log_decision(
        state,
        f"response-{sequence}",
        agent="calling",
        decision=f"CALL_BACK_{status.name if status else 'INVALID_KEY'}",
        reason=note,
        method=method,
        sent_to_human=returns,
    )

    key = _reply_key(status, returns=returns, announced=announced)
    if danger:
        key = safety_message(danger, may_call=False)
    elif new and new.safety_risk:
        key = safety_message(value)
    text = None
    if key and kind != "blocked":
        text = messages.say(state["conversation_language"], key)
    answered = status.value if status else "invalid"
    result = "executive" if returns or announced else "refused" if refused else answered
    return {
        # apply_final_decision then cancels, instead of what the executive had proposed.
        "operator_input": {**plan, "change": "cancel", "address": None} if refused else plan,
        "responses": sequence,
        "callback_attempts": attempts,
        "callback_result": result,
        "call_status": "waiting_for_human" if result == "executive" else "calling_back",
        "conversation_history": closing(state, text) if text else [],
    }


def _keep_safety_case(case: HumanEscalation, said: str, new: ReplyReading | None) -> str | None:
    """Mark a danger case "do not phone". Returns the danger, or None if there is none."""
    if case.reason is not EscalationReason.SAFETY_RISK and not (new and new.safety_risk):
        return None
    if not case.summary.startswith("DO NOT PHONE"):  # The step can run twice
        found = f"Possible danger: {said}. Before: " if new and new.safety_risk else ""
        case.summary = f"DO NOT PHONE. {found}{case.summary}"
    case.reason = EscalationReason.SAFETY_RISK
    case.priority = Priority.URGENT
    case.recommended_action = DO_NOT_PHONE
    return f"{said} {case.summary}"


def _status_of(
    kind: str, value: str, new: ReplyReading | None, *, clarify: bool
) -> CallbackStatus | None:
    if kind == "blocked":
        return CallbackStatus.OPTED_OUT
    if kind in CALL_ENDED:
        return CallbackStatus.NO_ANSWER
    if new is None:
        return {"1": CallbackStatus.ACCEPTED, "2": CallbackStatus.REJECTED}.get(value)
    if new.intent is Intent.DO_NOT_CALL:
        return CallbackStatus.OPTED_OUT
    if clarify:
        return CallbackStatus.ANSWERED
    # "Yes, but at 4" is a new request, not a yes.
    wants_more = (
        new.preferred_time_slot
        or new.possible_slots
        or new.time_is_vague
        or new.new_location
        or new.other_request
        or new.question
        or new.safety_risk
    )
    accepted = new.intent is Intent.CONFIRM and not wants_more
    return CallbackStatus.ACCEPTED if accepted else CallbackStatus.REJECTED


def _names_other_day(state: CallState, new: ReplyReading) -> bool:
    if new.preferred_date is None:
        return False
    with get_session_factory()() as session:
        visit = session.get_one(Visit, uuid.UUID(state["visit_id"]))
        start, _ = proposed_period(visit, state["operator_input"]) or (visit.starts_at, None)
    return new.preferred_date != start.astimezone(get_settings().tz).date()


def _note(
    status: CallbackStatus | None, kind: str, value: str, attempts: int, *, announced: bool
) -> str:
    """What the executive reads about the call back."""
    said = f': "{value}"' if kind == "text" else ""
    if announced:
        return "The customer knows when you will call"
    if status is CallbackStatus.NO_ANSWER:
        return f"No answer, attempt {attempts} of {MAX_CALLBACK_ATTEMPTS}. Appointment unchanged"
    if status is CallbackStatus.REJECTED:
        return f"The customer did not accept{said}. Appointment unchanged"
    if status is CallbackStatus.ANSWERED:
        return f"The customer answered{said}"
    if status is CallbackStatus.OPTED_OUT:
        return "The customer asked for no more calls. Do not phone. Appointment unchanged"
    return "The customer accepted" if status else "The customer did not press 1 or 2"


def _reply_key(status: CallbackStatus | None, *, returns: bool, announced: bool) -> str | None:
    if status is CallbackStatus.OPTED_OUT:
        return "do_not_call"
    if status is CallbackStatus.ANSWERED:
        return "callback_answered"
    if announced:
        return "callback_noted"
    if returns:
        return "callback_refused"
    return None if status else "callback_invalid"


def after_answer(state: CallState) -> str:
    return {
        CallbackStatus.ACCEPTED.value: "apply_final_decision",
        "refused": "apply_final_decision",
        "executive": "executive_review",
    }.get(state["callback_result"], "pending_customer_acceptance")


def apply_final_decision(state: CallState) -> dict[str, Any]:
    """Check availability again and change the visit, all in one transaction."""
    plan, language = state["operator_input"], state["conversation_language"]
    called_back = not plan["agreed"]
    kind = _DECISIONS[plan["change"]]
    agreed = "The customer accepted" if called_back else "The customer agreed with the executive"
    reason = f"{plan['operator']}: {plan['notes']}. {agreed}"
    freed = None
    try:
        with get_session_factory().begin() as session:
            visit = session.get_one(Visit, uuid.UUID(state["visit_id"]))
            if call_records.is_do_not_call(session, visit.customer):
                agreed = "Settled without phoning the customer"
                reason = f"{plan['operator']}: {plan['notes']}. {agreed}"
            if called_back and state["callback_result"] == "refused":
                agreed = reason = OPTED_OUT_AND_REFUSED
            _store_decision(session, state, visit, CallbackStatus.NOT_NEEDED)
            if plan["address"]:
                visit.customer.address_line = plan["address"]
                # The old landmark belongs to the old address.
                visit.customer.landmark = state.get("address_landmark")
            if kind is DecisionType.CANCEL_VISIT:
                freed = cancel_visit(session, visit)
            elif kind is DecisionType.RESCHEDULE_VISIT:
                target = AssignedSlot(
                    day=date.fromisoformat(plan["day"]), slot=SlotCode(plan["slot"])
                )
                freed = move_visit(session, visit, target, reason)
            elif visit.status is VisitStatus.NEEDS_HUMAN:
                visit.status = VisitStatus.CONFIRMED
            result = booking_result(session, visit)
            case = _case(session, state)
            move_to(case, ReviewStage.COMPLETED)
            case.assigned_to = plan["operator"]
            case.resolution_notes = reason if reason == agreed else plan["notes"]
            case.customer_update = agreed
            when = {
                "day": messages.day(language, visit.starts_at.date()),
                "period": messages.period(language, visit.starts_at.time(), visit.ends_at.time()),
            }
    except ShramiiError as exc:
        return _could_not_apply(state, exc.message, called_back=called_back)

    decision = Decision(
        decision=kind,
        reason=reason,
        customer_id=state["customer_id"],
        visit_id=state["visit_id"],
    )
    key = "cancelled" if kind is DecisionType.CANCEL_VISIT else "confirmed"
    goodbye = messages.say(language, key, **when)
    return {
        "freed": freed,
        "handoff": None,
        "human_handoff_required": False,
        "decision": {**decision.model_dump(mode="json"), **result, "method": "human"},
        "decision_reason": reason,
        "technician_id": result["technician_id"],
        "scheduled_slot": result["assigned_slot"],
        "conversation_history": closing(state, goodbye) if called_back else [],
    }


def _could_not_apply(state: CallState, problem: str, *, called_back: bool) -> dict[str, Any]:
    """The transaction was undone, so the original appointment is intact. Tell the executive."""
    update: dict[str, Any] = {
        "operator_error": problem,
        "call_status": "waiting_for_human",
        "errors": [error("apply_final_decision", problem)],
    }
    if not called_back:
        return {**update, "callbacks": state["callbacks"] - 1}
    # The slot was free when the agent called, and taken before the customer accepted.
    with get_session_factory().begin() as session:
        case = _case(session, state)
        move_to(case, ReviewStage.EXECUTIVE_REVIEW)
        case.customer_update = f"The customer accepted, but: {problem}. Appointment unchanged"
        stored = session.get_one(ExecutiveDecision, _decision_id(state))
        stored.callback_status = CallbackStatus.SLOT_TAKEN
    text = messages.say(state["conversation_language"], "callback_gone")
    return {**update, "conversation_history": closing(state, text)}


def after_final_decision(state: CallState) -> str:
    return "executive_review" if state.get("operator_error") else "record_decision"
