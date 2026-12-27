"""A customer who asks for anything new must never hear that the booked time is confirmed.

Each reply comes after pressing 1 for a visit that is booked from 4 to 6 pm.
"""

from datetime import date

import pytest

from app.agents import detail, policy
from app.agents.fallback import read_reply
from app.agents.types import AssignedSlot, DecisionType
from app.core.enums import ApplianceType, EscalationReason, SlotCode
from app.graph.state import CallState

TOMORROW = date(2030, 1, 15)
KNOWN = "not heating, near SBI, "


def choose(reply: str) -> policy.Choice:
    state: CallState = {
        "customer_choice": "confirm",
        "last_input": {"type": "text", "value": reply},
        "times_asked": {"all": 1},
    }
    state |= detail.merge(state, read_reply(reply, "all", TOMORROW))  # type: ignore[typeddict-item]
    booked = AssignedSlot(day=TOMORROW, slot=SlotCode.EVENING)
    facts = policy.Facts(TOMORROW, ApplianceType.MICROWAVE, booked, free=[SlotCode.AFTERNOON])
    return policy.choose(state, facts)


@pytest.mark.parametrize(
    "reply",
    [
        "I want it earlier",
        "can you come later in the day",
        "4 to 6 will not work, come at 11",
        "come on 20th January",
        "come next week",
        "come after 2 days",
        "come today itself",
        "is 12 o clock possible",
        "before noon please",
        "before 11",
        "half past ten",
        "make it 11",
        "come at 1 pm",
        "after 7 pm only",
        "but not in the evening",
        "do not come at 4, come at 11",
        "I don't want it at 4",
        "agle hafte aana",
        "7 baje ke baad aana",
        "20 tarikh ko aana",
        "4 baje mat aana",
        "अगले हफ्ते आइए",
        "7 बजे के बाद आइए",
        "come to my office",
        "naye ghar par aana",
        "नए घर पर आइए",
        "I am at my sister's house now, come there",
        "come when my son is at home",
        "send a lady technician",
        "bring a new plate",
        "call my wife first",
        "I want to pay online",
        "it is repaired already, do not come",
        "no need to come",
        "mat aana, theek ho gaya",
        "मत आइए, ठीक हो गया",
        "I bought a new one",
    ],
)
def test_something_new_goes_to_the_executive(reply: str) -> None:
    assert choose(KNOWN + reply).decision is DecisionType.HUMAN_HANDOFF


@pytest.mark.parametrize(
    "reply",
    [
        "I felt current when I touched it",
        "it gave me a current",
        "jhatka lagta hai",
        "there was a short circuit",
        "the wire is melting",
        "gas is leaking",
    ],
)
def test_danger(reply: str) -> None:
    handoff = choose(KNOWN + reply).handoff
    assert handoff and handoff.category is EscalationReason.SAFETY_RISK


@pytest.mark.parametrize(
    "reply",
    [
        "yes come",
        "please come soon",
        "please come on time",
        "please send the technician tomorrow",
        "jaldi aana",
        "कल आइए",
        "evening is fine",
        "do not cancel",
        "cancel mat karna",
        "it stopped at 9 pm yesterday",
        "the display does not come on",
        "water comes out",
        "the timer is stuck at 10",
        "it stops after 10 minutes",
        "I live next to my uncle's house",
        "5th floor",
    ],
)
def test_ordinary_replies_still_confirm(reply: str) -> None:
    assert choose(KNOWN + reply).decision is DecisionType.CONFIRM_VISIT


def test_only_a_clear_cancel_cancels() -> None:
    assert choose("please cancel the visit").decision is DecisionType.CANCEL_VISIT
    assert choose("I don't want it any more").decision is DecisionType.CANCEL_VISIT
    assert choose("I don't want it in the morning").decision is not DecisionType.CANCEL_VISIT


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("come on 20th January", date(2030, 1, 20)),
        ("come on Jan 20", date(2030, 1, 20)),
        ("on the 3rd", date(2030, 2, 3)),
        ("20 तारीख को आइए", date(2030, 1, 20)),
        ("come today", date(2030, 1, 14)),
        ("I live on the 5th floor", None),
        ("on 31 February", None),
    ],
)
def test_dates(text: str, day: date | None) -> None:
    assert read_reply(text, "all", TOMORROW).preferred_date == day
