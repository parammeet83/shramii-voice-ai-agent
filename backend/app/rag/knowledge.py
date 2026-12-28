"""Search the approved FAQ and price list on this computer, without a model.

The score is TF-IDF cosine similarity: 0.6 for words and 0.4 for three-letter pieces, which forgive
spelling differences. A word list turns Hindi and Hinglish words into one English subject first.

A high score is not enough. The question must also contain every subject an entry requires, and no
subject the entry does not cover. Anything unclear is rejected, because a wrong answer is worse than
passing the question to a person.
"""

import json
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from app.core.config import REPO_ROOT, get_settings
from app.core.enums import ApplianceType

KNOWLEDGE_DIR = REPO_ROOT / "data" / "knowledge"
MAX_ENTRIES = 3
# Two different answers with almost the same score mean that the question is ambiguous.
_TOO_CLOSE = 0.05
_NOT_COVERED = "not_covered"
_APPLIANCES = frozenset(ApplianceType)
# These say what a question is about, not what is asked.
_GENERAL = _APPLIANCES | {"technician"}

# Python does not count Hindi vowel signs as letters. With \b, "चार" (four) is found in "चार्ज".
HINDI_START, HINDI_END = r"(?<![\wऀ-ॣ०-ॿ])", r"(?![\wऀ-ॣ०-ॿ])"

Vector = dict[str, float]


@dataclass(frozen=True, slots=True)
class Entry:
    id: str
    is_price: bool
    appliance: str | None
    required_subjects: frozenset[str]
    rejected_subjects: frozenset[str]
    # Subjects that may be mentioned beside the required ones
    allowed_subjects: frozenset[str]
    questions: tuple[str, ...]
    # The approved text for each language, with markers such as [PRICE] instead of numbers
    answers: dict[str, str]
    values: dict[str, dict[str, str]]


@dataclass(frozen=True, slots=True)
class Search:
    # The best first. Empty when nothing answers the question.
    entries: list[Entry]
    score: float
    # Why nothing was found
    reason: str | None = None


@dataclass(slots=True)
class _Index:
    entries: list[Entry]
    phrases: list[tuple[str, frozenset[str]]]
    filler: frozenset[str]
    words: list[list[Vector]] = field(default_factory=list)
    pieces: list[list[Vector]] = field(default_factory=list)
    word_weight: Callable[[str], float] = lambda _: 1.0
    piece_weight: Callable[[str], float] = lambda _: 1.0


def search(question: str, english: str | None, booked: str | None) -> Search:
    """Find entries that clearly answer a question, asked in the customer's words and in English."""
    index = _get_index()
    asked = [text for text in (question, english) if text]
    found = [_subjects(index, text) for text in asked]
    if any(_NOT_COVERED in subjects for subjects in found):
        return Search([], 0.0, "The question mentions something the list does not cover")

    scored: list[tuple[float, Entry]] = []
    best = 0.0
    for number, entry in enumerate(index.entries):
        score = max(_score(index, number, text) for text in asked)
        best = max(best, score)
        if any(_fits(index, entry, subjects, booked) for subjects in found):
            scored.append((score, entry))
    scored = [item for item in scored if item[0] >= get_settings().rag_min_score]
    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return Search([], best, "No entry clearly answers the question")
    if len(scored) > 1 and scored[0][0] - scored[1][0] < _TOO_CLOSE:
        return Search([], scored[0][0], "Several entries fit equally well")
    return Search([entry for _, entry in scored[:MAX_ENTRIES]], scored[0][0])


def _fits(index: _Index, entry: Entry, subjects: set[str], booked: str | None) -> bool:
    appliances = subjects & _APPLIANCES
    if not entry.required_subjects <= subjects or entry.rejected_subjects & subjects:
        return False
    if len(appliances) > 1 and "which_appliances" not in entry.required_subjects:
        return False
    if subjects - entry.required_subjects - entry.allowed_subjects - _GENERAL:
        return False
    if entry.appliance is None:
        return True
    if appliances:
        return entry.appliance in appliances
    # "How much is a gas refill?" is about the booked appliance, if other entries fit it as well.
    same = [e for e in index.entries if e.required_subjects == entry.required_subjects]
    return entry.appliance == booked or len(same) == 1


