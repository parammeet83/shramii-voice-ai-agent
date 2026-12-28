"""Search the approved FAQ and price list on this computer, without a model.

The score is TF-IDF cosine similarity: 0.6 for words and 0.4 for three-letter pieces, which forgive
spelling differences. A word list turns Hindi and Hinglish words into one English subject first.
Common spellings of one word are made equal, such as "saaf" and "saf", or "पम्प" and "पंप".

A high score is not enough. The question must also contain every subject an entry requires, no
subject the entry does not cover, and no word that is unknown. "Is the visit charge higher on a
holiday?" is close to the visit charge, but nothing here answers it. Anything unclear is rejected,
because a wrong answer is worse than passing the question to a person.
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

# "फ़्रिज" and "फ्रिज", "पम्प" and "पंप", "मशीन" and "मशिन" are the same words.
_HINDI_SIGNS = re.compile("[\u093c\u200c\u200d]")
_HINDI_LETTERS = str.maketrans("ँीूईऊऑॉ", "ंिुइउआा")
_HINDI_NASAL = re.compile("[ङञणनम]\u094d(?=[क-म])")
# "saaf" and "saf", "theek" and "thik", "wali" and "vali"
_LATIN_SPELLINGS = (
    (re.compile(r"ee"), "i"),
    (re.compile(r"oo"), "u"),
    (re.compile(r"([a-z])\1+"), r"\1"),
    (re.compile(r"w"), "v"),
    (re.compile(r"ph"), "f"),
    (re.compile(r"z"), "j"),
)
_MIN_CORRECTED = 6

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
    # A subject said with other words between: "gas" and "fill" in "the gas is low, please fill it"
    pairs: list[tuple[str, frozenset[str], frozenset[str]]]
    # Every single word of the lists, to recognise a small spelling mistake
    vocabulary: frozenset[str]
    # The words of each entry's own questions
    known: list[frozenset[str]] = field(default_factory=list)
    words: list[list[Vector]] = field(default_factory=list)
    pieces: list[list[Vector]] = field(default_factory=list)
    word_weight: Callable[[str], float] = lambda _: 1.0
    piece_weight: Callable[[str], float] = lambda _: 1.0


def search(question: str, english: str | None, booked: str | None) -> Search:
    """Find entries that clearly answer a question, asked in the customer's words and in English."""
    index = _get_index()
    asked = [text for text in (question, english) if text]
    read = [_read(index, text) for text in asked]
    # Both texts are the same question. If one of them names something else, nobody knows which is
    # right, so together they must fit.
    subjects = set[str]().union(*(found for found, _ in read))
    if _NOT_COVERED in subjects:
        return Search([], 0.0, "The question mentions something the list does not cover")

    scored: list[tuple[float, Entry]] = []
    best = 0.0
    for number, entry in enumerate(index.entries):
        score = max(_score(index, number, text) for text in asked)
        best = max(best, score)
        understood = any(set(others) <= index.known[number] for _, others in read)
        if understood and _fits(index, entry, subjects, booked):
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
    # A subject that the entry also covers must not make the question look less similar.
    entry = index.entries[number]
    beside = entry.allowed_subjects | {"technician"}
    if entry.appliance is None:
        beside |= _APPLIANCES
    beside_words = {f"<{subject}>" for subject in beside - entry.required_subjects}
    asked = _words(index, text)
    without = [word for word in asked if word not in beside_words]
    versions = [_vector(asked, index.word_weight), _vector(without, index.word_weight)]
    pieces = _vector(_pieces(text), index.piece_weight)
    return max(
        0.6 * max(_cosine(words, known_words) for words in versions)
        + 0.4 * _cosine(pieces, known_pieces)
        for known_words, known_pieces in zip(index.words[number], index.pieces[number], strict=True)
    )


def _read(index: _Index, text: str) -> tuple[set[str], list[str]]:
    """The subjects of a question, and the words that are neither a subject nor filler.

    Longest phrases come first, and each word counts once, so "drain pump" is not also "pump".
    """
    text, found = f" {_spell(index, text)} ", set[str]()
    for phrase, subjects in index.phrases:
        if f" {phrase} " in text:
            found |= subjects
            text = text.replace(f" {phrase} ", " | ")
    rest = [word for word in text.split() if word != "|"]
    for subject, things, actions in index.pairs:
        # The thing may also be a subject that was found, such as an appliance.
        if things & {*rest, *found} and actions & set(rest):
            found.add(subject)
            rest = [word for word in rest if word not in things | actions]
    return found, [word for word in rest if word not in index.filler]


def _words(index: _Index, text: str) -> list[str]:
    subjects, others = _read(index, text)
    return [f"<{subject}>" for subject in sorted(subjects)] * 2 + others


def _pieces(text: str) -> list[str]:
    text = fold(text)
    return [f" {text} "[start : start + 3] for start in range(len(text))]


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text.lower())
    return " ".join(re.sub(r"[^\w/ऀ-ॣ०-ॿ]+", " ", text).split())


def fold(text: str) -> str:
    """Write the common spellings of a word in one way. The result is only used to compare."""
    text = _HINDI_SIGNS.sub("", normalise(text)).translate(_HINDI_LETTERS)
    text = _HINDI_NASAL.sub("ं", text)
    for pattern, letters in _LATIN_SPELLINGS:
        text = pattern.sub(letters, text)
    return text


def known_words() -> frozenset[str]:
    """Every word of the list that is no name, folded. The privacy check uses it as well."""
    return _get_index().vocabulary


def _spell(index: _Index, text: str) -> str:
    """Fold a text, and correct one wrong letter in a long word if only one known word is near."""
    words = fold(text).split()
    for number, word in enumerate(words):
        if len(word) < _MIN_CORRECTED or word in index.vocabulary:
            continue
        near = [known for known in index.vocabulary if _one_letter_apart(word, known)]
        if len(near) == 1:
            words[number] = near[0]
    return " ".join(words)


def _one_letter_apart(a: str, b: str) -> bool:
    if a[0] != b[0] or abs(len(a) - len(b)) > 1 or len(b) < _MIN_CORRECTED:
        return False
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    if len(a) == len(b):
        return a[start + 1 :] == b[start + 1 :]
    return a[start + 1 :] == b[start:] or a[start:] == b[start + 1 :]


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
            subjects_of.setdefault(fold(phrase), set()).add(subject)
    filler = frozenset(
        fold(word)
        for word in (
            *terms["filler_words"],
            *(verb + end for v in terms["verbs"] for verb in v["verbs"] for end in v["endings"]),
        )
    )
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
        filler=filler,
        pairs=[
            (
                row["subject"],
                frozenset(map(fold, row["thing"])),
                frozenset(map(fold, row["action"])),
            )
            for row in terms["pairs"]
        ],
        vocabulary=filler | {word for phrase in subjects_of for word in phrase.split()},
    )
    index.known = [
        frozenset(word for text in entry.questions for word in _read(index, text)[1])
        for entry in index.entries
    ]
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
