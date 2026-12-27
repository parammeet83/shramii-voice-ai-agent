"""The rules the decision agent follows. No database and no language model, so easy to test.

Rules decide everything that affects a customer's booking. A language model can misread a reply,
but it cannot book a full slot, ignore a burning smell or call someone who opted out.
"""

from dataclasses import dataclass, field
from datetime import date

from app.agents import messages
from app.agents.calling import CALL_ENDED
from app.agents.detail import MIN_CONFIDENCE
from app.agents.types import AssignedSlot, DecisionType, Handoff, Intent
from app.core.enums import ApplianceType, EscalationReason, Priority, SlotCode
from app.graph.state import CallState

MAX_INVALID_ATTEMPTS = 3
MAX_UNANSWERED_CALLS = 3

OPTED_OUT_AND_REFUSED = "The customer asked for no more calls and does not want the repair"
DO_NOT_PHONE = (
    "DO NOT PHONE. Handle this without a phone call. Use another contact method only if the "
    "customer explicitly permitted it"
)

_RECOMMENDED = {
    EscalationReason.SAFETY_RISK: (
        "Phone the customer now. Do not ask them to touch or unplug the appliance"
    ),
    EscalationReason.UNCLEAR_RESPONSE: "Phone the customer and settle the time",
    EscalationReason.LOW_CONFIDENCE: "Read the conversation, then phone the customer",
    EscalationReason.SLOT_UNAVAILABLE: "Offer another day, or free a technician",
    EscalationReason.SCHEDULING_CONFLICT: "Check the schedule and place the visit by hand",
    EscalationReason.UNANSWERED_QUESTION: "Answer the customer's question",
    EscalationReason.UNSUPPORTED_REQUEST: "Read the request and decide what can be done",
    EscalationReason.UNREACHABLE: "Try another way to reach the customer, or release the slot",
    EscalationReason.DIFFERENT_LOCATION: "Check the new address, then keep or move the visit",
    EscalationReason.CUSTOMER_REQUEST: "Settle the visit without phoning the customer",
}


@dataclass(frozen=True, slots=True)
class Facts:
    """What the database says at the moment of deciding."""

    tomorrow: date
    appliance_type: ApplianceType
    # None when the visit has no technician booked
    booked: AssignedSlot | None
    # Slots free for this visit on the day the customer asked for
    free: list[SlotCode] = field(default_factory=list)
    unanswered_calls: int = 0


@dataclass(frozen=True, slots=True)
class Choice:
    decision: DecisionType
    reason: str
    target: AssignedSlot | None = None
    handoff: Handoff | None = None


def requested_day(state: CallState, default: date) -> date:
    value = state.get("requested_day")
    return date.fromisoformat(value) if value else default


def choose(state: CallState, facts: Facts) -> Choice:
    choice = _choose(state, facts)
    questions = state.get("questions") or []
    settles_visit = choice.decision in (
        DecisionType.CONFIRM_VISIT,
        DecisionType.CANCEL_VISIT,
        DecisionType.RESCHEDULE_VISIT,
    )
    if questions and settles_visit:
        handoff = _case(EscalationReason.UNANSWERED_QUESTION, f"Customer asked: {questions[-1]}")
        return Choice(choice.decision, choice.reason, choice.target, handoff)
    return choice