def _score(index: _Index, number: int, text: str) -> float:
    words = _vector(_words(index, text), index.word_weight)
    pieces = _vector(_pieces(text), index.piece_weight)
    return max(
        0.6 * _cosine(words, known_words) + 0.4 * _cosine(pieces, known_pieces)
        for known_words, known_pieces in zip(index.words[number], index.pieces[number], strict=True)
    )


def _subjects(index: _Index, text: str) -> set[str]:
    """Longest phrases first, and each word counts once, so "drain pump" is not also "pump"."""
    text, found = f" {normalise(text)} ", set[str]()
    for phrase, subjects in index.phrases:
        if f" {phrase} " in text:
            found |= subjects
            text = text.replace(f" {phrase} ", " | ")
    return found


def _words(index: _Index, text: str) -> list[str]:
    rest = f" {normalise(text)} "
    for phrase, _ in index.phrases:
        rest = rest.replace(f" {phrase} ", " ")
    subjects = [f"<{subject}>" for subject in sorted(_subjects(index, text))]
    return subjects * 2 + [word for word in rest.split() if word not in index.filler]


def _pieces(text: str) -> list[str]:
    text = normalise(text)
    return [f" {text} "[start : start + 3] for start in range(len(text))]


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text.lower())
    return " ".join(re.sub(r"[^\w/ऀ-ॣ०-ॿ]+", " ", text).split())


def _vector(terms: list[str], weight: Callable[[str], float]) -> Vector:
    return {term: count * weight(term) for term, count in Counter(terms).items()}


def _cosine(a: Vector, b: Vector) -> float:
    product = sum(value * b.get(term, 0.0) for term, value in a.items())
    length = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return product / length if length else 0.0


def _weights(documents: list[list[str]]) -> Callable[[str], float]:
    counts = Counter(term for terms in documents for term in set(terms))
    total = len(documents)
    return lambda term: math.log((1 + total) / (1 + counts[term])) + 1


def _load(name: str) -> dict[str, Any]:
    content: dict[str, Any] = json.loads((KNOWLEDGE_DIR / name).read_text(encoding="utf-8"))
    return content


@lru_cache
def _get_index() -> _Index:
    prices, faq, terms = _load("price_list.json"), _load("faq.json"), _load("terms.json")
    together: dict[str, list[str]] = terms["subjects_that_may_appear_together"]
    subjects_of: dict[str, set[str]] = {}
    for subject, phrases in terms["terms"].items():
        for phrase in phrases:
            subjects_of.setdefault(normalise(phrase), set()).add(subject)
    index = _Index(
        entries=[
            _entry(row, together, is_price=is_price)
            for rows, is_price in ((prices["entries"], True), (faq["entries"], False))
            for row in rows
        ],
        phrases=[
            (phrase, frozenset(subjects_of[phrase]))
            for phrase in sorted(subjects_of, key=len, reverse=True)
        ],
        filler=frozenset(terms["filler_words"]),
    )
    words = [[_words(index, text) for text in entry.questions] for entry in index.entries]
    pieces = [[_pieces(text) for text in entry.questions] for entry in index.entries]
    index.word_weight = _weights([terms for group in words for terms in group])
    index.piece_weight = _weights([terms for group in pieces for terms in group])
    index.words = [[_vector(terms, index.word_weight) for terms in group] for group in words]
    index.pieces = [[_vector(terms, index.piece_weight) for terms in group] for group in pieces]
    return index


def _entry(row: dict[str, Any], together: dict[str, list[str]], *, is_price: bool) -> Entry:
    values = dict(row["values"])
    if is_price:
        amount = f"₹{row['amount_inr']:,}"
        values["PRICE"] = {"en": amount, "hi": amount}
    default = ["repair", "visit"] if is_price else []
    return Entry(
        id=row["id"],
        is_price=is_price,
        appliance=row["appliance"],
        required_subjects=frozenset(row["required_subjects"]),
        rejected_subjects=frozenset(row.get("rejected_subjects", [])),
        allowed_subjects=frozenset(together.get(row["id"], default)),
        questions=tuple(row["questions"]),
        answers={"en": row["answer_en"], "hi": row["answer_hi"]},
        values=values,
    )
