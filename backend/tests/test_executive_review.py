"""Executive review, from an unexpected request to the customer's answer about the decision.

The numbers match the ten scenarios the project owner asked for. Every test uses the real graph,
both databases and the HTTP API.
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from app.core.enums import (
    AllocationStatus,
    CallbackStatus,
    EscalationReason,
    EscalationStatus,
    ReviewAction,
    ReviewStage,
    SlotCode,
    VisitStatus,
)
from app.core.errors import InvalidStateError
from app.core.slots import SLOTS, tomorrow
from app.models import ExecutiveDecision, TechnicianSchedule, WaitingListEntry
from app.services.reviews import TRANSITIONS, move_to
from app.services.scheduling import allocate_visit
from tests.helpers import HANG_UP, NO_ANSWER, Desk, Json, key, kinds, says

TZ = ZoneInfo("Asia/Kolkata")
Appointment = tuple[Any, ...]


def appointment(desk: Desk, reference: str) -> Appointment:
    """Everything that must not change during a review."""
    visit = desk.visit(reference)
    return (
        visit.starts_at,
        visit.ends_at,
        desk.booked_slot(reference),
        visit.customer.address_line,
    )


def last_decision(desk: Desk, call: Json) -> ExecutiveDecision:
    return desk.case(call).decisions[-1]


def view(desk: Desk, call: Json) -> Json:
    """The case as the dashboard receives it."""
    cases = desk.client.get("/api/v1/escalations").json()
    found: Json = next(case for case in cases if case["id"] == call["escalation_id"])
    return found


@pytest.fixture
def wants_evening(desk: Desk) -> Json:
    """SHR-1002 is booked at 9 and asks for 4 to 6, which is free."""
    return desk.call("SHR-1002", key("1"), says("Noisy, near City Mall, change it to 4 to 6 pm"))


def test_1_alternative_time_request(desk: Desk, wants_evening: Json) -> None:
    case = view(desk, wants_evening)
    assert case["reason"] == "different_time"
    assert case["stage"] == "executive_review"
    assert case["customer_request"] == "Noisy, near City Mall, change it to 4 to 6 pm"
    assert case["requested_day"] == tomorrow(TZ).isoformat()
    assert case["requested_slots"] == ["evening"]
    assert "A technician is free then" in case["recommended_action"]
    assert case["customer"]["full_name"] == "Rohit Sharma"
    assert case["visit"]["starts_at"].endswith("T09:00:00+05:30")


def test_1_alternative_date_request(desk: Desk) -> None:
    call = desk.call("SHR-1002", key("3"), says("Noisy, near City Mall, day after tomorrow 4 pm"))
    case = desk.case(call)
    assert case.reason is EscalationReason.DIFFERENT_TIME
    assert case.requested_day is not None
    assert (case.requested_day - tomorrow(TZ)).days == 1


def test_2_alternative_location_request(desk: Desk) -> None:
    before = appointment(desk, "SHR-1001")
    call = desk.call("SHR-1001", key("1"), says("Not cooling, please come to my office"))
    case = view(desk, call)
    assert case["reason"] == "different_location"
    assert case["requested_location"] == "please come to my office"
    assert appointment(desk, "SHR-1001") == before

    refused = desk.executive(call, action="accept")
    assert refused.status_code == 409
    assert "new address" in refused.json()["error"]["message"]
    call = desk.executive(call, action="accept", address="Office 4, Station Road").json()
    assert "Office 4, Station Road" in call["conversation_history"][-1]["text"]
    assert appointment(desk, "SHR-1001") == before
    desk.respond(call, key("1"))
    assert appointment(desk, "SHR-1001") == (*before[:3], "Office 4, Station Road")


@pytest.mark.parametrize(
    "said",
    [
        "Not cooling, can you also repair my TV",
        "Not cooling, I want a refund",
        "please install a geyser",
        "मेरा टीवी भी ठीक कर दीजिए",
    ],
)
def test_unsupported_request(desk: Desk, said: str) -> None:
    before = appointment(desk, "SHR-1001")
    call = desk.call("SHR-1001", key("1"), says(said))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.UNSUPPORTED_REQUEST
    assert appointment(desk, "SHR-1001") == before


def test_3_executive_approval_is_stored_and_offered(desk: Desk, wants_evening: Json) -> None:
    call = desk.executive(wants_evening, action="accept", notes="Farhan is free").json()
    assert (call["call_status"], call["expects"]) == ("calling_back", "callback")
    assert "4 pm to 6 pm" in call["conversation_history"][-1]["text"]

    case = view(desk, call)
    assert case["stage"] == "pending_customer_acceptance"
    decision = case["decisions"][0]
    assert decision["action"] == "accept"
    assert decision["decided_by"] == "Asha"
    assert decision["notes"] == "Farhan is free"
    assert decision["callback_status"] == "pending"
    assert decision["proposed_starts_at"].endswith("T16:00:00+05:30")


def test_3_approval_of_a_request_that_fits_two_slots_needs_a_choice(desk: Desk) -> None:
    call = desk.call("SHR-1007", key("1"), says("Noisy, near City Mall, change it to 10 to 12"))
    assert desk.case(call).requested_slots == ["morning", "late_morning"]
    refused = desk.executive(call, action="accept")
    assert refused.status_code == 409
    assert "Choose which time" in refused.json()["error"]["message"]


def test_3_unavailable_slot_is_never_offered(desk: Desk) -> None:
    call = desk.call("SHR-1007", key("1"), says("Noisy, near City Mall, change it to 9 am"))
    refused = desk.executive(call, action="accept")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "slot_unavailable")
    case = desk.case(call)
    assert case.stage is ReviewStage.EXECUTIVE_REVIEW
    assert case.decisions == []


def test_4_executive_rejection_keeps_the_appointment(desk: Desk, wants_evening: Json) -> None:
    before = appointment(desk, "SHR-1002")
    call = desk.executive(wants_evening, action="reject").json()
    said = call["conversation_history"][-1]["text"]
    assert "cannot do what you asked" in said
    assert "9 am to 11 am" in said
    call = desk.respond(call, key("1")).json()
    assert kinds(call)[-1] == "CONFIRM_VISIT"
    assert appointment(desk, "SHR-1002") == before
    assert last_decision(desk, call).action is ReviewAction.REJECT
    assert last_decision(desk, call).callback_status is CallbackStatus.ACCEPTED


def test_5_customer_accepts(desk: Desk, wants_evening: Json) -> None:
    call = desk.executive(wants_evening, action="accept").json()
    call = desk.respond(call, key("1")).json()
    assert call["call_status"] == "completed"
    assert kinds(call)[1] == "RESCHEDULE_VISIT"
    visit = desk.visit("SHR-1002")
    assert (visit.status, visit.starts_at.hour) == (VisitStatus.CONFIRMED, 16)
    case = desk.case(call)
    assert (case.stage, case.status) == (ReviewStage.COMPLETED, EscalationStatus.RESOLVED)
    assert last_decision(desk, call).callback_status is CallbackStatus.ACCEPTED
    settled = desk.client.get("/api/v1/escalations?resolved=true").json()
    assert [item["id"] for item in settled] == [call["escalation_id"]]


def test_6_customer_rejects(desk: Desk, wants_evening: Json) -> None:
    before = appointment(desk, "SHR-1002")
    call = desk.executive(wants_evening, action="accept").json()
    call = desk.respond(call, says("No, not any more")).json()
    assert appointment(desk, "SHR-1002") == before
    assert last_decision(desk, call).callback_status is CallbackStatus.REJECTED
    assert last_decision(desk, call).customer_answer == "No, not any more"
    case = desk.case(call)
    assert case.stage is ReviewStage.EXECUTIVE_REVIEW
    assert "Appointment unchanged" in (case.customer_update or "")

    # The executive can close the case, and both decisions are kept.
    desk.resolve(call, action="keep", notes="Customer keeps the first time")
    case = desk.case(call)
    assert case.stage is ReviewStage.COMPLETED
    assert [decision.action for decision in case.decisions] == ["accept", "keep"]
    assert case.decisions[1].callback_status is CallbackStatus.NOT_NEEDED
    assert appointment(desk, "SHR-1002") == before


@pytest.mark.parametrize("silence", [NO_ANSWER, HANG_UP])
def test_7_customer_does_not_answer(desk: Desk, wants_evening: Json, silence: Json) -> None:
    before = appointment(desk, "SHR-1002")
    call = desk.executive(wants_evening, action="accept").json()
    call = desk.respond(call, silence).json()
    decision = last_decision(desk, call)
    assert (decision.callback_status, decision.callback_attempts) == (CallbackStatus.NO_ANSWER, 1)
    assert desk.case(call).stage is ReviewStage.PENDING_CUSTOMER_ACCEPTANCE
    desk.respond(call, silence)
    call = desk.respond(call, silence).json()
    assert desk.case(call).stage is ReviewStage.EXECUTIVE_REVIEW
    assert last_decision(desk, call).callback_attempts == 3
    assert appointment(desk, "SHR-1002") == before


def test_7_customer_answers_the_second_call(desk: Desk, wants_evening: Json) -> None:
    call = desk.executive(wants_evening, action="accept").json()
    desk.respond(call, NO_ANSWER)
    desk.respond(call, key("1"))
    assert desk.visit("SHR-1002").starts_at.hour == 16
    assert last_decision(desk, call).callback_status is CallbackStatus.ACCEPTED


def test_8_slot_becomes_unavailable_before_acceptance(desk: Desk, wants_evening: Json) -> None:
    before = appointment(desk, "SHR-1002")
    call = desk.executive(wants_evening, action="accept").json()
    evening = SLOTS[SlotCode.EVENING].on(tomorrow(TZ), TZ)
    allocate_visit(desk.session, desk.visit("SHR-1005").id, *evening)
    desk.session.commit()

    call = desk.respond(call, key("1")).json()
    assert "just taken" in call["conversation_history"][-1]["text"]
    assert appointment(desk, "SHR-1002") == before
    assert last_decision(desk, call).callback_status is CallbackStatus.SLOT_TAKEN
    assert desk.case(call).stage is ReviewStage.EXECUTIVE_REVIEW


def test_9_booking_is_unchanged_at_every_step_of_the_review(
    desk: Desk, wants_evening: Json
) -> None:
    before = appointment(desk, "SHR-1002")
    waiting = (
        select(func.count())
        .select_from(WaitingListEntry)
        .where(WaitingListEntry.promoted_visit_id.is_not(None))
    )
    call = wants_evening
    steps: list[tuple[Json, Json]] = [
        ({"action": "clarify", "message": "Is anyone home in the evening?"}, says("Yes, I am")),
        ({"action": "reject"}, key("2")),
        ({"action": "cancel"}, key("2")),
        ({"action": "accept"}, key("2")),
    ]
    for decision, answer in steps:
        call = desk.executive(call, **decision).json()
        assert appointment(desk, "SHR-1002") == before
        call = desk.respond(call, answer).json()
        assert appointment(desk, "SHR-1002") == before
    assert desk.session.scalar(waiting) == 0  # No slot was released to anyone else
    assert len(desk.case(call).decisions) == 4


def test_10_no_double_booking_when_two_customers_accept_the_same_slot(desk: Desk) -> None:
    """One evening place is left for a washing machine. Both are offered it, and both accept."""
    calls = [
        desk.call(reference, key("1"), says("Noisy, near City Mall, change it to 4 to 6 pm"))
        for reference in ("SHR-1002", "SHR-1008")
    ]
    before = {name: appointment(desk, name) for name in ("SHR-1002", "SHR-1008")}
    calls = [desk.executive(call, action="accept").json() for call in calls]
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda call: desk.respond(call, key("1")).json(), calls))

    assert sorted(answer["call_status"] for answer in answers) == ["completed", "waiting_for_human"]
    moved = [name for name in before if appointment(desk, name) != before[name]]
    assert len(moved) == 1
    booked = TechnicianSchedule.status == AllocationStatus.BOOKED
    pairs = desk.session.execute(
        select(TechnicianSchedule.technician_id, TechnicianSchedule.starts_at).where(booked)
    ).all()
    assert len(pairs) == len(set(pairs))


# --- Clarification, notes and stages ---


def test_clarification(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("Not cooling, I have moved to a new address"))
    assert desk.executive(call, action="clarify").status_code == 422
    call = desk.executive(call, action="clarify", message="What is your new address?").json()
    assert call["expects"] == "callback_reply"
    assert call["conversation_history"][-1]["text"].endswith("What is your new address?")
    assert desk.respond(call, key("1")).status_code == 409  # A question needs words

    call = desk.respond(call, says("7 New Road, Baner")).json()
    decision = last_decision(desk, call)
    assert decision.callback_status is CallbackStatus.ANSWERED
    assert decision.customer_answer == "7 New Road, Baner"
    assert desk.case(call).stage is ReviewStage.EXECUTIVE_REVIEW


def test_notes(desk: Desk, wants_evening: Json) -> None:
    url = f"/api/v1/escalations/{wants_evening['escalation_id']}/notes"
    assert desk.client.post(url, json={"operator": "Asha", "note": "  "}).status_code == 422
    for note in ("Called the technician", "He can come"):
        response = desk.client.post(url, json={"operator": "Asha", "note": note})
        assert response.status_code == 201
    assert [note["note"] for note in view(desk, wants_evening)["notes"]] == [
        "Called the technician",
        "He can come",
    ]
    call = desk.executive(wants_evening, action="accept").json()
    assert "technician" not in call["conversation_history"][-1]["text"]  # Never read out
    unknown = f"/api/v1/escalations/{uuid.uuid4()}/notes"
    assert desk.client.post(unknown, json={"operator": "A", "note": "x"}).status_code == 404


def test_repeated_approval_is_refused(desk: Desk, wants_evening: Json) -> None:
    call = desk.executive(wants_evening, action="accept").json()
    assert desk.executive(call, action="accept").status_code == 409
    desk.respond(call, key("1"))
    assert desk.executive(call, action="accept").status_code == 409
    assert len(desk.case(call).decisions) == 1


def test_stages_only_move_along_the_allowed_transitions(desk: Desk, wants_evening: Json) -> None:
    case = desk.case(wants_evening)
    for start, allowed in TRANSITIONS.items():
        for target in ReviewStage:
            case.stage = start
            if target is start or target in allowed:
                move_to(case, target)
            else:
                with pytest.raises(InvalidStateError):
                    move_to(case, target)
    desk.session.rollback()


def test_accepting_the_booked_time_does_not_release_it(desk: Desk, wants_evening: Json) -> None:
    before = appointment(desk, "SHR-1002")
    call = desk.executive(wants_evening, action="move", slot="morning").json()
    call = desk.respond(call, key("1")).json()
    assert kinds(call) == ["HUMAN_HANDOFF", "CONFIRM_VISIT"]
    assert appointment(desk, "SHR-1002") == before
