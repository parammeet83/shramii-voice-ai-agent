"""A customer reports a danger and also asks not to be called again. Both must be respected."""

from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.agents import messages
from app.core.enums import EscalationReason, EscalationStatus, Priority, VisitStatus
from app.models import DoNotCallEntry
from app.services import call_records
from tests.helpers import NO_ANSWER, Desk, Json, key, kinds, says

# What is said, the language of the answer, and the message
SAID = [
    ("There is a burning smell. Do not call me again", "en", "safety_no_call"),
    ("Stop calling me, the plug is sparking", "en", "safety_no_call"),
    ("I smell gas here and please never phone me again", "en", "safety_gas_no_call"),
    ("फ्रिज से जलने की बदबू आ रही है और मुझे दोबारा कॉल मत करना", "hi", "safety_no_call"),
    ("मशीन से धुआं निकल रहा है, मुझे फोन मत कीजिए", "hi", "safety_no_call"),
    ("घर में गैस लीक हो रही है, मुझे कॉल मत करना", "hi", "safety_gas_no_call"),
    ("Machine se jalne ki smell aa rahi hai, mujhe dobara phone mat karna", "hi", "safety_no_call"),
    ("Plug se chingari nikli, ab mujhe call mat karo", "hi", "safety_no_call"),
    ("Gas ki badbu aa rahi hai, mujhe phone mat karna", "hi", "safety_gas_no_call"),
]
OTHER_TIME = [key("1"), says("Not cooling, near the mall, come at 2 pm")]


def last_words(call: Json) -> str:
    return str(call["conversation_history"][-1]["text"])


def registered(desk: Desk) -> int:
    desk.session.expire_all()
    return desk.session.scalar(select(func.count()).select_from(DoNotCallEntry)) or 0


def assert_do_not_phone(desk: Desk, call: Json) -> None:
    case = desk.case(call)
    assert registered(desk) == 1
    assert (case.reason, case.priority) == (EscalationReason.SAFETY_RISK, Priority.URGENT)
    assert case.status is EscalationStatus.OPEN
    assert case.summary.startswith("DO NOT PHONE")
    assert (case.recommended_action or "").startswith("DO NOT PHONE")
    shown = desk.client.get("/api/v1/escalations").json()
    assert [(item["id"], item["do_not_phone"]) for item in shown] == [(str(case.id), True)]


@pytest.mark.parametrize(
    "first", [[key("1")], [key("3")], []], ids=["pressed 1", "pressed 3", "menu"]
)
@pytest.mark.parametrize(("said", "language", "message"), SAID)
def test_both_are_respected(
    desk: Desk, first: list[Json], said: str, language: str, message: str
) -> None:
    before = desk.booked_slot("SHR-1001")
    call = desk.call("SHR-1001", *first, says(said))
    assert last_words(call) == messages.say(language, message)
    assert kinds(call) == ["DO_NOT_CALL"]
    assert call["expects"] is None
    assert_do_not_phone(desk, call)
    assert desk.visit("SHR-1001").status is VisitStatus.NEEDS_HUMAN
    assert desk.booked_slot("SHR-1001") == before


def test_the_advice_promises_no_call() -> None:
    for name in ("safety", "safety_gas"):
        for language, promise, no_call in (
            ("en", "will phone you", "we will not call you again"),
            ("hi", "फ़ोन करेंगे", "दोबारा कॉल नहीं करेंगे"),
        ):
            assert promise in messages.say(language, name)
            assert promise not in messages.say(language, f"{name}_no_call")
            assert no_call in messages.say(language, f"{name}_no_call")


