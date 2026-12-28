"""LangSmith must never receive a name, a phone number, an address or the conversation."""

import json
from collections.abc import Iterator
from typing import Any

import langsmith
import pytest
from langsmith.run_trees import get_cached_client
from langsmith.utils import tracing_is_enabled
from pydantic import SecretStr, ValidationError

from app.agents.tracing import HIDDEN, configure_tracing, mask
from app.core.config import Settings, get_settings
from app.graph.workflow import get_workflow
from tests.helpers import Desk, key, says


@pytest.fixture(autouse=True)
def tracing_off_afterwards() -> Iterator[None]:
    yield
    langsmith.configure(client=None, enabled=False, project_name=None)


def test_the_state_of_a_real_call_is_masked(desk: Desk) -> None:
    said = "Not cooling, near City Mall, ask for Ramesh. The booked time is fine."
    call = desk.call("SHR-1001", key("1"), says(said))
    assert call["extracted_details"]["address_landmark"]
    config: Any = {"configurable": {"thread_id": call["call_id"]}}
    state = json.loads(json.dumps(get_workflow().get_state(config).values, default=str))
    assert state["customer_name"] == "Ananya Deshpande"

    sent = mask(state)
    text = json.dumps(sent)
    customer = desk.visit("SHR-1001").customer
    for private in (
        *("Ananya", "Deshpande", "Ramesh", "City Mall", "cooling", "Press 1"),
        *(customer.phone_number, customer.address_line, customer.landmark, str(customer.id)),
    ):
        assert private not in text
    assert sent["customer_choice"] == "confirm"
    assert sent["extracted_details"]["problem_description"] == HIDDEN
    assert {turn["text"] for turn in sent["conversation_history"]} == {HIDDEN}


@pytest.mark.parametrize(
    ("data", "sent"),
    [
        ({"type": "text", "value": "1"}, {"type": "text", "value": HIDDEN}),
        ({"type": "key", "value": "1"}, {"type": "key", "value": "1"}),
        ({"type": "key", "value": "Ravi"}, {"type": "key", "value": HIDDEN}),
        ({"error": "ValueError('Ravi, 98765')"}, {"error": "ValueError"}),
        ({"missing_fields": ["question", "Ravi"]}, {"missing_fields": ["question", HIDDEN]}),
        ({"intent": "call Ravi on 98765"}, {"intent": HIDDEN}),
        ({"anything_new": "Ravi"}, {"anything_new": HIDDEN}),
        ({"anything_new": {"intent": "confirm"}}, {"anything_new": HIDDEN}),
        ({"decisions": ["Ravi", {"reason": "Ravi"}]}, {"decisions": [HIDDEN, {"reason": HIDDEN}]}),
        ({"times_asked": {"Ravi": "x"}}, {"times_asked": {"Ravi": HIDDEN}}),
    ],
)
def test_only_known_values_are_sent(data: dict[str, Any], sent: dict[str, Any]) -> None:
    assert mask(data) == sent


def test_tracing_always_uses_the_masked_client() -> None:
    settings = get_settings().model_copy(
        update={"langsmith_tracing": True, "langsmith_api_key": SecretStr("not-a-real-key")}
    )
    configure_tracing(settings)
    assert tracing_is_enabled()
    client = get_cached_client()
    run = client._run_transform({"id": None, "inputs": {"customer_name": "Ravi"}, "error": "Ravi"})
    assert run["inputs"] == {"customer_name": HIDDEN}


def test_off_means_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    configure_tracing(get_settings())
    assert not tracing_is_enabled()


def test_the_endpoint_comes_from_the_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "https://eu.api.smith.langchain.com/")
    settings = Settings().model_copy(
        update={"langsmith_tracing": True, "langsmith_api_key": SecretStr("not-a-real-key")}
    )
    monkeypatch.delenv("LANGSMITH_ENDPOINT")
    configure_tracing(settings)
    assert get_cached_client().api_url == "https://eu.api.smith.langchain.com"


def test_an_empty_endpoint_means_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "")
    assert Settings().langsmith_endpoint == "https://api.smith.langchain.com"


def test_the_key_is_never_sent_without_encryption(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "http://api.smith.langchain.com")
    with pytest.raises(ValidationError, match="must start with https"):
        Settings()
