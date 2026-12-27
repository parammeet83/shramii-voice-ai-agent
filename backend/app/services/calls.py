"""Run calls through the graph: start them, pass on what people say, and report on them."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

import structlog
from langgraph.types import Command, StateSnapshot
from pymongo.errors import DuplicateKeyError
from sqlalchemy import text

from app.agents import policy, reader
from app.agents.detail import merge, missing_fields, next_question
from app.agents.types import AssignedSlot
from app.core.config import get_settings
from app.core.enums import VisitStatus
from app.core.errors import (
    InvalidStateError,
    NotFoundError,
    SlotUnavailableError,
)
from app.core.slots import slot_at, tomorrow
from app.database.postgres import get_engine, get_session_factory
from app.graph.state import CallState
from app.graph.workflow import AGENT_OF_STEP, get_workflow
from app.models import Visit
from app.schemas.calls import (
    CallOut,
    OperatorDecisionIn,
    ProcessIn,
    ProcessOut,
    ReplyIn,
    RunOut,
    SimulateCallIn,
    StepOut,
)
from app.services import call_records, reviews
from app.services.scheduling import free_slots, get_booking

logger = structlog.get_logger(__name__)


def simulate_call(body: SimulateCallIn) -> CallOut:
    """Start a call, and play the given customer responses until they or the call end."""
    call = _start(body.visit_id)
    for response in body.responses:
        if call.expects is None:
            break
        call = respond(call.call_id, response)
    return call


def _start(visit_id: uuid.UUID) -> CallOut:
    with get_session_factory()() as session:
        visit = session.get(Visit, visit_id)
        if visit is None:
            raise NotFoundError(f"Visit {visit_id} does not exist")
        if visit.status is not VisitStatus.SCHEDULED:
            status = visit.status.value.replace("_", " ")
            raise InvalidStateError(f"Visit {visit.reference} is already {status}")
        if visit.starts_at.date() != tomorrow(get_settings().tz):
            raise InvalidStateError(f"Visit {visit.reference} is not tomorrow")
        state: CallState = {
            "call_session_id": str(uuid.uuid4()),
            "customer_id": str(visit.customer_id),
            "visit_id": str(visit.id),
            "customer_name": visit.customer.full_name,
            "phone_number": visit.customer.phone_number,
            "service_day": visit.starts_at.date().isoformat(),
            "conversation_language": "hi" if visit.customer.preferred_language == "hi" else "en",
            "urgency_level": "normal",
            "rag_answer": None,
        }
    call_id = state["call_session_id"]
    with _one_at_a_time(uuid.UUID(call_id)):
        _reserve(state)
        try:
            get_workflow().invoke(state, _config(call_id))
        except Exception:
            # Nothing was said yet, so remove the reservation and let the caller try again.
            call_records.discard_transcript(call_id)
            raise
        return _finish_step(call_id)


def _reserve(state: CallState) -> None:
    """Open the transcript, which allows one call at a time for each visit."""
    try:
        call_records.open_transcript(state)
        return
    except DuplicateKeyError:
        pass
    # A failure can leave a call marked as in progress although it is over. Correct that first.
    if stale := call_records.call_in_progress(uuid.UUID(state["visit_id"])):
        with _one_at_a_time(uuid.UUID(stale)):
            _correct_transcript(stale)
    try:
        call_records.open_transcript(state)
    except DuplicateKeyError as exc:
        raise InvalidStateError("This customer is already on a call") from exc


def _correct_transcript(call_id: str) -> None:
    """Make the transcript agree with the saved graph state, which is the truth."""
    values = get_workflow().get_state(_config(call_id)).values
    if values:
        call_records.save_transcript(values)  # type: ignore[arg-type]
    else:
        # The process stopped before the call began.
        call_records.discard_transcript(call_id)


def continue_call(call_id: uuid.UUID) -> CallOut:
    """Return to an open call. A step that failed or was cut off is finished first."""
    with _one_at_a_time(call_id):
        if _expects(_snapshot(call_id)) == "unfinished":
            get_workflow().invoke(None, _config(call_id))
        return _finish_step(call_id)


def recover_calls() -> int:
    """Finish what a stopped process left half done. Runs at startup and returns the number."""
    recovered = 0
    for document in call_records.open_calls():
        call_id = document["call_session_id"]
        try:
            snapshot = get_workflow().get_state(_config(call_id))
            if _expects(snapshot) == "unfinished":
                continue_call(uuid.UUID(call_id))
            elif snapshot.values.get("call_status") != document["status"]:
                with _one_at_a_time(uuid.UUID(call_id)):
                    _correct_transcript(call_id)
            else:
                continue
            recovered += 1
        except Exception as exc:
            # One broken call must not stop the others or the server.
            logger.warning("call_not_recovered", call_id=call_id, error=type(exc).__name__)
    return recovered


def respond(call_id: uuid.UUID, body: ReplyIn) -> CallOut:
    with _one_at_a_time(call_id):
        expects = _expects(_snapshot(call_id))
        if expects == "unfinished":
            # A step failed after an earlier message was received. Finish that step first.
            get_workflow().invoke(None, _config(call_id))
        elif expects == "operator":
            raise InvalidStateError("The call has ended and is waiting for the executive")
        elif expects is None:
            raise InvalidStateError("The call has ended")
        elif expects in ("reply", "callback_reply") and body.type == "key":
            raise InvalidStateError("The customer was asked a question, so send text")
        else:
            reply = body.model_dump(exclude_none=True)
            if expects in ("callback", "callback_reply") and _opted_out(call_id):
                # They opted out while the agent was still trying. No further attempt is made.
                reply = {"type": "blocked"}
            answer: Command[Any] = Command(resume=reply)
            get_workflow().invoke(answer, _config(call_id))
        return _finish_step(call_id)


def _opted_out(call_id: uuid.UUID) -> bool:
    visit_id = uuid.UUID(_snapshot(call_id).values["visit_id"])
    with get_session_factory()() as session:
        return call_records.is_do_not_call(session, session.get_one(Visit, visit_id).customer)


def resolve_escalation(escalation_id: uuid.UUID, body: OperatorDecisionIn) -> CallOut:
    with get_session_factory()() as session:
        call_id = reviews.get_case(session, escalation_id).call_session_id
    if call_id is None:
        raise InvalidStateError("This case did not come from a call")

    with _one_at_a_time(call_id):
        expects = _expects(_snapshot(call_id))
        if expects == "unfinished":
            # The previous decision was accepted but not carried out completely. Finish it.
            get_workflow().invoke(None, _config(call_id))
        elif expects == "operator":
            with get_session_factory()() as session:
                case = reviews.get_case(session, escalation_id)
                plan = reviews.plan_decision(session, case, body)
            get_workflow().invoke(Command(resume=plan), _config(call_id))
        elif expects is None:
            raise InvalidStateError("This case is already resolved")
        elif expects in ("callback", "callback_reply"):
            raise InvalidStateError("The agent is waiting for the customer to answer the call back")
        else:
            raise InvalidStateError("This case is not waiting for a decision")
        call = _finish_step(call_id)
        if problem := _snapshot(call_id).values.get("operator_error"):
            raise SlotUnavailableError(problem)
        return call


def process_message(body: ProcessIn) -> ProcessOut:
    """Show what the agents would make of a message, without saving or changing anything."""
    first_day = tomorrow(get_settings().tz)
    with get_session_factory()() as session:
        if session.get(Visit, body.visit_id) is None:
            raise NotFoundError(f"Visit {body.visit_id} does not exist")
    reading = reader.read_reply(body.message, "all", first_day, str(body.visit_id))
    state: CallState = {
        "customer_choice": body.customer_choice,
        "last_input": {"type": "text", "value": body.message},
        "times_asked": {"all": 1},
        "model_failure": reading.error,
    }
    state |= merge(state, reading.details)  # type: ignore[typeddict-item]
    state["extracted_details"]["missing_fields"] = missing_fields(state)
    with get_session_factory()() as session:
        visit = session.get_one(Visit, body.visit_id)
        booking = get_booking(session, visit.id)
        booked = None
        if booking:
            local = booking.starts_at.astimezone(get_settings().tz)
            booked = AssignedSlot(day=local.date(), slot=slot_at(local))
        free = free_slots(session, visit, policy.requested_day(state, first_day))
        facts = policy.Facts(
            tomorrow=first_day, appliance_type=visit.appliance_type, booked=booked, free=free
        )
        if body.customer_choice == "reschedule":
            # As in a real call, where the agent has just named tomorrow's free times
            offered = free_slots(session, visit, first_day)
            state["offered_slots"] = [code.value for code in offered]
    choice = policy.choose(state, facts)
    return ProcessOut(
        extracted_details=state["extracted_details"],
        method=reading.method,
        decision=choice.decision,
        reason=choice.reason,
        handoff=choice.handoff,
        next_question=next_question(state),
        errors=[reading.error] if reading.error else [],
    )


def get_run(run_id: uuid.UUID) -> RunOut:
    """A call with the steps that ran. A run and its call share one id."""
    snapshot = _snapshot(run_id)
    # Newest first. Each saved state names the steps that come next, so the last one is not a
    # finished step but the place where the graph is now.
    history = list(get_workflow().get_state_history(_config(run_id)))
    finished = [(state.created_at, step) for state in reversed(history[1:]) for step in state.next]
    steps = [
        StepOut(number=number, step=step, agent=AGENT_OF_STEP[step], at=_time(created_at))
        for number, (created_at, step) in enumerate(
            ((at, step) for at, step in finished if step in AGENT_OF_STEP), start=1
        )
    ]
    return RunOut(
        **_describe(snapshot).model_dump(),
        steps=steps,
        paused_at=snapshot.next[0] if snapshot.next else None,
    )


def _time(value: str | None) -> datetime:
    assert value is not None  # LangGraph sets it on every saved state
    return datetime.fromisoformat(value)


def _config(call_id: uuid.UUID | str) -> Any:
    return {"configurable": {"thread_id": str(call_id)}, "recursion_limit": 40}


def _snapshot(call_id: uuid.UUID | str) -> StateSnapshot:
    snapshot = get_workflow().get_state(_config(call_id))
    if not snapshot.values:
        raise NotFoundError(f"Call {call_id} does not exist")
    return snapshot


def _expects(snapshot: StateSnapshot) -> str | None:
    """What the paused graph is waiting for. None when the call is over."""
    if snapshot.interrupts:
        return str(snapshot.interrupts[0].value["expects"])
    return "unfinished" if snapshot.next else None


def _finish_step(call_id: uuid.UUID | str) -> CallOut:
    """Save the transcript as it stands and describe the call."""
    snapshot = _snapshot(call_id)
    call_records.save_transcript(snapshot.values)  # type: ignore[arg-type]
    return _describe(snapshot)


def _describe(snapshot: StateSnapshot) -> CallOut:
    values, expects = snapshot.values, _expects(snapshot)
    return CallOut(
        call_id=values["call_session_id"],
        expects=expects if expects not in ("operator", "unfinished") else None,
        **{
            name: values.get(name, default)
            for name, default in (
                ("visit_id", None),
                ("customer_id", None),
                ("customer_name", None),
                ("call_status", "in_progress"),
                ("customer_choice", None),
                ("conversation_language", "en"),
                ("conversation_history", []),
                ("extracted_details", None),
                ("urgency_level", "normal"),
                ("decisions", []),
                ("human_handoff_required", False),
                ("handoff_reason", None),
                ("escalation_id", None),
                ("technician_id", None),
                ("scheduled_slot", None),
                ("errors", []),
            )
        },
    )


@contextmanager
def _one_at_a_time(call_id: uuid.UUID) -> Iterator[None]:
    """Refuse a second message while one is being handled, such as from a double click."""
    key = {"key": call_id.int % 2**63}
    with get_engine().connect() as connection:
        if not connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), key):
            raise InvalidStateError("The previous message is still being handled")
        try:
            yield
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), key)
