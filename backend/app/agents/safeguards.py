"""Compare what the language model reported with the customer's own words.

The keyword reader is strict about times, dates and cancellations. Where it finds one, the model
must agree. A disagreement is never resolved here: it goes to the executive.
"""

from datetime import date, timedelta

from app.agents.types import Intent, ReplyReading
from app.core.enums import Priority, SlotCode


def reconcile(model: ReplyReading, rules: ReplyReading, tomorrow: date) -> str | None:
    """Complete the model's reading with the fixed checks. Returns a conflict, if there is one."""
    if rules.cancels_and_rearranges or model.cancels_and_rearranges:
        model.cancels_and_rearranges = True
        model.intent = Intent.RESCHEDULE
    elif rules.intent is Intent.CANCEL and model.intent is not Intent.CANCEL:
        return "The words contain a cancellation that the model did not report"
    elif model.intent is Intent.CANCEL and rules.intent is not Intent.CANCEL:
        return "The model reported a cancellation that the words do not clearly contain"
    # The fixed rules find every clear opt-out before the model is asked, so this one is not clear.
    if model.intent is Intent.DO_NOT_CALL and rules.intent is not Intent.DO_NOT_CALL:
        return "The model reported a do-not-call request that the words do not clearly contain"
    if model.refuses_service and not rules.refuses_service:
        return "The model reported a refusal that the words do not clearly contain"
    # Only a clear yes settles a visit. Without one, the agent asks again.
    if model.intent is Intent.CONFIRM and rules.intent is not Intent.CONFIRM:
        model.intent = rules.intent
    model.keeps_booked_time = model.keeps_booked_time and rules.keeps_booked_time
    model.refuses_service = rules.refuses_service
    model.requires_human = model.requires_human or rules.requires_human
    if rules.urgency_level is Priority.URGENT:
        model.urgency_level = Priority.URGENT

    # The words decide which appliance was named, and a question must not get lost.
    model.appliance_type = rules.appliance_type or model.appliance_type
    if rules.question and not model.question:
        model.question, model.question_in_english = rules.question, None

    if conflict := _check_time(model, rules) or _check_day(model, rules, tomorrow):
        return conflict
    model.new_location = model.new_location or rules.new_location
    if not model.question:
        model.other_request = model.other_request or rules.other_request

    another_time = (
        _slots(model)
        or model.time_is_vague
        or model.new_location
        or model.other_request
        or model.intent is Intent.RESCHEDULE
        or model.preferred_date not in (None, tomorrow)
    )
    if rules.intent is Intent.RESCHEDULE and not another_time:
        return "The words ask for another time, which the model did not report"
    return None


def _check_time(model: ReplyReading, rules: ReplyReading) -> str | None:
    said, found = _slots(model), _slots(rules)
    if said and found and not said & found:
        return "The model reported another time than the words contain"
    if found:
        # Clock times are calculated by code, so "10 to 12" is never narrowed to one slot.
        model.preferred_time_slot = rules.preferred_time_slot
        model.possible_slots = rules.possible_slots
        model.keeps_booked_time = False
    elif said:
        # A time without a clear word for it is not definite enough to book.
        model.time_is_vague = True
    model.time_is_vague = model.time_is_vague or rules.time_is_vague
    return None


def _check_day(model: ReplyReading, rules: ReplyReading, tomorrow: date) -> str | None:
    if model.cancels_and_rearranges and model.preferred_date == tomorrow:
        model.preferred_date = None  # The day the customer cannot keep
    if rules.preferred_date and model.preferred_date not in (None, rules.preferred_date):
        return "The model reported another day than the words contain"
    model.preferred_date = rules.preferred_date or model.preferred_date
    today = tomorrow - timedelta(days=1)
    if model.preferred_date and not today <= model.preferred_date <= today + timedelta(days=366):
        return "The model reported a day that is not possible"
    return None


def _slots(reading: ReplyReading) -> set[SlotCode]:
    single = {reading.preferred_time_slot} if reading.preferred_time_slot else set()
    return single | set(reading.possible_slots)
