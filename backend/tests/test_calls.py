"""Whole calls through the real graph and both databases, using the HTTP API."""

import uuid
from collections.abc import Iterator
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableLambda
from sqlalchemy import delete, func, select
from sqlalchemy.exc import OperationalError

from app.agents import decision as decision_agent
from app.agents.types import ReplyReading
from app.core.enums import (
    AllocationStatus,
    CallOutcome,
    EscalationReason,
    EscalationStatus,
    Priority,
    SlotCode,
    VisitStatus,
    WaitingStatus,
)
from app.core.slots import SLOTS, tomorrow
from app.graph.workflow import close_workflow
from app.models import (
    DoNotCallEntry,
    TechnicianSchedule,
    Visit,
    WaitingListEntry,
)
from app.services import call_records
from app.services.scheduling import allocate_visit
from app.services.waiting_list import eligible_entries
from tests.helpers import HANG_UP, NO_ANSWER, Desk, Json, key, kinds, says

TZ = ZoneInfo("Asia/Kolkata")
# --- Routing ---


def test_opening_message(desk: Desk) -> None:
    call = desk.call("SHR-1001")
    assert call["expects"] == "key"
    assert call["conversation_history"][0]["text"] == (
        "Hello! This is Shramii AI calling regarding your appliance repair appointment scheduled "
        "for tomorrow.\nPress 1 to confirm tomorrow's visit, 2 to cancel, or 3 to reschedule."
    )


def test_confirmation(desk: Desk) -> None:
    before = desk.booked_slot("SHR-1001")
    call = desk.call(
        "SHR-1001", key("1"), says("The fridge is leaking water, and it is near the bus stop")
    )
    assert kinds(call) == ["CONFIRM_VISIT"]
    assert call["call_status"] == "completed"
    assert call["decisions"][0]["technician_id"] == before[0]  # type: ignore[index]
    assert call["decisions"][0]["assigned_slot"]["slot"] == "morning"
    visit = desk.visit("SHR-1001")
    assert visit.status is VisitStatus.CONFIRMED
    assert visit.issue_description == "The fridge is leaking water"
    assert visit.customer.landmark == "near the bus stop"
    assert desk.booked_slot("SHR-1001") == before
    assert desk.outcomes(call) == [(CallOutcome.CONFIRMED, "1"), (CallOutcome.CONFIRMED, None)]


def test_cancellation_frees_the_slot_for_the_waiting_list(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("2"))
    assert kinds(call) == ["CANCEL_VISIT", "ASSIGN_WAITLIST_CUSTOMER"]
    assert desk.visit("SHR-1001").status is VisitStatus.CANCELLED
    assert desk.booked_slot("SHR-1001") is None
    assert "cancelled" in call["conversation_history"][-1]["text"]

    entry = desk.session.scalars(
        select(WaitingListEntry).where(WaitingListEntry.status == WaitingStatus.SCHEDULED)
    ).one()
    # The only high-priority customer, a refrigerator, and any time suits them
    assert entry.customer.full_name == "Vikram Chavan"
    promoted = desk.session.get_one(Visit, entry.promoted_visit_id)
    assert (promoted.status, promoted.starts_at.hour) == (VisitStatus.SCHEDULED, 9)
    assert call["decisions"][1]["visit_id"] == str(promoted.id)
    assert call["decisions"][1]["technician_id"]


