"""Questions are answered only from the approved, fictional FAQ and price list."""

import json
import re
from typing import Any

import pytest
from langchain_core.runnables import RunnableLambda

from app.agents import detail
from app.agents.types import ReplyReading
from app.core.config import REPO_ROOT
from app.graph import workflow
from app.rag.answer import FaqAnswer, _number_markers, find_problem
from app.rag.knowledge import KNOWLEDGE_DIR, Entry, _get_index, search
from app.services import calls
from tests.helpers import Desk, Json, key, kinds, says
from tests.test_recovery import Crash, crash_once_after

EVALUATION = REPO_ROOT / "data" / "evaluation"
PRICES = {
    "visit_charge": 299,
    "fridge_gas_refill": 2400,
    "fridge_thermostat": 1100,
    "washer_drain_pump": 1600,
    "washer_drum_cleaning": 700,
    "ac_service": 599,
    "ac_gas_refill": 2800,
    "microwave_plate": 450,
}
VISIT = (
    "The technician's first visit for a repair costs [PRICE_1]. It is payable even if you decline "
    "the repair."
)


def load(name: str) -> Any:
    return json.loads((EVALUATION / name).read_text(encoding="utf-8"))


def entry(entry_id: str) -> Entry:
    return next(item for item in _get_index().entries if item.id == entry_id)


# --- The approved content ---


def test_the_approved_prices() -> None:
    content = json.loads((KNOWLEDGE_DIR / "price_list.json").read_text(encoding="utf-8"))
    assert {row["id"]: row["amount_inr"] for row in content["entries"]} == PRICES
    assert content["tax"] == "Included in every price"
    assert all(row["label"].startswith("Fictional") for row in content["entries"])


def test_every_entry_is_fictional_and_bilingual() -> None:
    faq = json.loads((KNOWLEDGE_DIR / "faq.json").read_text(encoding="utf-8"))
    assert len(faq["entries"]) == 12
    assert all(row["label"].startswith("Fictional") for row in faq["entries"])
    for item in _get_index().entries:
        markers = [sorted(re.findall(r"\[\w+\]", text)) for text in item.answers.values()]
        assert markers[0] == markers[1]
        assert {marker[1:-1] for marker in markers[0]} == item.values.keys()
        # No number is left for the model to copy or change.
        assert not re.search(r"[\d₹]", "".join(item.answers.values()))


# --- The search ---


def test_every_example_question_finds_its_entry() -> None:
    for item in _get_index().entries:
        for question in item.questions:
            found = search(question, None, item.appliance).entries
            assert found and found[0].id == item.id, question


@pytest.mark.parametrize("part", [None, "second_visit"])
def test_no_wrong_entry_for_the_known_questions(part: str | None) -> None:
    questions = load("faq_questions.json")
    questions = questions[part] if part else questions
    for row in questions["not_answerable"]:
        assert search(row["question"], None, row["booked_appliance"]).entries == [], row
    for row in questions["answerable"]:
        found = search(row["question"], None, row["booked_appliance"]).entries
        assert not found or found[0].id == row["expected"], row


def test_the_garbled_question_is_rejected() -> None:
    assert search("how much time does gas refill take price", None, "refrigerator").entries == []


@pytest.mark.parametrize(
    ("booked", "expected"),
    [("air_conditioner", "ac_gas_refill"), ("refrigerator", "fridge_gas_refill")],
)
def test_the_booked_appliance_decides_when_none_is_named(booked: str, expected: str) -> None:
    assert search("gas refill price", None, booked).entries[0].id == expected
    assert search("gas refill price", None, "microwave").entries == []


