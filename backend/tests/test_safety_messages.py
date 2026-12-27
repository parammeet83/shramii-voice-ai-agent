"""What a customer hears about a danger. Wrong advice here could hurt someone."""

import re

import pytest

from app.agents import messages, policy
from app.agents.fallback import has_safety_risk, mentions_gas
from app.core.enums import EscalationReason, Priority
from tests.helpers import Desk, Json, key, says

ELECTRICAL = [
    ("There is a burning smell", "en"),
    ("I felt current when I touched it", "en"),
    ("फ्रिज से जलने की बदबू आ रही है", "hi"),
    ("मशीन से धुआं निकल रहा है अभी", "hi"),
]
GAS = [
    ("I smell gas near the fridge", "en"),
    ("The gas is leaking from it", "en"),
    ("फ्रिज से गैस की बदबू आ रही है", "hi"),
    ("मेरे घर में गैस लीक हो रही है", "hi"),
]
TOUCHES_THE_PLUG = re.compile(r"unplug|pull (out )?the plug|प्लग\s+(निकाल|हटा|खींच)", re.I)


def last_words(call: Json) -> str:
    return str(call["conversation_history"][-1]["text"])


@pytest.mark.parametrize(("said", "language"), ELECTRICAL)
def test_electrical_danger(desk: Desk, said: str, language: str) -> None:
    call = desk.call("SHR-1001", key("1"), says(said))
    assert last_words(call) == messages.say(language, "safety")
    assert desk.case(call).reason is EscalationReason.SAFETY_RISK
    assert desk.visit("SHR-1001").priority is Priority.URGENT


@pytest.mark.parametrize(("said", "language"), GAS)
def test_gas(desk: Desk, said: str, language: str) -> None:
    call = desk.call("SHR-1001", key("1"), says(said))
    assert last_words(call) == messages.say(language, "safety_gas")
    assert desk.case(call).reason is EscalationReason.SAFETY_RISK


@pytest.mark.parametrize(
    ("said", "message"), [(ELECTRICAL[0][0], "safety"), (GAS[0][0], "safety_gas")]
)
def test_danger_reported_in_a_call_back(desk: Desk, said: str, message: str) -> None:
    call = desk.call("SHR-1001", key("1"), says("Not cooling, near the mall, come at 2 pm"))
    assert desk.executive(call, action="accept").status_code == 200
    answered = desk.respond(call, says(said)).json()
    assert last_words(answered) == messages.say("en", message)
    assert desk.case(call).priority is Priority.URGENT


def test_the_words_themselves() -> None:
    assert "keep away" in messages.say("en", "safety")
    assert "main breaker only if you can do that safely" in messages.say("en", "safety")
    assert "दूर रहें" in messages.say("hi", "safety")
    assert "न छुएँ" in messages.say("hi", "safety")
    assert "तभी बंद करें जब ऐसा करना सुरक्षित हो" in messages.say("hi", "safety")
    assert "Do not touch any switch, plug or breaker" in messages.say("en", "safety_gas")
    assert "किसी स्विच, प्लग या ब्रेकर को न छुएँ" in messages.say("hi", "safety_gas")


def test_no_message_tells_a_customer_to_touch_the_plug() -> None:
    for texts in messages._TEXT.values():
        for text in texts.values():
            assert not TOUCHES_THE_PLUG.search(text)
    assert "Do not ask them to touch or unplug" in policy._RECOMMENDED[EscalationReason.SAFETY_RISK]


@pytest.mark.parametrize("said", ["the gas needs a refill", "गैस भरवानी है", "AC gas refill price"])
def test_a_gas_refill_is_not_a_danger(said: str) -> None:
    assert not mentions_gas(said)
    assert not has_safety_risk(said)
