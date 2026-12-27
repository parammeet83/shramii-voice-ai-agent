"""Executive review cases: their stages, and the rules for a decision.

A case moves only along the transitions below, so it can never be settled twice, or settled while
the customer is still being asked.
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.enums import EscalationReason, EscalationStatus, ReviewAction, ReviewStage, SlotCode
from app.core.errors import InvalidPeriodError, InvalidStateError, NotFoundError
from app.core.slots import SLOTS, slot_at, tomorrow
from app.models import EscalationNote, HumanEscalation, Visit
from app.schemas.calls import NoteIn, OperatorDecisionIn
from app.services.scheduling import get_booking

TRANSITIONS: dict[ReviewStage, frozenset[ReviewStage]] = {
    ReviewStage.EXECUTIVE_REVIEW: frozenset(
        {ReviewStage.PENDING_CUSTOMER_ACCEPTANCE, ReviewStage.COMPLETED}
    ),
    ReviewStage.PENDING_CUSTOMER_ACCEPTANCE: frozenset(
        {ReviewStage.EXECUTIVE_REVIEW, ReviewStage.EXECUTIVE_WILL_CALL, ReviewStage.COMPLETED}
    ),
    ReviewStage.EXECUTIVE_WILL_CALL: frozenset(
        {ReviewStage.PENDING_CUSTOMER_ACCEPTANCE, ReviewStage.COMPLETED}
    ),
    ReviewStage.COMPLETED: frozenset(),
}

_STATUS = {
    ReviewStage.EXECUTIVE_REVIEW: EscalationStatus.OPEN,
    ReviewStage.PENDING_CUSTOMER_ACCEPTANCE: EscalationStatus.IN_PROGRESS,
    ReviewStage.EXECUTIVE_WILL_CALL: EscalationStatus.IN_PROGRESS,
    ReviewStage.COMPLETED: EscalationStatus.RESOLVED,
}


def move_to(case: HumanEscalation, stage: ReviewStage) -> None:
    """Move a case to its next stage. Repeating the last move is allowed, as steps can rerun."""
    if stage is case.stage:
        return
    if stage not in TRANSITIONS[case.stage]:
        raise InvalidStateError(f"A case cannot go from {_words(case.stage)} to {_words(stage)}")
    case.stage = stage
    case.status = _STATUS[stage]
    if stage is ReviewStage.COMPLETED:
        case.resolved_at = datetime.now(get_settings().tz)


def _words(stage: ReviewStage) -> str:
    return stage.value.replace("_", " ")


def get_case(session: Session, escalation_id: uuid.UUID) -> HumanEscalation:
    case = session.get(HumanEscalation, escalation_id)
    if case is None:
        raise NotFoundError(f"Escalation {escalation_id} does not exist")
    return case


def add_note(session: Session, escalation_id: uuid.UUID, body: NoteIn) -> EscalationNote:
    """Add a note. Possible at any stage, also after the case is settled."""
    case = get_case(session, escalation_id)
    note = EscalationNote(escalation_id=case.id, author=body.operator, note=body.note)
    session.add(note)
    session.flush()
    return note


def plan_decision(
    session: Session, case: HumanEscalation, body: OperatorDecisionIn
) -> dict[str, Any]:
    """Turn the executive's decision into what the graph should do.

    "change" is what happens to the visit if the customer accepts: move, keep, cancel or none.
    """
    first_day = tomorrow(get_settings().tz)
    plan: dict[str, Any] = {
        "action": body.action.value,
        "change": "none",
        "agreed": body.agreed,
        "slot": body.slot.value if body.slot else None,
        "day": (body.day or case.requested_day or first_day).isoformat(),
        "address": body.address,
        "message": body.message,
        "operator": body.operator,
        "notes": body.notes,
        "call_at": None,
    }
    if body.action is ReviewAction.HUMAN_CALL:
        assert body.call_at is not None  # Checked by OperatorDecisionIn
        plan["call_at"] = _future(body.call_at).isoformat()
    elif body.action is ReviewAction.CANCEL:
        plan["change"] = "cancel"
    elif body.action in (ReviewAction.KEEP, ReviewAction.REJECT):
        plan["change"] = "keep"
    elif body.action is ReviewAction.MOVE:
        plan["change"] = "move"
    elif body.action is ReviewAction.ACCEPT:
        plan |= _accept(case, body)

    if plan["change"] == "move" and _is_booked_time(session, case, plan):
        plan["change"] = "keep"
    return plan


def _accept(case: HumanEscalation, body: OperatorDecisionIn) -> dict[str, Any]:
    """Accepting means proposing what the customer asked for, so it must be known exactly."""
    if case.reason is EscalationReason.DIFFERENT_LOCATION and not body.address:
        raise InvalidStateError("Enter the new address before accepting another location")
    slots = case.requested_slots or []
    if body.slot or slots or case.requested_day:
        slot = body.slot or (slots[0] if len(slots) == 1 else None)
        if slot is None:
            raise InvalidStateError("Choose which time to offer, as the request fits several")
        return {"change": "move", "slot": str(slot)}
    if not body.address and not body.message:
        raise InvalidStateError("Write what the agent should tell the customer about the request")
    return {"change": "keep"}


def _is_booked_time(session: Session, case: HumanEscalation, plan: dict[str, Any]) -> bool:
    booking = get_booking(session, case.visit_id) if case.visit_id else None
    if booking is None:
        return False
    local = booking.starts_at.astimezone(get_settings().tz)
    return (local.date().isoformat(), slot_at(local)) == (plan["day"], plan["slot"])


def _future(moment: datetime) -> datetime:
    """A time without a zone is in the business time zone."""
    tz = get_settings().tz
    moment = moment.astimezone(tz) if moment.tzinfo else moment.replace(tzinfo=tz)
    if moment <= datetime.now(tz):
        raise InvalidPeriodError("The time of the phone call must be in the future")
    return moment


def proposed_period(visit: Visit, plan: dict[str, Any]) -> tuple[datetime, datetime] | None:
    """The appointment as it would be if the customer accepts."""
    if plan["change"] == "move":
        day, slot = date.fromisoformat(plan["day"]), SlotCode(plan["slot"])
        return SLOTS[slot].on(day, get_settings().tz)
    if plan["change"] == "keep":
        return visit.starts_at, visit.ends_at
    return None
