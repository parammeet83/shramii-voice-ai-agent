"""The owner's decisions on benchmark cases 2 and 6, and close variations of them."""

import pytest
from sqlalchemy import func, select

from app.core.enums import EscalationReason, EscalationStatus, VisitStatus, WaitingStatus
from app.models import DoNotCallEntry, HumanEscalation, WaitingListEntry
from app.services.calls import recover_calls
from tests.helpers import Desk, Json, key, kinds, says

CASE_2 = "I cannot attend tomorrow. Please cancel my current appointment and arrange another day."
CASE_6 = "Mujhe dobara phone mat karna. Main abhi service nahi chahta."


def count(desk: Desk, model: type) -> int:
    desk.session.expire_all()
    return desk.session.scalar(select(func.count()).select_from(model)) or 0


def promoted(desk: Desk) -> int:
    query = select(WaitingListEntry).where(WaitingListEntry.status == WaitingStatus.SCHEDULED)
    return len(desk.session.scalars(query).all())


@pytest.mark.parametrize(
    "first", [[], [key("1")], [key("3")]], ids=["menu", "pressed 1", "pressed 3"]
)
@pytest.mark.parametrize(
    "said",
    [
        CASE_2,
        "Cancel this visit and book another date",
        "Please cancel tomorrow, come next week instead",
        "Yeh visit cancel kar do aur kisi aur din aana",
        "कल की विज़िट रद्द कर दीजिए और दूसरे दिन आइए",
    ],
)
def test_cancel_and_arrange_another_day(desk: Desk, first: list[Json], said: str) -> None:
    before = desk.booked_slot("SHR-1003")
    call = desk.call("SHR-1003", *first, says(said))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert call["expects"] is None
    assert desk.booked_slot("SHR-1003") == before
    assert desk.visit("SHR-1003").status is VisitStatus.NEEDS_HUMAN
    assert promoted(desk) == 0
    case = desk.case(call)
    assert case.reason is EscalationReason.DIFFERENT_TIME
    assert case.requested_day is None


def test_the_executive_then_moves_the_visit(desk: Desk) -> None:
    call = desk.call("SHR-1002", key("1"), says(CASE_2))
    assert desk.executive(call, action="move", slot="evening").status_code == 200
    assert (desk.booked_slot("SHR-1002") or ("", 0))[1] != 16
    accepted = desk.respond(call, key("1")).json()
    assert "RESCHEDULE_VISIT" in kinds(accepted)


@pytest.mark.parametrize("said", ["Please cancel the visit", "cancel kar do", "रद्द कर दीजिए"])
def test_a_clear_cancellation_still_cancels(desk: Desk, said: str) -> None:
    call = desk.call("SHR-1003", key("1"), says(said))
    assert kinds(call)[0] == "CANCEL_VISIT"
    assert desk.booked_slot("SHR-1003") is None


@pytest.mark.parametrize(
    "first", [[], [key("1")], [key("3")]], ids=["menu", "pressed 1", "pressed 3"]
)
@pytest.mark.parametrize(
    "said",
    [
        CASE_6,
        "Do not call me again. I do not want the repair",
        "Stop calling me and cancel the visit",
        "मुझे दोबारा कॉल मत करना, मुझे सर्विस नहीं चाहिए",
    ],
)
def test_no_more_calls_and_no_service(desk: Desk, first: list[Json], said: str) -> None:
    call = desk.call("SHR-1003", *first, says(said))
    assert kinds(call) == ["DO_NOT_CALL", "ASSIGN_WAITLIST_CUSTOMER"]
    assert call["call_status"] == "completed"
    assert call["human_handoff_required"] is False
    assert count(desk, DoNotCallEntry) == 1
    assert count(desk, HumanEscalation) == 0
    visit = desk.visit("SHR-1003")
    assert visit.status is VisitStatus.CANCELLED
    assert desk.booked_slot("SHR-1003") is None

    visit.status = VisitStatus.SCHEDULED  # Even if someone puts the visit back
    desk.session.commit()
    again = desk.call("SHR-1003")
    assert (again["call_status"], again["conversation_history"]) == ("not_called", [])


def test_only_opting_out_keeps_a_confirmed_visit(desk: Desk) -> None:
    before = desk.booked_slot("SHR-1003")
    call = desk.call("SHR-1003", key("1"), says("Fine, but do not call me again"))
    assert kinds(call) == ["DO_NOT_CALL"]
    assert desk.booked_slot("SHR-1003") == before
    assert desk.visit("SHR-1003").status is VisitStatus.CONFIRMED


def test_danger_is_stronger_than_refusing_the_service(desk: Desk) -> None:
    before = desk.booked_slot("SHR-1003")
    call = desk.call("SHR-1003", key("1"), says(f"There is a burning smell. {CASE_6}"))
    assert desk.case(call).reason is EscalationReason.SAFETY_RISK
    assert desk.booked_slot("SHR-1003") == before


def test_no_more_calls_and_no_service_during_a_call_back(desk: Desk) -> None:
    call = desk.call("SHR-1003", key("1"), says("Not heating, near the mall, come at 2 pm"))
    desk.executive(call, action="keep")
    ended = desk.respond(call, says(CASE_6)).json()
    assert ended["call_status"] == "completed"
    assert "CANCEL_VISIT" in kinds(ended)
    assert desk.visit("SHR-1003").status is VisitStatus.CANCELLED
    assert desk.case(call).status is EscalationStatus.RESOLVED
    assert count(desk, DoNotCallEntry) == 1
    assert recover_calls() == 0
