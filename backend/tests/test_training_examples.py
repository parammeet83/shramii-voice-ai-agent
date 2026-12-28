"""The ten fine-tuning samples fit the detail agent's form, and its fixed checks accept them."""

import json
from collections import Counter
from datetime import date

import pytest

from app.agents import fallback, safeguards
from app.agents.types import ReplyReading
from app.core.config import REPO_ROOT

PATH = REPO_ROOT / "data" / "training" / "shramii_training_examples.jsonl"
LINES = PATH.read_text(encoding="utf-8").splitlines()
EXAMPLES = [json.loads(line) for line in LINES]


def test_ten_lines_in_three_languages() -> None:
    assert len(EXAMPLES) == 10
    languages = Counter(example["output"]["language"] for example in EXAMPLES)
    assert languages == {"en": 4, "hi": 3, "hinglish": 3}


@pytest.mark.parametrize("example", EXAMPLES, ids=[e["case"] for e in EXAMPLES])
def test_the_output_fits_the_form(example: dict) -> None:  # type: ignore[type-arg]
    output, said = example["output"], example["customer_text"]
    assert list(output) == list(ReplyReading.model_fields)  # Every field, and no invented one
    reading = ReplyReading.model_validate_json(json.dumps(output), strict=True)
    assert reading.model_dump(mode="json") == output
    for name in ("problem_description", "address_landmark"):
        assert (output[name] or "") in said  # The customer's own words
    details = ("appliance_type", "problem_description", "address_landmark", "preferred_time_slot")
    assert output["missing_fields"] == [name for name in details if output[name] is None]


@pytest.mark.parametrize("example", EXAMPLES, ids=[e["case"] for e in EXAMPLES])
def test_the_fixed_checks_accept_it(example: dict) -> None:  # type: ignore[type-arg]
    tomorrow = date.fromisoformat(example["tomorrow"])
    rules = fallback.read_reply(example["customer_text"], example["asked"], tomorrow)
    reading = ReplyReading.model_validate(example["output"])
    assert safeguards.reconcile(reading, rules, tomorrow) is None
    assert reading.language is rules.language
    assert reading.safety_risk is rules.safety_risk
