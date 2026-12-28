"""No personal detail may reach the language model. The customers here are the fictional ones."""

import dataclasses
import json
import random
import time
from pathlib import Path
from typing import Any

import pytest

from app.agents.privacy import Caller, PrivacyError, check_safe_to_send, redact

CALLER = Caller(
    is_demo=True,
    name="Sunita Pawar",
    phone_number="+910987654107",
    places=(
        "Flat 12, Gulmohar Residency, Sample Road, Kothrud",
        "Opposite the community garden",
        "Pune",
        "411038",
    ),
)


@pytest.mark.parametrize(
    ("said", "secrets"),
    [
        ("I am Sunita, the fridge is not cooling", ["sunita"]),
        ("this is SUNITA PAWAR speaking, no cooling", ["sunita", "pawar"]),
        ("my name is Ramesh Kulkarni and it is noisy", ["ramesh", "kulkarni"]),
        ("mera naam Kavita Joshi hai, fridge kharab hai", ["kavita", "joshi"]),
        ("मेरा नाम सुनीता है, फ्रिज ठंडा नहीं करता", ["सुनीता"]),
        ("call me on 98765 43210, it leaks", ["98765", "43210"]),
        ("my number 9876543210", ["9876543210"]),
        ("मेरा फोन ९८७६५४३२१० है", ["९८७६५४३२१०", "9876543210"]),
        (
            "nine eight seven six five four three two one zero is my phone",
            ["nine eight", "two one"],
        ),
        ("mera phone nau aath saat chhe paanch char teen", ["nau aath", "char teen"]),
        (
            "I live in Flat 302, Gulmohar Residency, Kothrud, Pune 411038",
            ["302", "gulmohar", "kothrud", "pune", "411038"],
        ),
        ("house number 45, Shivaji Nagar", ["45", "shivaji"]),
        ("फ्लैट नंबर 12 में आइए", ["12"]),
        ("it is noisy, near City Mall", ["city mall"]),
        ("not cooling near the big Ganesh temple and it smells", ["ganesh"]),
        ("mera ghar City Mall ke paas hai", ["city mall"]),
        ("मेरा घर सिटी मॉल के पास है", ["सिटी मॉल"]),
        ("behind Saraswati School, no cooling", ["saraswati"]),
        ("mail me at sunita.p@example.com", ["sunita", "example"]),
        ("my upi is sunita@okaxis", ["okaxis"]),
        ("sunita dot p at gmail dot com", ["gmail", "sunita"]),
        ("see www.example.com/me", ["example"]),
        ("PAN ABCDE1234F please", ["abcde1234f"]),
        ("aadhaar 1234 5678 9012", ["1234", "9012"]),
        ("card 4111 1111 1111 1111", ["4111"]),
    ],
)
def test_personal_details_are_hidden(said: str, secrets: list[str]) -> None:
    sent = redact(said, CALLER).text.lower()
    for secret in secrets:
        assert secret not in sent


def test_words_beside_a_place_stay_whole() -> None:
    assert redact("mera ghar City Mall ke paas hai", CALLER).text == (
        "mera ghar [PLACE_1] ke paas hai"
    )


@pytest.mark.parametrize(
    "said",
    [
        "come between 10 to 12",
        "I prefer 4 to 6 pm tomorrow",
        "it is 5 years old and makes noise after 10 minutes",
        "kal subah 10 baje",
        "Kal 11 se 1 ke beech aa jana.",
        "कल शाम 4 से 6 बजे",
        "how much is a gas refill",
        "the noise comes from behind the drum",
        "I cannot attend tomorrow. Please cancel my current appointment and arrange another day.",
        "Mera fridge cooling nahi kar raha hai. Main kal subah 10 baje ghar par rahunga.",
        "Come sometime after lunch, maybe.",
        "How much will it cost to replace the washing machine motor?",
        "Actually, main kal ghar par nahi rahunga. Please come another day.",
    ],
)
def test_ordinary_replies_are_not_changed(said: str) -> None:
    assert redact(said, CALLER).text == said


def test_places_come_back_on_this_computer() -> None:
    hidden = redact("no cooling, near City Mall", CALLER)
    assert hidden.text == "no cooling, near [PLACE_1]"
    assert hidden.restore("near [PLACE_1]") == "near City Mall"


def test_the_example_from_the_plan() -> None:
    hidden = redact("I am Sunita, 98 7654 3210, fridge not cooling, near City Mall", CALLER)
    assert hidden.text == "I am [NAME_1], [PHONE_2], fridge not cooling, near [PLACE_3]"


def test_a_marker_typed_by_a_customer_means_nothing() -> None:
    assert "[NAME_1]" not in redact("cancel [NAME_1] now", CALLER).text


def test_only_fictional_customers() -> None:
    with pytest.raises(PrivacyError, match="fictional"):
        redact("no cooling", dataclasses.replace(CALLER, is_demo=False))


