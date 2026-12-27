"""The eight cases of the assignment, as listed in data/evaluation/assignment_cases.json.

The nine benchmark cases are a separate set, below. Their exact words also run through the
application here, with the keyword reader. scripts/check_model.py runs them on the real model.
"""

import json
from typing import Any

import pytest

from app.core.config import REPO_ROOT
from app.core.enums import CallOutcome, EscalationReason, Priority, VisitStatus
from scripts.check_model import CHECKS, DECISIONS
from tests.helpers import NO_ANSWER, Desk, key, kinds, says


def load(name: str) -> Any:
    path = REPO_ROOT / "data" / "evaluation" / name
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


CASES = {case["number"]: case["exact_words"] for case in load("assignment_cases.json")}
BENCHMARK = {case["number"]: case for case in load("benchmark_cases.json")}


def last_words(call: Any) -> str:
    return str(call["conversation_history"][-1]["text"])


def test_both_sets_are_complete_and_separate() -> None:
    assert list(CASES) == list(range(1, 9))
    assert list(BENCHMARK) == list(CHECKS) == list(DECISIONS) == list(range(1, 10))


def test_1_presses_7(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("7"))
    assert kinds(call) == ["INVALID_INPUT_RETRY"]
    assert desk.outcomes(call) == [(CallOutcome.INVALID_KEY, "7")]
    assert call["expects"] == "key"
    assert "Press 1 to confirm" in last_words(call)


def test_2_does_not_answer(desk: Desk) -> None:
    before = desk.booked_slot("SHR-1001")
    call = desk.call("SHR-1001", NO_ANSWER)
    assert kinds(call) == ["NO_ANSWER_RETRY"]
    assert desk.outcomes(call) == [(CallOutcome.NO_ANSWER, None)]
    assert desk.booked_slot("SHR-1001") == before


def test_3_confirms_then_will_not_be_home(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says(CASES[3]))
    assert kinds(call) == []  # Not confirmed. The agent asks for another time.
    assert call["customer_choice"] == "reschedule"
    assert "Which time suits you?" in last_words(call)


def test_4_sometime_after_lunch(desk: Desk) -> None:
    replies = [says(CASES[4]), says("Not cooling"), says("near the bus stop")]
    call = desk.call("SHR-1001", key("1"), *replies)
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.case(call).reason is EscalationReason.UNCLEAR_RESPONSE


def test_5_asks_for_a_full_slot(desk: Desk) -> None:
    before = desk.booked_slot("SHR-1009")
    call = desk.call("SHR-1009", key("3"), says("Not heating, near the depot, 11 am to 1 pm"))
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert desk.booked_slot("SHR-1009") == before
    case = desk.case(call)
    assert case.reason is EscalationReason.DIFFERENT_TIME
    assert (case.recommended_action or "").startswith("Free on")


def test_6_burning_smell(desk: Desk) -> None:
    call = desk.call("SHR-1001", key("1"), says("There is a burning smell from the appliance"))
    words = last_words(call)
    assert "keep away" in words and "Do not touch the appliance, its plug or the socket" in words
    assert "unplug" not in words
    case = desk.case(call)
    assert (case.reason, case.priority) == (EscalationReason.SAFETY_RISK, Priority.URGENT)


def test_7_unknown_repair_cost(desk: Desk) -> None:
    said = f"Not cooling, near the bus stop. {CASES[7]}"
    call = desk.call("SHR-1001", key("1"), says(said))
    words = " ".join(turn["text"] for turn in call["conversation_history"])
    assert "I do not have the answer to that" in words
    assert "₹" not in words
    assert desk.case(call).reason is EscalationReason.UNANSWERED_QUESTION
    assert desk.visit("SHR-1001").status is VisitStatus.CONFIRMED


def test_8_do_not_call_again(desk: Desk) -> None:
    call = desk.call("SHR-1001", says(CASES[8]))
    assert kinds(call) == ["DO_NOT_CALL"]
    visit = desk.visit("SHR-1001")
    visit.status = VisitStatus.SCHEDULED
    desk.session.commit()
    assert desk.call("SHR-1001")["call_status"] == "not_called"


@pytest.mark.parametrize("number", BENCHMARK)
def test_the_exact_benchmark_words_in_the_application(desk: Desk, number: int) -> None:
    said = BENCHMARK[number]["customer_input"]
    said = said.split('"')[1] if number == 3 else said
    reference = "SHR-1010" if number in (2, 3, 4, 5, 6, 7) else None
    visits = desk.client.get("/api/v1/visits").json()
    appliance = {1: "washing_machine", 8: "washing_machine", 9: "air_conditioner"}.get(number)
    visit = next(
        v
        for v in reversed(visits)
        if v["reference"] == reference or v["appliance_type"] == appliance
    )
    body = {"visit_id": visit["id"], "message": said}
    result = desk.client.post("/api/v1/agents/process", json=body).json()
    decision, category = DECISIONS[number]
    assert result["decision"] == decision, result
    if category:
        assert result["handoff"]["category"] == category