def _choose(state: CallState, facts: Facts) -> Choice:
    details = state.get("extracted_details", {})
    intent, wants = state.get("intent"), state.get("customer_choice")
    ended = state["last_input"]["type"] in CALL_ENDED

    if state.get("safety_risk"):
        said = details.get("problem_description") or state["last_input"].get("value", "")
        if intent == Intent.DO_NOT_CALL:
            return _danger_without_phone(said)
        return _hand_off(EscalationReason.SAFETY_RISK, f"Possible danger: {said}", Priority.URGENT)
    if intent == Intent.DO_NOT_CALL:
        return _opted_out(wants, refuses=state.get("refuses_service", False))
    if failure := state.get("model_failure"):
        return _hand_off(EscalationReason.LOW_CONFIDENCE, f"The reply was not read: {failure}")
    if state.get("cancels_and_rearranges"):
        return _rearrange(state, facts)
    if wants is None and ended:
        if facts.unanswered_calls >= MAX_UNANSWERED_CALLS:
            reason = f"No answer after {facts.unanswered_calls} calls"
            return _hand_off(EscalationReason.UNREACHABLE, reason)
        return Choice(
            DecisionType.NO_ANSWER_RETRY, "No answer, so the slot is kept and we call again later"
        )
    if wants is None and (location := state.get("new_location")):
        reason = f"The customer mentions another location: {location}"
        return _hand_off(EscalationReason.DIFFERENT_LOCATION, reason)
    if wants is None and (request := state.get("other_request")):
        reason = f"The customer asks for something else: {request}"
        return _hand_off(EscalationReason.UNSUPPORTED_REQUEST, reason)
    if wants is None and intent is None:
        attempts = state.get("invalid_attempts", 0)
        if attempts < MAX_INVALID_ATTEMPTS:
            return Choice(
                DecisionType.INVALID_INPUT_RETRY,
                f"Attempt {attempts} of {MAX_INVALID_ATTEMPTS} was not a valid choice",
            )
        reason = f"No valid choice in {attempts} attempts"
        return _hand_off(EscalationReason.UNCLEAR_RESPONSE, reason)
    if wants == Intent.CANCEL.value:
        return Choice(DecisionType.CANCEL_VISIT, "The customer cancelled")
    if wants is None:
        reason = "The customer did not want to talk and made no choice"
        return _hand_off(EscalationReason.CUSTOMER_REQUEST, reason)

    if state.get("urgency_level") == Priority.URGENT.value:
        reason = "The customer says it is urgent"
        return _hand_off(EscalationReason.CUSTOMER_REQUEST, reason, Priority.URGENT)
    if location := state.get("new_location"):
        reason = f"The customer mentions another location: {location}"
        return _hand_off(EscalationReason.DIFFERENT_LOCATION, reason)
    if request := state.get("other_request"):
        reason = f"The customer asks for something else: {request}"
        return _hand_off(EscalationReason.UNSUPPORTED_REQUEST, reason)
    if details.get("requires_human"):
        reason = "The customer asked for something the system cannot arrange"
        return _hand_off(EscalationReason.UNSUPPORTED_REQUEST, reason)
    named = details.get("appliance_type")
    if named and named != facts.appliance_type:
        reason = (
            f"The customer mentioned a {named.replace('_', ' ')}, but the visit is for a "
            f"{facts.appliance_type.replace('_', ' ')}"
        )
        return _hand_off(EscalationReason.UNCLEAR_RESPONSE, reason)
    if details and details["confidence"] < MIN_CONFIDENCE and not state.get("time_is_vague"):
        reason = "The customer's replies could not be understood with enough confidence"
        return _hand_off(EscalationReason.LOW_CONFIDENCE, reason)
    return _choose_time(state, facts, confirmed=wants == Intent.CONFIRM.value)


def _choose_time(state: CallState, facts: Facts, *, confirmed: bool) -> Choice:
    """Settle only a time the agent offered. Any other time is for the executive."""
    code = state.get("preferred_time_slot")
    slot = SlotCode(code) if code else None
    day = requested_day(state, facts.tomorrow)

    if state.get("time_is_vague"):
        guess = f", perhaps {_name(slot)}" if slot else ""
        return _unclear(f"The customer gave no definite time{guess}")
    wanted = [slot] if slot else [SlotCode(value) for value in state.get("possible_slots", [])]
    if not wanted:
        if day != facts.tomorrow:
            return _other_time(facts, day, [])
        if confirmed:
            return _confirm(state, facts, "The customer confirmed the booked time")
        return _unclear("The customer wants another time but did not say which")

    target = AssignedSlot(day=day, slot=slot)
    if target == facts.booked:
        return _confirm(state, facts, "The customer chose the time that is already booked")
    offered = slot is not None and slot.value in state.get("offered_slots", [])
    if offered and slot in facts.free and day == facts.tomorrow:
        reason = f"The customer chose {_name(slot)} on {day}, which the agent offered"
        return Choice(DecisionType.RESCHEDULE_VISIT, reason, target)
    return _other_time(facts, day, wanted)