def test_another_appliance_is_rejected() -> None:
    assert search("microwave gas refill price", None, "refrigerator").entries == []


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("फ़्रीज़ का थर्मोस्टैट बदलने की क़ीमत?", "fridge_thermostat"),
        ("पम्प बदलने में कितना ख़र्चा आएगा", "washer_drain_pump"),
        ("ac ki sarvis kitne me hoti hai", "ac_service"),
        ("AC mein gas dalwane ka kitna lagega", "ac_gas_refill"),
        ("repair par garanti milti hai?", "repair_warranty"),
        ("Do I pay the visit charge if I decline the repair?", "visit_charge"),
        ("dusri baar aane ke paise lagenge kya", "visit_charge"),
    ],
)
def test_other_spellings_and_wordings_are_found(said: str, expected: str) -> None:
    found = search(said, None, None).entries
    assert found and found[0].id == expected


@pytest.mark.parametrize(
    "said",
    [
        "Do you charge more for a visit on a holiday?",
        "Is the AC service fee lower in winter?",
        "Can I pay next week?",
        "paani ka bill kitna aata hai",
        "क्या विज़िट चार्ज में से कुछ कम हो सकता है?",
        "वॉशिंग मशीन के ड्रम की बेयरिंग का दाम?",
        "naya drum kitne ka",
        "kitni der mein aaoge",
        "How much is it?",
    ],
)
def test_an_unknown_word_or_missing_subject_goes_to_a_person(said: str) -> None:
    """Each of these is close to an approved text, but nothing there answers it."""
    assert search(said, None, "washing_machine").entries == []


@pytest.mark.parametrize(
    ("said", "english"),
    [
        ("cooler ki service ka rate", "What is the price of AC service?"),
        ("fridge gas refill ka price", "How much is an AC gas refill?"),
        ("compressor kitne ka hai", "What is the visit charge?"),
        ("bill galat hai, visit charge?", "Do I need to be at home?"),
    ],
)
def test_a_wrong_translation_gives_no_answer(said: str, english: str) -> None:
    assert search(said, english, None).entries == []


def test_no_evaluation_question_gets_a_wrong_price() -> None:
    """The final questions have two known wrong matches, and neither is about a price."""
    wrong = []
    for name in (
        "faq_unseen_questions",
        "faq_final_questions",
        *(f"faq_tuning_questions_{n}" for n in (1, 2, 3)),
    ):
        questions = load(f"{name}.json")
        for row in (*questions["answerable"], *questions["not_answerable"]):
            found = search(row["question"], None, row["booked_appliance"]).entries
            wrong += [(row["question"], e.id) for e in found[:1] if e.id != row["expected"]]
            assert len(found) <= 3
    assert sorted(entry for _, entry in wrong) == ["adult_at_home", "payment"]


def test_the_english_version_helps() -> None:
    said = "sirf jhaankne ka hisab bataiye"
    assert search(said, None, None).entries == []
    assert search(said, "What is the visit charge?", None).entries[0].id == "visit_charge"


# --- Checking the model's answer ---


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        ({}, None),
        ({"complete": False}, "fully answer"),
        ({"answer": ""}, "fully answer"),
        ({"entry_ids": ["bill"]}, "not found"),
        ({"entry_ids": []}, "not found"),
        ({"answer": "The first visit costs 299 rupees."}, "number"),
        ({"answer": "The first visit costs three hundred. [PRICE_1]"}, "number"),
        ({"answer": "पहली विज़िट का शुल्क तीन सौ है [PRICE_1]"}, "number"),
        ({"answer": "The first visit costs [PRICE_2]."}, "unknown marker"),
        ({"answer": "The first visit for a repair has a charge."}, "price is missing"),
        ({"answer": "The first visit costs [PRICE_1] and has a discount."}, "promise"),
        ({"answer": "The first visit is free, normally [PRICE_1]."}, "promise"),
        ({"answer": "[PRICE_1] Our office in Mumbai opens daily for walk-in customers."}, "close"),
    ],
)
def test_unsupported_answers_are_rejected(reply: Json, problem: str | None) -> None:
    visit = entry("visit_charge")
    texts = {"visit_charge": visit.answers["en"].replace("[PRICE]", "[PRICE_1]")}
    good = {"complete": True, "entry_ids": ["visit_charge"], "answer": VISIT}
    found = find_problem(FaqAnswer.model_validate({**good, **reply}), texts, [visit])
    assert found is None if problem is None else problem in (found or "")


