"""Calls survive failures, midnight and hostile input. No customer is ever locked out of calls."""

import uuid
from datetime import timedelta
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError
from sqlalchemy import select

from app.agents import decision, handoff
from app.core.config import get_settings
from app.core.enums import WaitingStatus
from app.core.slots import tomorrow
from app.graph import workflow
from app.main import create_app
from app.models import WaitingListEntry
from app.services import call_records, calls
from app.services.seeding import clear_demo_activity, seed
from tests.helpers import NO_ANSWER, Desk, Json, key, kinds, says

OTHER_TIME = [key("1"), says("noisy, near mall, change it to 4 pm")]


class Crash(BaseException):
    """The process stops. Not an Exception, so nothing can catch and handle it."""


def crash_once_after(monkeypatch: pytest.MonkeyPatch, module: ModuleType, step: str) -> None:
    """Stop after the step's work is saved, but before LangGraph has saved that it ran."""
    real, crashed = getattr(module, step), []

    def stop(state: Any) -> Any:
        result = real(state)
        if not crashed:
            crashed.append(True)
            raise Crash
        return result

    monkeypatch.setattr(module, step, stop)
    workflow.get_workflow.cache_clear()


@pytest.fixture(autouse=True)
def fresh_workflow() -> Any:
    yield
    workflow.get_workflow.cache_clear()


def run_of(desk: Desk, call_id: str) -> Json:
    result: Json = desk.client.get(f"/api/v1/agents/runs/{call_id}").json()
    return result


def promoted(desk: Desk) -> int:
    query = select(WaitingListEntry).where(WaitingListEntry.status == WaitingStatus.SCHEDULED)
    return len(desk.session.scalars(query).all())


def transcript(desk: Desk, call: Json) -> Json:
    found = desk.mongo.call_transcripts.find_one({"call_session_id": call["call_id"]})
    assert found
    return dict(found)