def _other_time(facts: Facts, day: date, wanted: list[SlotCode]) -> Choice:
    """Tell the executive what the customer wants, and whether it is possible."""
    times = " or ".join(messages.slot_period("en", slot) for slot in wanted) or "no time given"
    reason = f"The customer wants another time: {day:%d %b}, {times}"
    if facts.booked and facts.booked.slot:
        booked = messages.slot_period("en", facts.booked.slot)
        reason += f". Booked: {facts.booked.day:%d %b}, {booked}"
    possible = [slot for slot in wanted if slot in facts.free]
    free = messages.slot_list("en", possible or facts.free)
    action = (
        f"A technician is free then ({free}), so the visit can be moved"
        if possible
        else f"Free on {day:%d %b}: {free}"
    )
    handoff = Handoff(
        category=EscalationReason.DIFFERENT_TIME, reason=reason, recommended_action=action
    )
    return Choice(DecisionType.HUMAN_HANDOFF, reason, handoff=handoff)


def _confirm(state: CallState, facts: Facts, reason: str) -> Choice:
    if facts.booked is None:
        missing = "The customer confirmed, but no technician is booked for the visit"
        return _hand_off(EscalationReason.SCHEDULING_CONFLICT, missing)
    details = state.get("extracted_details", {})
    unknown = [
        label
        for name, label in (("problem_description", "problem"), ("address_landmark", "landmark"))
        if not details.get(name)
    ]
    if unknown:
        reason += f". Not given: {' and '.join(unknown)}"
    return Choice(DecisionType.CONFIRM_VISIT, reason, facts.booked)


def _danger_without_phone(said: str) -> Choice:
    """The opt-out is carried out first, and the danger still gets an urgent case."""
    reason = f"DO NOT PHONE. Possible danger, and the customer asked for no more calls: {said}"
    handoff = Handoff(
        category=EscalationReason.SAFETY_RISK,
        reason=reason,
        recommended_action=DO_NOT_PHONE,
        priority=Priority.URGENT,
    )
    return Choice(DecisionType.DO_NOT_CALL, reason, handoff=handoff)


def _rearrange(state: CallState, facts: Facts) -> Choice:
    """ "Cancel this and arrange another day". Nothing is cancelled until a new day is agreed."""
    reason = "The customer cannot keep this appointment and wants another one"
    if day := state.get("requested_day"):
        reason += f": {date.fromisoformat(day):%d %b}"
    if facts.booked and facts.booked.slot:
        booked = messages.slot_period("en", facts.booked.slot)
        reason += f". Booked, and unchanged until settled: {facts.booked.day:%d %b}, {booked}"
    handoff = Handoff(
        category=EscalationReason.DIFFERENT_TIME,
        reason=reason,
        recommended_action="Agree on a new day, then move the visit. Do not cancel it before that",
    )
    return Choice(DecisionType.HUMAN_HANDOFF, reason, handoff=handoff)


def _opted_out(wants: str | None, *, refuses: bool) -> Choice:
    """An opt-out is about phone calls. It cancels the visit only if the repair is refused too."""
    if refuses:
        return Choice(DecisionType.DO_NOT_CALL, OPTED_OUT_AND_REFUSED)
    if wants in (Intent.CONFIRM, Intent.CANCEL):
        done = "confirming" if wants == Intent.CONFIRM.value else "cancelling"
        return Choice(
            DecisionType.DO_NOT_CALL, f"The customer asked for no more calls after {done}"
        )
    reason = "The customer asked for no more calls before the visit was settled"
    return Choice(
        DecisionType.DO_NOT_CALL,
        reason,
        handoff=_case(EscalationReason.CUSTOMER_REQUEST, reason),
    )


def _name(slot: SlotCode | None) -> str:
    return "" if slot is None else slot.value.replace("_", " ")


def _unclear(reason: str) -> Choice:
    return _hand_off(EscalationReason.UNCLEAR_RESPONSE, reason)


def _hand_off(
    category: EscalationReason, reason: str, priority: Priority = Priority.NORMAL
) -> Choice:
    handoff = _case(category, reason, priority)
    return Choice(DecisionType.HUMAN_HANDOFF, reason, handoff=handoff)


def _case(category: EscalationReason, reason: str, priority: Priority = Priority.NORMAL) -> Handoff:
    return Handoff(
        category=category,
        reason=reason,
        recommended_action=_RECOMMENDED[category],
        priority=priority,
    )