# --- In a call ---


class StandIn:
    """Reads a reply first, then words an answer."""

    def __init__(self, *answers: Any) -> None:
        self.answers, self.sent = list(answers), []

    def with_structured_output(self, *_: Any, **__: Any) -> Any:
        def answer(messages: Any) -> Any:
            self.sent.append(messages)
            value = self.answers.pop(0)
            if isinstance(value, Exception):
                raise value
            return value

        return RunnableLambda(answer)


@pytest.fixture
def use(monkeypatch: pytest.MonkeyPatch) -> Any:
    def install(*answers: Any) -> StandIn:
        stand_in = StandIn(*answers)
        monkeypatch.setattr("app.agents.reader.get_chat_model", lambda: stand_in)
        monkeypatch.setattr("app.rag.answer.get_chat_model", lambda: stand_in)
        monkeypatch.setattr("app.agents.model._wait", lambda _: None)
        return stand_in

    return install


def asks(question: str, english: str) -> ReplyReading:
    return ReplyReading(
        problem_description="Not cooling",
        address_landmark="the mall",
        question=question,
        question_in_english=english,
        confidence=0.9,
    )


VISIT_ANSWER = FaqAnswer(complete=True, entry_ids=["visit_charge"], answer=VISIT)
ASKED = "What is the visit charge?"


def agent_words(call: Json) -> str:
    return " ".join(t["text"] for t in call["conversation_history"] if t["speaker"] == "agent")


def test_a_known_price_is_answered_and_needs_no_person(desk: Desk, use: Any) -> None:
    stand_in = use(asks(ASKED, ASKED), VISIT_ANSWER)
    call = desk.call("SHR-1001", key("1"), says(f"Not cooling, near the mall. {ASKED}"))
    words = agent_words(call)
    assert "costs ₹299" in words
    assert "A second visit for the same unresolved repair has no additional visit charge" in words
    assert "fictional sample information" in words
    assert kinds(call) == ["CONFIRM_VISIT"]
    assert call["escalation_id"] is None
    assert "299" not in str(stand_in.sent)  # The model never sees an amount
    log = desk.mongo["rag_interaction_logs"].find_one() or {}
    assert (log["answered"], log["entries"]) == (True, ["visit_charge"])
    assert log["score"] >= 0.45


def test_the_unknown_repair_cost_goes_to_a_person(desk: Desk, use: Any) -> None:
    """Assignment case 7. The answer is not in the list, so the model is not even asked."""
    question = "How much will the repair cost?"
    stand_in = use(asks(question, question))
    call = desk.call("SHR-1001", key("1"), says(f"Not cooling, near the mall. {question}"))
    assert len(stand_in.sent) == 1
    assert "₹" not in agent_words(call)
    assert "I do not have the answer" in agent_words(call)
    assert kinds(call) == ["CONFIRM_VISIT"]
    assert desk.case(call).reason == "unanswered_question"
    log = desk.mongo["rag_interaction_logs"].find_one() or {}
    assert (log["answered"], log["answer"]) == (False, None)


@pytest.mark.parametrize(
    "bad",
    [
        FaqAnswer(complete=True, entry_ids=["visit_charge"], answer="It costs only 199 rupees"),
        FaqAnswer(complete=False, entry_ids=[], answer=""),
    ],
)
def test_a_rejected_answer_goes_to_a_person(desk: Desk, use: Any, bad: FaqAnswer) -> None:
    use(asks(ASKED, ASKED), bad)
    call = desk.call("SHR-1001", key("1"), says(f"Not cooling, near the mall. {ASKED}"))
    assert "199" not in agent_words(call)
    assert "I do not have the answer" in agent_words(call)
    assert desk.case(call).reason == "unanswered_question"