def test_the_opt_out_is_saved_before_anything_else(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = call_records.log_decision

    def fails(*args: Any, **values: Any) -> None:
        if values["agent"] == "decision":
            raise OperationalError("stopped", None, Exception())
        real(*args, **values)

    call = desk.call("SHR-1001", key("1"))
    with monkeypatch.context() as patch:
        patch.setattr(call_records, "log_decision", fails)
        assert desk.respond(call, says(SAID[0][0])).status_code == 503
    assert registered(desk) == 1
    assert desk.client.post(f"/api/v1/calls/{call['call_id']}/continue").status_code == 200
    call = desk.client.get(f"/api/v1/agents/runs/{call['call_id']}").json()
    assert_do_not_phone(desk, call)


@pytest.mark.parametrize(
    "answer",
    [
        {"action": "keep"},
        {"action": "cancel"},
        {"action": "reject"},
        {"action": "move", "slot": "evening"},
        {"action": "clarify", "message": "Is it still smoking?"},
        {"action": "human_call", "call_at": "2099-01-01T10:00"},
    ],
    ids=lambda answer: answer["action"],
)
def test_the_executive_cannot_have_the_customer_called(desk: Desk, answer: Json) -> None:
    call = desk.call("SHR-1001", key("1"), says(SAID[0][0]))
    turns = len(call["conversation_history"])
    response = desk.executive(call, **answer)
    assert response.status_code == 409
    assert "asked not to be called" in response.json()["error"]["message"]
    run = desk.client.get(f"/api/v1/agents/runs/{call['call_id']}").json()
    assert len(run["conversation_history"]) == turns
    assert_do_not_phone(desk, call)


def test_the_executive_settles_it_without_a_call(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says(SAID[0][0]))
    response = desk.resolve(call, action="cancel", notes="Visited the customer")
    assert response.status_code == 200, response.text
    assert response.json()["decisions"][1]["reason"].endswith("without phoning the customer")
    assert desk.case(call).status is EscalationStatus.RESOLVED
    assert registered(desk) == 1


@pytest.mark.parametrize("status", [VisitStatus.NEEDS_HUMAN, VisitStatus.SCHEDULED])
def test_calling_again_is_refused(desk: Desk, status: VisitStatus) -> None:
    desk.call("SHR-1001", key("1"), says(SAID[0][0]))
    visit = desk.visit("SHR-1001")
    visit.status = status  # Even if someone puts the visit back
    desk.session.commit()
    body = {"visit_id": str(visit.id), "responses": [key("1")]}
    response = desk.client.post("/api/v1/calls/simulate", json=body)
    if status is VisitStatus.NEEDS_HUMAN:
        assert response.status_code == 409
    else:
        assert response.json()["call_status"] == "not_called"
        assert response.json()["conversation_history"] == []


@pytest.mark.parametrize(("said", "language", "message"), SAID)
def test_during_a_call_back(desk: Desk, said: str, language: str, message: str) -> None:
    call = desk.call("SHR-1001", *OTHER_TIME)
    before = desk.booked_slot("SHR-1001")
    assert desk.executive(call, action="accept").status_code == 200
    answered = desk.respond(call, says(said)).json()
    assert last_words(answered) == messages.say("en", message)
    assert answered["expects"] is None
    assert_do_not_phone(desk, call)
    assert desk.booked_slot("SHR-1001") == before
    assert desk.executive(call, action="keep").status_code == 409


def test_opting_out_later_marks_an_open_safety_case(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("I smell gas"))
    assert desk.case(call).summary.startswith("Possible danger")
    assert desk.executive(call, action="keep").status_code == 200
    answered = desk.respond(call, says("Do not call me again")).json()
    assert last_words(answered) == messages.say("en", "safety_gas_no_call")
    assert_do_not_phone(desk, call)


def test_a_retry_stops_when_the_customer_has_opted_out(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("There is a burning smell"))
    desk.executive(call, action="keep")
    assert desk.respond(call, NO_ANSWER).json()["expects"] == "callback"
    # The opt-out arrives between two attempts, such as in a call about another visit.
    call_records.add_do_not_call(desk.session, desk.visit("SHR-1001").customer, "test")
    desk.session.commit()
    outcomes = desk.outcomes(call)
    stopped = desk.respond(call, key("1")).json()
    assert stopped["expects"] is None
    assert [turn["speaker"] for turn in stopped["conversation_history"][-1:]] == ["system"]
    assert desk.outcomes(call) == outcomes
    assert_do_not_phone(desk, call)


def test_danger_alone_still_gets_a_call(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("There is a burning smell"))
    assert last_words(call) == messages.say("en", "safety")
    assert registered(desk) == 0
    assert desk.client.get("/api/v1/escalations").json()[0]["do_not_phone"] is False
    assert desk.executive(call, action="keep").status_code == 200