def test_failed_cancellation_is_not_announced(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    """The slot is released and the customer told only after the transaction succeeds."""
    before = desk.booked_slot("SHR-1001")
    call = desk.call("SHR-1001")

    def fail(*_: Any) -> None:
        raise OperationalError("UPDATE", {}, Exception("connection lost"))

    with monkeypatch.context() as patch:
        patch.setattr(decision_agent, "booking_result", fail)
        assert desk.respond(call, key("2")).status_code == 503
    assert desk.visit("SHR-1001").status is VisitStatus.SCHEDULED
    assert desk.booked_slot("SHR-1001") == before

    # The run is saved, so the same message continues it once the database is back.
    call = desk.respond(call, key("2")).json()
    assert kinds(call)[0] == "CANCEL_VISIT"
    assert desk.visit("SHR-1001").status is VisitStatus.CANCELLED
    assert desk.outcomes(call) == [(CallOutcome.CANCELLED, "2")]


def test_reschedule_to_a_free_slot(desk: Desk) -> None:
    call = desk.call(
        "SHR-1002", key("3"), says("Machine is noisy. Near City Mall. I prefer 4 to 6 pm.")
    )
    assert kinds(call)[0] == "RESCHEDULE_VISIT"
    assert call["scheduled_slot"] == {"day": tomorrow(TZ).isoformat(), "slot": "evening"}
    visit = desk.visit("SHR-1002")
    assert (visit.status, visit.starts_at.hour) == (VisitStatus.CONFIRMED, 16)


def test_full_slot_goes_to_the_executive(desk: Desk) -> None:
    call = desk.call("SHR-1007", key("3"), says("Noisy fridge, near City Mall, 9 am"))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert "call you back" in call["conversation_history"][-1]["text"]
    case = desk.case(call)
    assert case.reason is EscalationReason.DIFFERENT_TIME
    assert "9 am to 11 am. Booked: " in case.summary
    assert case.recommended_action == f"Free on {tomorrow(TZ):%d %b}: 2 pm to 4 pm, 4 pm to 6 pm"
    assert desk.visit("SHR-1007").starts_at.hour == 14


def test_another_day_goes_to_the_executive(desk: Desk) -> None:
    call = desk.call("SHR-1007", key("3"), says("Noisy fridge, near City Mall, day after tomorrow"))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.DIFFERENT_TIME


def test_offered_slot_taken_by_someone_else(desk: Desk) -> None:
    """The agent offers the last evening place, and another customer gets it first."""
    call = desk.call("SHR-1002", key("3"))
    assert "4 pm to 6 pm" in str(call["conversation_history"]) or "4 से 6" in str(call)
    evening = SLOTS[SlotCode.EVENING].on(tomorrow(TZ), TZ)
    allocate_visit(desk.session, desk.visit("SHR-1005").id, *evening)
    desk.session.commit()
    call = desk.respond(call, says("Noisy machine, near City Mall, 4 to 6 pm")).json()
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.visit("SHR-1002").starts_at.hour == 9


def test_wrong_key_repeats_the_menu_then_hands_over(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("7"))
    assert kinds(call) == ["INVALID_INPUT_RETRY"]
    assert call["expects"] == "key"
    assert "not one of the choices" in call["conversation_history"][-1]["text"]

    desk.respond(call, key("9"))
    call = desk.respond(call, key("0")).json()
    assert kinds(call) == ["INVALID_INPUT_RETRY", "INVALID_INPUT_RETRY", "HUMAN_HANDOFF"]
    assert desk.outcomes(call) == [
        (CallOutcome.INVALID_KEY, "7"),
        (CallOutcome.INVALID_KEY, "9"),
        (CallOutcome.INVALID_KEY, "0"),
    ]


def test_wrong_key_then_valid_key(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("7"), key("1"), says("Not cooling, near the bus stop"))
    assert kinds(call) == ["INVALID_INPUT_RETRY", "CONFIRM_VISIT"]


def test_no_answer_keeps_the_slot_and_the_third_goes_to_a_person(desk: Desk) -> None:
    for _ in range(2):
        call = desk.call("SHR-1001", NO_ANSWER)
        assert kinds(call) == ["NO_ANSWER_RETRY"]
        assert call["call_status"] == "no_answer"
        assert desk.visit("SHR-1001").status is VisitStatus.SCHEDULED
    call = desk.call("SHR-1001", NO_ANSWER)
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.UNREACHABLE
    assert desk.outcomes(call) == [(CallOutcome.NO_ANSWER, None)]


# --- The latest statement wins ---


def test_confirming_then_not_home_becomes_a_reschedule(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("Actually, I will not be home"))
    assert call["customer_choice"] == "reschedule"
    assert call["expects"] == "reply"
    assert desk.visit("SHR-1001").status is VisitStatus.SCHEDULED
    assert desk.outcomes(call) == [
        (CallOutcome.CONFIRMED, "1"),
        (CallOutcome.RESCHEDULE_REQUESTED, None),
    ]
    call = desk.respond(call, says("4 to 6 pm")).json()
    call = desk.respond(call, says("It does not cool")).json()
    call = desk.respond(call, says("Near the bus stop")).json()
    assert kinds(call)[0] == "RESCHEDULE_VISIT"
    assert desk.visit("SHR-1001").starts_at.hour == 16


def test_asking_for_another_time_after_confirming_is_not_a_confirmation(desk: Desk) -> None:
    """From a real call: the booked time was mentioned first, and wrongly confirmed."""
    call = desk.call(
        "SHR-1009",
        key("1"),
        says(
            "my microwave is not getting the power supply and my book time is 4:00 p.m. to "
            "6:00 p.m. can I change is to between 10:00 a.m. to 12:00 p.m. and the landmark near "
            "my home is Mandal traders"
        ),
    )
    assert call["customer_choice"] == "reschedule"
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert "your booked time stays as it is" in call["conversation_history"][-1]["text"]
    assert desk.visit("SHR-1009").status is VisitStatus.NEEDS_HUMAN
    case = desk.case(call)
    assert case.reason is EscalationReason.DIFFERENT_TIME
    assert "9 am to 11 am or 11 am to 1 pm" in case.summary
    assert desk.visit("SHR-1009").customer.landmark == "Mandal traders"


def test_free_time_the_agent_did_not_offer_still_goes_to_the_executive(desk: Desk) -> None:
    call = desk.call("SHR-1002", key("1"), says("Noisy, near City Mall, change it to 4 to 6 pm"))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert "A technician is free then" in (desk.case(call).recommended_action or "")
    assert desk.visit("SHR-1002").starts_at.hour == 9


@pytest.mark.parametrize(
    "said",
    [
        "Not cooling, please come to my office near City Mall",
        "Not cooling, I have shifted to a new house",
        "fridge thanda nahi karta, pata badal gaya hai",
    ],
)
def test_another_location_goes_to_the_executive(desk: Desk, said: str) -> None:
    landmark = desk.visit("SHR-1001").customer.landmark
    call = desk.call("SHR-1001", key("1"), says(said))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.DIFFERENT_LOCATION
    assert desk.visit("SHR-1001").customer.landmark == landmark


# --- The executive decides, and the agent calls the customer back ---


@pytest.fixture
def other_time(desk: Desk) -> Json:
    """A customer booked at 9 who wants 4 to 6, which is with the executive now."""
    return desk.call("SHR-1002", key("1"), says("Noisy, near City Mall, change it to 4 to 6 pm"))


def test_customer_accepts_the_executives_decision(desk: Desk, other_time: Json) -> None:
    call = desk.executive(other_time, action="move", slot="evening").json()
    assert (call["call_status"], call["expects"]) == ("calling_back", "callback")
    said = call["conversation_history"][-1]["text"]
    assert "customer care executive" in said
    assert "4 pm to 6 pm" in said
    # Nothing changes until the customer agrees.
    assert desk.visit("SHR-1002").starts_at.hour == 9
    assert desk.case(call).status is EscalationStatus.IN_PROGRESS
    assert desk.client.get("/api/v1/escalations").json()[0]["calling_back"] is True

    call = desk.respond(call, key("1")).json()
    assert call["call_status"] == "completed"
    assert kinds(call) == ["HUMAN_HANDOFF", "RESCHEDULE_VISIT", "ASSIGN_WAITLIST_CUSTOMER"]
    assert "confirmed" in call["conversation_history"][-1]["text"]
    visit = desk.visit("SHR-1002")
    assert (visit.status, visit.starts_at.hour) == (VisitStatus.CONFIRMED, 16)
    assert desk.case(call).status is EscalationStatus.RESOLVED


@pytest.mark.parametrize(
    "answer", [key("2"), says("No, that does not suit me"), says("Yes but at 2 pm")]
)
def test_customer_does_not_accept(desk: Desk, other_time: Json, answer: Json) -> None:
    call = desk.executive(other_time, action="move", slot="evening").json()
    call = desk.respond(call, answer).json()
    assert call["call_status"] == "waiting_for_human"
    assert desk.visit("SHR-1002").starts_at.hour == 9
    case = desk.case(call)
    assert case.status is EscalationStatus.OPEN
    assert (case.customer_update or "").startswith("The customer did not accept")
    # The executive can decide again.
    call = desk.executive(call, action="keep").json()
    call = desk.respond(call, says("yes that is fine")).json()
    assert kinds(call)[-1] == "CONFIRM_VISIT"
    assert desk.visit("SHR-1002").starts_at.hour == 9


def test_agent_announces_a_call_from_the_executive(desk: Desk, other_time: Json) -> None:
    at = f"{tomorrow(TZ).isoformat()}T08:30"
    call = desk.executive(other_time, action="human_call", call_at=at).json()
    assert "phone you personally" in call["conversation_history"][-1]["text"]
    assert "8:30 am" in call["conversation_history"][-1]["text"]
    call = desk.respond(call, key("1")).json()
    # The case stays with the executive until they have made that call.
    assert call["call_status"] == "waiting_for_human"
    case = desk.case(call)
    assert case.status is EscalationStatus.IN_PROGRESS
    assert case.customer_update == "The customer knows when you will call"
    assert case.human_call_at is not None
    assert case.human_call_at.astimezone(TZ).strftime("%H:%M") == "08:30"

    done = desk.resolve(call, action="move", slot="evening").json()
    assert done["call_status"] == "completed"
    assert desk.visit("SHR-1002").starts_at.hour == 16


def test_unanswered_call_back_is_tried_three_times(desk: Desk, other_time: Json) -> None:
    call = desk.executive(other_time, action="move", slot="evening").json()
    for _ in range(2):
        call = desk.respond(call, NO_ANSWER).json()
        assert call["expects"] == "callback"
    call = desk.respond(call, NO_ANSWER).json()
    assert call["call_status"] == "waiting_for_human"
    assert "No answer, attempt 3 of 3" in (desk.case(call).customer_update or "")


def test_slot_taken_before_the_customer_accepts(desk: Desk, other_time: Json) -> None:
    call = desk.executive(other_time, action="move", slot="evening").json()
    evening = SLOTS[SlotCode.EVENING].on(tomorrow(TZ), TZ)
    allocate_visit(desk.session, desk.visit("SHR-1005").id, *evening)
    desk.session.commit()
    response = desk.respond(call, key("1"))
    assert response.status_code == 200
    call = response.json()
    assert "just taken" in call["conversation_history"][-1]["text"]
    assert call["call_status"] == "waiting_for_human"
    assert desk.visit("SHR-1002").starts_at.hour == 9


def test_new_address_and_message(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("Not cooling, I have moved to a new address"))
    call = desk.executive(
        call, action="keep", address="7 New Road, Baner", message="The visit costs 300 rupees."
    ).json()
    said = call["conversation_history"][-1]["text"]
    assert "7 New Road, Baner" in said
    assert "300 rupees" in said
    assert desk.visit("SHR-1001").customer.address_line != "7 New Road, Baner"
    desk.respond(call, key("1"))
    assert desk.visit("SHR-1001").customer.address_line == "7 New Road, Baner"


def test_call_back_survives_a_restart(desk: Desk, other_time: Json) -> None:
    call = desk.executive(other_time, action="move", slot="evening").json()
    close_workflow()
    assert desk.respond(call, key("1")).json()["call_status"] == "completed"


def test_executive_requests_that_cannot_work(desk: Desk, other_time: Json) -> None:
    full = desk.executive(other_time, action="move", slot="late_morning")
    assert full.status_code == 409
    past = desk.executive(other_time, action="human_call", call_at="2020-01-01T10:00")
    assert (past.status_code, past.json()["error"]["code"]) == (422, "invalid_period")
    assert desk.executive(other_time, action="human_call").status_code == 422
    call = desk.executive(other_time, action="keep").json()
    assert desk.executive(call, action="keep").status_code == 409  # Already calling back


def test_customers_who_opted_out_are_not_called_back(desk: Desk) -> None:
    call = desk.call("SHR-1001", says("Do not call me again"))
    refused = desk.executive(call, action="keep")
    assert refused.status_code == 409
    assert "asked not to be called" in refused.json()["error"]["message"]
    assert desk.resolve(call, action="keep").status_code == 200


def test_yes_does_not_bring_back_the_old_time(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("3"), says("yes"))
    assert call["customer_choice"] == "reschedule"
    assert desk.visit("SHR-1001").status is VisitStatus.SCHEDULED


def test_keeping_the_booked_time_after_all(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("3"), says("Not cooling, near the depot, keep the same time"))
    assert kinds(call) == ["CONFIRM_VISIT"]


def test_confirming_then_cancelling_cancels(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("No, please cancel it"))
    assert kinds(call)[0] == "CANCEL_VISIT"
    assert desk.visit("SHR-1001").status is VisitStatus.CANCELLED


def test_agreeing_to_a_time_does_not_undo_a_reschedule(desk: Desk) -> None:
    call = desk.call(
        "SHR-1002", key("3"), says("Noisy, near City Mall"), says("Yes, 4 to 6 pm is fine")
    )
    assert kinds(call)[0] == "RESCHEDULE_VISIT"


# --- Human handoff ---


def test_burning_smell_is_urgent_and_waits_for_a_person(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("There is a burning smell from the fridge"))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert call["call_status"] == "waiting_for_human"
    assert "Do not touch the appliance" in call["conversation_history"][-1]["text"]
    assert desk.visit("SHR-1001").priority is Priority.URGENT

    case = desk.client.get("/api/v1/escalations").json()[0]
    assert (case["reason"], case["priority"]) == ("safety_risk", "urgent")
    assert case["recommended_action"].startswith("Phone the customer now")
    assert case["customer"]["full_name"] == "Ananya Deshpande"
    assert case["visit"]["reference"] == "SHR-1001"
    assert [turn["speaker"] for turn in case["conversation_history"]].count("customer") == 2
    assert desk.mongo["agent_decision_logs"].count_documents({"sent_to_human": True}) == 1


def test_vague_time_goes_to_a_person(desk: Desk) -> None:
    call = desk.call(
        "SHR-1001",
        key("3"),
        says("Come sometime after lunch, maybe"),
        says("Not cooling"),
        says("near the bus stop"),
    )
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.UNCLEAR_RESPONSE


def test_unreadable_replies_go_to_a_person(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("3"), *[says("hmm")] * 10)
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.LOW_CONFIDENCE


def test_other_appliance_goes_to_a_person(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("The microwave does not heat, near the bus stop"))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert "microwave" in call["handoff_reason"]


def test_price_question_is_passed_on_without_blocking_the_visit(desk: Desk) -> None:
    call = desk.call(
        "SHR-1001",
        key("1"),
        says("It does not cool, near the bus stop. How much will the repair cost?"),
    )
    assert kinds(call) == ["CONFIRM_VISIT"]
    assert desk.visit("SHR-1001").status is VisitStatus.CONFIRMED
    case = desk.case(call)
    assert case.reason is EscalationReason.UNANSWERED_QUESTION
    assert "How much will the repair cost?" in case.summary


def test_operator_moves_the_visit(desk: Desk) -> None:
    call = desk.call("SHR-1002", key("1"), says("There is smoke"))
    done = desk.resolve(call, action="move", slot="evening").json()
    assert done["call_status"] == "completed"
    assert kinds(done)[:2] == ["HUMAN_HANDOFF", "RESCHEDULE_VISIT"]
    # The freed morning slot is filled after a person's decision too.
    assert kinds(done)[2] == "ASSIGN_WAITLIST_CUSTOMER"
    assert desk.visit("SHR-1002").starts_at.hour == 16
    case = desk.case(call)
    assert (case.status, case.assigned_to) == (EscalationStatus.RESOLVED, "Asha")
    assert desk.resolve(call, action="keep").status_code == 409


def test_operator_choosing_a_full_slot_can_try_again(desk: Desk) -> None:
    call = desk.call("SHR-1007", key("1"), says("There is smoke"))
    refused = desk.resolve(call, action="move", slot="morning")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "slot_unavailable"
    assert desk.case(call).status is EscalationStatus.OPEN
    assert desk.resolve(call, action="keep").status_code == 200
    assert desk.visit("SHR-1007").status is VisitStatus.CONFIRMED


# --- Do not call, declining and hanging up ---


def test_do_not_call_is_registered_and_respected(desk: Desk) -> None:
    call = desk.call("SHR-1001", says("Do not call me again"))
    assert kinds(call) == ["DO_NOT_CALL"]
    phone = desk.visit("SHR-1001").customer.phone_number
    assert desk.session.scalars(select(DoNotCallEntry.phone_number)).all() == [phone]
    assert desk.booked_slot("SHR-1001") is not None
    assert desk.case(call).reason is EscalationReason.CUSTOMER_REQUEST

    visit = desk.visit("SHR-1001")
    visit.status = VisitStatus.SCHEDULED
    desk.session.commit()
    call = desk.call("SHR-1001")
    assert call["call_status"] == "not_called"
    assert call["conversation_history"] == []


def test_do_not_call_after_confirming_keeps_the_visit(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("Fine, but do not call me again"))
    assert kinds(call) == ["DO_NOT_CALL"]
    assert call["call_status"] == "completed"
    assert desk.visit("SHR-1001").status is VisitStatus.CONFIRMED


def test_opted_out_customers_are_not_promoted(desk: Desk) -> None:
    first = desk.session.scalars(
        select(WaitingListEntry).where(WaitingListEntry.priority == Priority.HIGH)
    ).one()
    call_records.add_do_not_call(desk.session, first.customer, "test")
    desk.session.commit()
    desk.call("SHR-1003", key("2"))
    promoted = desk.session.scalars(
        select(WaitingListEntry).where(WaitingListEntry.status == WaitingStatus.SCHEDULED)
    ).one()
    assert promoted.customer.full_name == "Aditya Rao"


@pytest.mark.parametrize("ending", [HANG_UP, says("I am busy, I can't talk")])
def test_ending_early_keeps_a_confirmation(desk: Desk, ending: Json) -> None:
    call = desk.call("SHR-1001", key("1"), ending)
    assert kinds(call) == ["CONFIRM_VISIT"]
    assert "Not given: problem and landmark" in call["decisions"][0]["reason"]


def test_hanging_up_during_a_reschedule_goes_to_a_person(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("3"), HANG_UP)
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.booked_slot("SHR-1001") is not None


# --- Persistence and errors ---


def test_paused_call_survives_a_restart(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"))
    close_workflow()  # Drops the graph and its connections, as stopping the server does
    call = desk.respond(call, says("Not cooling, near the bus stop")).json()
    assert kinds(call) == ["CONFIRM_VISIT"]


def test_everything_is_saved(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("Not cooling, near the bus stop"))
    query = {"call_session_id": call["call_id"]}
    transcript = desk.mongo["call_transcripts"].find_one(query)
    assert transcript is not None
    assert transcript["status"] == "completed"
    assert len(transcript["turns"]) == len(call["conversation_history"])
    extraction = desk.mongo["extracted_customer_details"].find_one(query)
    assert extraction is not None
    assert extraction["method"] == "fallback_no_model"
    assert set(extraction["extracted"]) >= {
        "appliance_type",
        "problem_description",
        "address_landmark",
        "preferred_time_slot",
        "urgency_level",
        "language",
        "confidence",
        "missing_fields",
        "requires_human",
    }
    agents = desk.mongo["agent_decision_logs"].distinct("agent", query)
    assert agents == ["calling", "decision", "detail"]

    run = desk.client.get(f"/api/v1/agents/runs/{call['call_id']}").json()
    steps = [step["step"] for step in run["steps"]]
    assert steps == [
        "check_registry",
        "play_menu",
        "wait_for_key",
        "read_key",
        "ask_details",
        "wait_for_reply",
        "read_details",
        "decide",
        "change_schedule",
        "record_decision",
        "finish_call",
    ]
    assert run["paused_at"] is None


def test_repeated_logging_does_not_repeat_the_booking(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MongoDB fails right after a customer was promoted. Continuing must not promote another."""
    real, calls = call_records.log_decision, []

    def fail_on_promotion(*args: Any, **values: Any) -> None:
        calls.append(values["decision"])
        if values["decision"] == "ASSIGN_WAITLIST_CUSTOMER":
            raise OperationalError("log", {}, Exception("connection lost"))
        real(*args, **values)

    call = desk.call("SHR-1001")
    with monkeypatch.context() as patch:
        patch.setattr(call_records, "log_decision", fail_on_promotion)
        assert desk.respond(call, key("2")).status_code == 503
    assert calls.count("ASSIGN_WAITLIST_CUSTOMER") == 3  # The step was retried
    call = desk.respond(call, key("2")).json()
    assert kinds(call) == ["CANCEL_VISIT", "ASSIGN_WAITLIST_CUSTOMER"]
    scheduled = select(func.count()).where(WaitingListEntry.status == WaitingStatus.SCHEDULED)
    assert desk.session.scalar(scheduled) == 1


def test_requests_that_do_not_fit_the_call(desk: Desk) -> None:
    call = desk.call("SHR-1001")
    visit_id = str(desk.visit("SHR-1001").id)
    again = desk.client.post("/api/v1/calls/simulate", json={"visit_id": visit_id})
    assert (again.status_code, again.json()["error"]["code"]) == (409, "invalid_state")
    for bad in (key("12"), key(""), says("  "), {"type": "shout"}, says("x" * 1001)):
        assert desk.respond(call, bad).status_code == 422
    desk.respond(call, key("1"))
    assert desk.respond(call, key("1")).status_code == 409
    desk.respond(call, says("Not cooling, near the bus stop"))
    assert desk.respond(call, says("hello")).status_code == 409
    unknown = {"call_id": str(uuid.uuid4())}
    assert desk.respond(unknown, key("1")).status_code == 404


def test_two_visits_never_share_a_technician_after_many_calls(desk: Desk) -> None:
    for number in range(1, 11):
        reply = says("Not working, near City Mall, 4 to 6 pm")
        desk.call(f"SHR-{1000 + number}", key("3"), reply, says("2 to 4 pm"))
    booked = TechnicianSchedule.status == AllocationStatus.BOOKED
    pairs = desk.session.execute(
        select(TechnicianSchedule.technician_id, TechnicianSchedule.starts_at).where(booked)
    ).all()
    assert len(pairs) == len(set(pairs))


# --- Other endpoints ---


def test_process_changes_nothing(desk: Desk) -> None:
    body = {
        "visit_id": str(desk.visit("SHR-1002").id),
        "customer_choice": "reschedule",
        "message": "Noisy machine, near City Mall, 4 to 6 pm",
    }
    result = desk.client.post("/api/v1/agents/process", json=body).json()
    assert result["decision"] == "RESCHEDULE_VISIT"
    assert result["method"] == "fallback_no_model"
    assert result["extracted_details"]["missing_fields"] == []
    assert desk.visit("SHR-1002").starts_at.hour == 9
    assert desk.mongo["agent_decision_logs"].count_documents({}) == 0


def test_status_and_lists(desk: Desk) -> None:
    desk.call("SHR-1001", key("2"))
    status = desk.client.get("/api/v1/agents/status").json()
    assert status["mode"] == "deterministic_fallback"
    assert [agent["name"] for agent in status["agents"]] == ["calling", "detail", "decision"]
    assert status["calls_by_status"] == {"completed": 1}

    decisions = desk.client.get("/api/v1/agents/decisions").json()
    assert all(item["reason"] and item["method"] for item in decisions)
    assert {item["customer_name"] for item in decisions} == {"Ananya Deshpande", "Vikram Chavan"}
    assert desk.client.get("/api/v1/conversations").json()[0]["visit_reference"] == "SHR-1001"

    visits = desk.client.get("/api/v1/visits").json()
    assert len(visits) == 11  # Ten, and the promoted customer
    assert "cancelled" in {visit["status"] for visit in visits}


# --- With a language model ---


class FakeModel(BaseChatModel):
    """Stands in for a provider. Each answer is returned, or raised if it is an error."""

    answers: list[Any]
    prompts: list[Any]

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, *args: Any, **kwargs: Any) -> Any:
        raise NotImplementedError

    def with_structured_output(self, schema: Any, **_: Any) -> Any:
        def answer(messages: Any) -> Any:
            self.prompts.append(messages)
            value = self.answers.pop(0)
            if isinstance(value, Exception):
                raise value
            return value

        return RunnableLambda(answer)


@pytest.fixture
def use_model(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    def install(*answers: Any) -> FakeModel:
        model = FakeModel(answers=list(answers), prompts=[])
        monkeypatch.setattr("app.agents.reader.get_chat_model", lambda: model)
        return model

    yield install


def test_model_result_is_used_and_labelled(desk: Desk, use_model: Any) -> None:
    use_model(
        ReplyReading(
            problem_description="Thanda nahi karta", address_landmark="[PLACE_1]", confidence=0.95
        )
    )
    call = desk.call("SHR-1001", key("1"), says("Thanda nahi karta, City Mall wali gali"))
    assert kinds(call) == ["CONFIRM_VISIT"]
    assert call["extracted_details"]["problem_description"] == "Thanda nahi karta"
    assert call["extracted_details"]["address_landmark"] == "City Mall"
    saved = desk.mongo["extracted_customer_details"].find_one()
    assert saved is not None
    assert saved["method"] == "language_model"


def test_model_is_asked_again_after_an_invalid_answer(desk: Desk, use_model: Any) -> None:
    good = ReplyReading(problem_description="a", address_landmark="b", confidence=0.9)
    invalid = {"raw": None, "parsed": None, "parsing_error": ValueError("not a number")}
    model = use_model(invalid, good)
    call = desk.call("SHR-1001", key("1"), says("Not cooling, near City Mall"))
    assert call["errors"] == []
    assert "the answer did not fit the form" in str(model.prompts[1])


def test_model_failure_goes_to_a_person(desk: Desk, use_model: Any) -> None:
    use_model(TimeoutError("no response"), TimeoutError("no response"))
    before = desk.booked_slot("SHR-1001")
    call = desk.call("SHR-1001", key("1"), says("Not cooling, near City Mall"))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.LOW_CONFIDENCE
    assert desk.booked_slot("SHR-1001") == before
    assert "TimeoutError" in call["errors"][0]["message"]
    saved = desk.mongo["extracted_customer_details"].find_one()
    assert saved is not None
    assert saved["method"] == "fallback_model_error"
    assert saved["extracted"]["problem_description"] is None


def test_model_cannot_hide_a_danger(desk: Desk, use_model: Any) -> None:
    use_model(ReplyReading(problem_description="Smell", confidence=0.99))
    call = desk.call("SHR-1001", key("1"), says("There is a burning smell"))
    assert kinds(call) == ["HUMAN_HANDOFF"]


def test_low_model_confidence_goes_to_a_person(desk: Desk, use_model: Any) -> None:
    use_model(*[ReplyReading(problem_description="Guess", confidence=0.2)] * 8)
    call = desk.call("SHR-1001", key("1"), *[says("bzzt crackle")] * 8)
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.LOW_CONFIDENCE
    assert desk.visit("SHR-1001").issue_description != "Guess"


def test_the_waiting_list_follows_fixed_rules(desk: Desk, use_model: Any) -> None:
    model = use_model()  # It would fail if it were asked
    call = desk.call("SHR-1003", key("2"))
    assert kinds(call) == ["CANCEL_VISIT", "ASSIGN_WAITLIST_CUSTOMER"]
    assert call["decisions"][1]["method"] == "rules"
    assert call["errors"] == []
    assert model.prompts == []


def test_the_most_urgent_suitable_customer_gets_the_slot(desk: Desk) -> None:
    first = eligible_entries(desk.session, desk.visit("SHR-1003").starts_at)[0].customer_id
    call = desk.call("SHR-1003", key("2"))
    assert call["decisions"][1]["customer_id"] == str(first)


def test_empty_waiting_list_leaves_the_slot_open(desk: Desk) -> None:
    desk.session.execute(delete(WaitingListEntry))
    desk.session.commit()
    assert kinds(desk.call("SHR-1001", key("2"))) == ["CANCEL_VISIT"]