def test_a_failing_model_does_not_hold_up_the_visit(desk: Desk, use: Any) -> None:
    use(asks(ASKED, ASKED), TimeoutError(), TimeoutError())
    call = desk.call("SHR-1001", key("1"), says(f"Not cooling, near the mall. {ASKED}"))
    assert kinds(call) == ["CONFIRM_VISIT"]
    assert desk.case(call).reason == "unanswered_question"


def test_a_question_at_the_menu(desk: Desk, use: Any) -> None:
    reading = ReplyReading(question=ASKED, question_in_english=ASKED, confidence=0.9)
    use(reading, VISIT_ANSWER)
    call = desk.call("SHR-1001", says(ASKED))
    assert "₹299" in agent_words(call)
    assert call["expects"] == "key"


def test_danger_is_never_answered_from_the_faq(desk: Desk, use: Any) -> None:
    stand_in = use()
    call = desk.call("SHR-1001", key("1"), says(f"There is smoke. {ASKED}"))
    assert stand_in.sent == []
    assert kinds(call) == ["HUMAN_HANDOFF"]
    assert "₹" not in agent_words(call)


def test_a_hindi_answer(desk: Desk, use: Any) -> None:
    said = "फ्रिज ठंडा नहीं करता, मॉल के पास। विज़िट का चार्ज कितना है?"
    answer = FaqAnswer(
        complete=True,
        entry_ids=["visit_charge"],
        answer="तकनीशियन की पहली विज़िट का शुल्क [PRICE_1] है।",
    )
    use(asks("विज़िट का चार्ज कितना है?", ASKED), answer)
    call = desk.call("SHR-1001", key("1"), says(said))
    assert "₹299" in agent_words(call)
    assert "दूसरी विज़िट पर कोई अतिरिक्त विज़िट चार्ज नहीं लगता" in agent_words(call)
    assert "काल्पनिक" in agent_words(call)


@pytest.mark.parametrize("step", ["read_details", "answer_question"])
def test_a_crash_never_asks_the_model_twice(
    desk: Desk, use: Any, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    stand_in = use(asks(ASKED, ASKED), VISIT_ANSWER)
    call = desk.call("SHR-1001", key("1"))
    crash_once_after(monkeypatch, detail, step)
    with pytest.raises(Crash):
        desk.respond(call, says(f"Not cooling, near the mall. {ASKED}"))
    assert calls.recover_calls() == 1
    workflow.get_workflow.cache_clear()
    assert len(stand_in.sent) == 2
    ended = desk.client.get(f"/api/v1/agents/runs/{call['call_id']}").json()
    assert kinds(ended) == ["CONFIRM_VISIT"]
    assert agent_words(ended).count("₹299") == 1


@pytest.mark.parametrize(
    ("entry_id", "language", "answer"),
    [
        ("visit_charge", "en", "The visit costs [PRICE_1]. It is not payable if you decline it."),
        ("change_visit", "en", "There is a charge to change or cancel the appointment."),
        ("ac_gas_refill", "en", "It costs [PRICE_1] per AC. Repair of a leaking pipe is included."),
        ("duration", "en", "A visit takes about [MINUTES_1]. This is a guarantee."),
        ("payment", "en", "You can't pay the technician by card."),
        ("change_visit", "hi", "विज़िट से पहले अपॉइंटमेंट बदलने या रद्द करने का शुल्क है।"),
    ],
)
def test_an_answer_with_the_opposite_meaning_is_rejected(
    entry_id: str, language: str, answer: str
) -> None:
    entry = next(entry for entry in _get_index().entries if entry.id == entry_id)
    texts, _ = _number_markers([entry], language)
    reply = FaqAnswer(complete=True, entry_ids=[entry_id], answer=answer)
    assert "into a no" in (find_problem(reply, texts, [entry]) or "")


def test_every_approved_text_passes_its_own_check() -> None:
    for entry in _get_index().entries:
        for language in ("en", "hi"):
            texts, _ = _number_markers([entry], language)
            reply = FaqAnswer(complete=True, entry_ids=[entry.id], answer=texts[entry.id])
            assert find_problem(reply, texts, [entry]) is None, (entry.id, language)