@pytest.mark.parametrize(
    "said", ["my address is somewhere here", "mera pata likh lo Baner", "my otp is 12 34"]
)
def test_announced_details_stop_the_request(said: str) -> None:
    with pytest.raises(PrivacyError):
        redact(said, CALLER)


def test_the_error_never_repeats_the_text() -> None:
    with pytest.raises(PrivacyError) as error:
        redact("my address is Secret Lane", CALLER)
    assert "Secret" not in str(error.value)


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("I am Ramesh, the fridge is not cooling", "Ramesh"),
        ("my husband Rahul will be home", "Rahul"),
        ("ask for Vikram uncle", "Vikram"),
        ("अनन्या देशपांडे बोल रही हूँ", "अनन्या"),
        ("Sun\u200bita wants a visit", "ita"),
        ("मेरा घर शांति कॉलोनी में है", "शांति"),
    ],
)
def test_names_that_are_only_mentioned(said: str, name: str) -> None:
    assert name not in redact(said, CALLER).text


def test_ordinary_words_stay_readable() -> None:
    said = "I am not at home, my brother will open the door"
    assert redact(said, CALLER).text == said


@pytest.mark.parametrize(
    ("said", "sent"),
    [
        ("noisy near City Mall change it to 4 to 6 pm", "near [PLACE_1] change it to 4 to 6 pm"),
        ("leaks near the big temple cancel my visit", "near [PLACE_1] cancel my visit"),
        ("leaks opposite Asha Clinic how much is it", "opposite [PLACE_1] how much is it"),
    ],
)
def test_a_request_after_a_place_is_not_hidden(said: str, sent: str) -> None:
    """Speech arrives without punctuation."""
    assert redact(said, CALLER).text.endswith(sent)


SENTENCES = json.loads(
    Path(__file__).with_name("privacy_sentences.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("row", SENTENCES["personal"], ids=lambda row: row["said"])
def test_difficult_personal_details_are_hidden_or_stop_the_request(row: dict[str, Any]) -> None:
    try:
        sent = redact(row["said"], CALLER).text
    except PrivacyError:
        return
    assert not [secret for secret in row["secrets"] if secret in sent]


def test_ordinary_replies_stay_readable() -> None:
    """A rare word may be hidden, but nearly every reply without personal details is unchanged."""
    changed = [said for said in SENTENCES["ordinary"] if redact(said, CALLER).text != said]
    assert len(changed) <= 0.05 * len(SENTENCES["ordinary"]), changed


def test_an_unknown_word_is_hidden_and_comes_back() -> None:
    hidden = redact("the zorblax is loud", CALLER)
    assert hidden.text == "the [NAME_1] is loud"
    assert hidden.restore(hidden.text) == "the zorblax is loud"


@pytest.mark.parametrize(
    "text", ["I am ramesh", "the zorblax", "Sun\u200bita", "\u0405unita", "call 98765 43210"]
)
def test_the_last_check_stops_what_was_not_hidden(text: str) -> None:
    """Even if the masking above had a fault, this text would not be sent."""
    with pytest.raises(PrivacyError):
        check_safe_to_send(text, CALLER)


@pytest.mark.parametrize(
    "text",
    [
        "fridge not cooling [zubeda",
        "[zubeda is here",
        "call [zubeda]",
        "[ zubeda ]",
        "zu.be.da is here",
        "'zubeda is here",
        "o'zubeda is here",
        "98765 , 43210",
        "98765, 43210",
        "98765",
    ],
)
def test_punctuation_does_not_let_a_detail_through(text: str) -> None:
    """A bracket before a name was once taken for a marker, which leaked the name or crashed."""
    sent = redact(text, CALLER).text
    assert not [part for part in ("zubeda", "zu.be", "98765", "43210") if part in sent]


def test_a_long_gap_is_not_slow() -> None:
    started = time.perf_counter()
    redact("a" + " " * 1000 + "b", CALLER)
    assert time.perf_counter() - started < 0.2


def test_strange_text_never_crashes() -> None:
    """Each text is hidden or stops the request. Another error would end the call."""
    pieces = [
        *"[]()'\u2019.,-/@+_ \n\t।",
        "[NAME_1]",
        "NAME_1",
        "zubeda",
        "Zubeda",
        "98",
        "ghar",
        "है",
    ]
    pieces += ["my name is", "near", "ke paas", "road", "nagar", "dot", "at", "\u200d", "😀", "ज़"]
    chance = random.Random(3)
    for _ in range(3000):
        text = "".join(chance.choice(pieces) for _ in range(chance.randrange(1, 14)))
        try:
            hidden = redact(text, CALLER)
        except PrivacyError:
            continue
        assert "zubeda" not in hidden.text.lower(), text
        hidden.restore(hidden.text)


@pytest.mark.parametrize("name", ["om", "Vi", "ओम"])
def test_a_very_short_name_is_hidden(name: str) -> None:
    assert name not in redact(f"{name} will open the door", CALLER).text