@pytest.mark.parametrize("step", ["change_schedule", "record_decision", "fill_freed_slot"])
def test_a_cancelled_slot_is_offered_once_after_a_crash(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    call = desk.call("SHR-1003")
    crash_once_after(monkeypatch, decision, step)
    with pytest.raises(Crash):
        desk.respond(call, key("2"))
    assert calls.recover_calls() == 1

    run = run_of(desk, call["call_id"])
    assert kinds(run) == ["CANCEL_VISIT", "ASSIGN_WAITLIST_CUSTOMER"]
    assert run["call_status"] == "completed"
    assert promoted(desk) == 1
    assert desk.booked_slot("SHR-1003") is None
    assert calls.recover_calls() == 0


def test_a_moved_visit_frees_its_old_slot_after_a_crash(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = [key("3"), says("noisy, near mall, 4 to 6 pm")]
    expected = desk.call("SHR-1002", *replies)
    desk.session.rollback()
    booked = desk.booked_slot("SHR-1002")

    # The same call again on fresh data, now with a crash
    clear_demo_activity(desk.session)
    seed(desk.session, tomorrow(get_settings().tz), get_settings().tz)
    desk.session.commit()
    call = desk.call("SHR-1002", replies[0])
    crash_once_after(monkeypatch, decision, "change_schedule")
    with pytest.raises(Crash):
        desk.respond(call, replies[1])
    calls.recover_calls()
    assert kinds(run_of(desk, call["call_id"])) == kinds(expected)
    assert desk.booked_slot("SHR-1002") == booked


def test_an_agreed_decision_can_be_sent_again_after_a_crash(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = desk.call("SHR-1002", *OTHER_TIME)
    crash_once_after(monkeypatch, handoff, "apply_final_decision")
    with pytest.raises(Crash):
        desk.resolve(call, action="move", slot="evening")
    response = desk.resolve(call, action="move", slot="evening")
    assert response.status_code == 200, response.text
    assert response.json()["call_status"] == "completed"
    assert "RESCHEDULE_VISIT" in kinds(response.json())
    again = desk.resolve(call, action="cancel")
    assert again.status_code == 409
    assert "already resolved" in again.json()["error"]["message"]


def test_an_unsaved_ending_does_not_block_the_next_call(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(state: Any) -> None:
        raise ServerSelectionTimeoutError("MongoDB is down")

    call = desk.call("SHR-1001")
    with monkeypatch.context() as patch:
        patch.setattr(call_records, "save_transcript", fails)
        assert desk.respond(call, NO_ANSWER).status_code == 503
    assert transcript(desk, call)["status"] == "in_progress"

    assert desk.call("SHR-1001")["expects"] == "key"
    assert transcript(desk, call)["status"] == "no_answer"


def test_a_call_that_never_began_does_not_block_the_next_call(desk: Desk) -> None:
    visit = desk.visit("SHR-1003")
    call_records.open_transcript(
        {
            "call_session_id": str(uuid.uuid4()),
            "visit_id": str(visit.id),
            "customer_id": str(visit.customer_id),
        }
    )
    assert desk.call("SHR-1003")["expects"] == "key"


def test_a_real_open_call_still_blocks_a_second_one(desk: Desk) -> None:
    desk.call("SHR-1003")
    body = {"visit_id": str(desk.visit("SHR-1003").id)}
    response = desk.client.post("/api/v1/calls/simulate", json=body)
    assert response.status_code == 409
    assert "already on a call" in response.json()["error"]["message"]


def test_continue_returns_to_an_open_call(desk: Desk) -> None:
    call = desk.call("SHR-1003", key("1"))
    response = desk.client.post(f"/api/v1/calls/{call['call_id']}/continue")
    assert response.status_code == 200
    assert response.json() == call
    unknown = desk.client.post(f"/api/v1/calls/{uuid.uuid4()}/continue")
    assert unknown.status_code == 404


def test_active_calls_include_a_call_back_with_an_old_transcript(desk: Desk) -> None:
    call = desk.call("SHR-1002", *OTHER_TIME)
    desk.call("SHR-1003", NO_ANSWER)
    active = "/api/v1/conversations?active=true"
    assert desk.client.get(active).json() == []
    assert desk.executive(call, action="accept").status_code == 200
    mongo = desk.mongo.call_transcripts
    mongo.update_one(
        {"call_session_id": call["call_id"]}, {"$set": {"status": "waiting_for_human"}}
    )
    assert [item["call_id"] for item in desk.client.get(active).json()] == [call["call_id"]]


def test_a_call_open_at_midnight_keeps_its_day(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    day = tomorrow(get_settings().tz)
    call = desk.call("SHR-1002", key("3"))
    for module in ("app.graph.state", "app.services.calls", "app.services.reviews"):
        monkeypatch.setattr(f"{module}.tomorrow", lambda tz: day + timedelta(days=1))
    result = desk.respond(call, says("noisy, near mall, 4 to 6 pm")).json()
    assert kinds(result)[0] == "RESCHEDULE_VISIT"
    assert result["scheduled_slot"] == {"day": day.isoformat(), "slot": "evening"}


@pytest.mark.parametrize("word", ["noisy", "near", "how much", "come to my office", "tv", "९"])
def test_a_very_long_reply(desk: Desk, word: str) -> None:
    text = (f"{word} " * 1000)[:1000].strip()
    call = desk.call("SHR-1002", key("1"), says(text))
    assert run_of(desk, call["call_id"])["call_id"] == call["call_id"]


def test_text_that_cannot_be_stored_is_refused(desk: Desk) -> None:
    call = desk.call("SHR-1002", key("1"))
    assert desk.respond(call, says("near \x00 mall")).status_code == 422
    waiting = desk.respond(call, says("noisy, near mall, change it to 4 pm")).json()
    assert desk.resolve(waiting, action="keep", notes="a\x00b").status_code == 422


def test_other_host_names_are_refused() -> None:
    client = TestClient(create_app(), base_url="http://attacker.example")
    assert client.get("/health").status_code == 400


def test_a_time_said_instead_of_a_key_is_not_lost(desk: Desk) -> None:
    call = desk.call("SHR-1002", says("yes, but at 4 pm"), says("noisy, near mall"))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).requested_slots == ["evening"]


def test_yes_to_a_call_back_with_another_day_is_not_acceptance(desk: Desk) -> None:
    call = desk.call("SHR-1002", *OTHER_TIME)
    desk.executive(call, action="accept")
    other = tomorrow(get_settings().tz) + timedelta(days=2)
    result = desk.respond(call, says(f"yes, but on {other:%A}")).json()
    assert result["call_status"] == "waiting_for_human"
