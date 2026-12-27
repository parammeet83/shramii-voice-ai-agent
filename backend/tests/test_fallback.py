"""The deterministic reader, which works without a language model."""

from datetime import date, timedelta

import pytest

from app.agents.fallback import read_reply
from app.agents.types import Asked, Intent, Language
from app.core.enums import ApplianceType, Priority, SlotCode

TOMORROW = date(2030, 1, 15)  # A Tuesday


def test_english_example() -> None:
    reading = read_reply(
        "My washing machine is making a loud noise. My landmark is near the City Mall. "
        "I prefer 11 AM to 1 PM.",
        "all",
        TOMORROW,
    )
    assert reading.appliance_type is ApplianceType.WASHING_MACHINE
    assert reading.problem_description == "My washing machine is making a loud noise"
    assert reading.address_landmark == "near the City Mall"
    assert reading.preferred_time_slot is SlotCode.LATE_MORNING
    assert reading.language is Language.ENGLISH
    assert reading.urgency_level is Priority.NORMAL
    assert reading.confidence >= 0.5


def test_hindi_example_with_a_time_across_two_slots() -> None:
    reading = read_reply(
        "Mere fridge mein cooling nahi ho rahi hai. Mera ghar City Mall ke paas hai. "
        "Mujhe subah 10 se 12 baje ka time chahiye.",
        "all",
        TOMORROW,
    )
    assert reading.appliance_type is ApplianceType.REFRIGERATOR
    assert reading.problem_description == "Mere fridge mein cooling nahi ho rahi hai"
    assert reading.address_landmark == "City Mall ke paas"
    # 10 to 12 touches 9-11 and 11-13, so neither is assumed.
    assert reading.preferred_time_slot is None
    assert reading.possible_slots == [SlotCode.MORNING, SlotCode.LATE_MORNING]
    assert reading.language is Language.HINDI


def test_hinglish_example() -> None:
    reading = read_reply(
        "AC cooling nahi kar raha, address City Mall ke paas hai, aur afternoon slot chahiye.",
        "all",
        TOMORROW,
    )
    assert reading.appliance_type is ApplianceType.AIR_CONDITIONER
    assert reading.problem_description == "AC cooling nahi kar raha"
    assert reading.address_landmark == "City Mall ke paas"
    assert reading.preferred_time_slot is SlotCode.AFTERNOON
    assert reading.language is Language.HINGLISH


@pytest.mark.parametrize(
    ("spoken", "problem", "landmark", "slot"),
    [
        (
            "my washing machine is making a loud noise my landmark is near the City Mall "
            "I prefer 11:00 a.m. to 1:00 p.m.",
            "my washing machine is making a loud noise",
            "near the City Mall",
            SlotCode.LATE_MORNING,
        ),
        (
            "the fridge is not cooling it is near the bus stop evening",
            "the fridge is not cooling",
            "near the bus stop",
            SlotCode.EVENING,
        ),
        (
            "मेरे फ्रिज में कूलिंग नहीं हो रही है मेरा घर सिटी मॉल के पास है मुझे शाम 4 से 6 बजे का टाइम चाहिए",
            "मेरे फ्रिज में कूलिंग नहीं हो रही है",
            "सिटी मॉल के पास",
            SlotCode.EVENING,
        ),
        (
            "AC cooling nahi kar raha hai address City Mall ke paas hai "
            "mujhe subah 11 baje ka time chahiye",
            "AC cooling nahi kar raha hai",
            "City Mall ke paas",
            SlotCode.LATE_MORNING,
        ),
    ],
)
def test_speech_without_punctuation(
    spoken: str, problem: str, landmark: str, slot: SlotCode
) -> None:
    reading = read_reply(spoken, "all", TOMORROW)
    assert reading.problem_description == problem
    assert reading.address_landmark == landmark
    assert reading.preferred_time_slot is slot


def test_change_from_the_booked_time() -> None:
    """The words of a real call, as speech recognition returned them."""
    reading = read_reply(
        "my microwave is not getting the power supply and my book time is 4:00 p.m. to 6:00 p.m. "
        "can I change is to between 10:00 a.m. to 12:00 p.m. and the landmark near my home is "
        "Mandal traders",
        "all",
        TOMORROW,
    )
    assert reading.intent is Intent.RESCHEDULE
    assert reading.preferred_time_slot is None
    assert reading.possible_slots == [SlotCode.MORNING, SlotCode.LATE_MORNING]
    assert reading.problem_description == "my microwave is not getting the power supply"
    assert reading.address_landmark == "Mandal traders"
    assert reading.question is None


def test_time_before_the_problem() -> None:
    reading = read_reply(
        "4:00 p.m. to 6:00 p.m. my refrigerator is not cooling and the landmark near my home is "
        "Mandal traders",
        "all",
        TOMORROW,
    )
    assert reading.preferred_time_slot is SlotCode.EVENING
    assert reading.problem_description == "my refrigerator is not cooling"
    assert reading.address_landmark == "Mandal traders"


@pytest.mark.parametrize(
    ("text", "slots"),
    [
        ("instead of 4 to 6 pm I want 2 to 4 pm", [SlotCode.AFTERNOON]),
        ("4 to 6 pm does not suit me, come at 9 am", [SlotCode.MORNING]),
        ("2 to 4 pm instead of 4 to 6 pm", [SlotCode.AFTERNOON]),
        ("4 se 6 baje nahi, 2 se 4 baje", [SlotCode.AFTERNOON]),
        ("शाम 4 से 6 बजे नहीं, दोपहर 2 से 4 बजे", [SlotCode.AFTERNOON]),
        ("my booked time is 4 pm please make it 11 am", [SlotCode.LATE_MORNING]),
        ("I want to change the timing to 10 to 12", [SlotCode.MORNING, SlotCode.LATE_MORNING]),
        (
            "I am not available from 4 to 6 pm I am available from 11 to 1 pm",
            [SlotCode.LATE_MORNING],
        ),
        ("it stopped working at 9 am, come at 4 pm", [SlotCode.EVENING]),
        ("9 am or 4 pm", [SlotCode.MORNING, SlotCode.EVENING]),
    ],
)
def test_only_the_wanted_time_is_used(text: str, slots: list[SlotCode]) -> None:
    reading = read_reply(text, "all", TOMORROW)
    found = reading.possible_slots or [reading.preferred_time_slot]
    assert found == slots


@pytest.mark.parametrize(
    "text",
    [
        "this time is not suitable for me",
        "the time does not work for me",
        "4 to 6 is not possible",
        "that slot is not okay",
        "my booked time is 4 to 6 pm can I change it",
        "yeh time theek nahi hai",
        "यह समय ठीक नहीं है",
    ],
)
def test_refusing_the_booked_time_is_never_a_confirmation(text: str) -> None:
    reading = read_reply(text, "all", TOMORROW)
    assert reading.intent is Intent.RESCHEDULE
    assert not reading.keeps_booked_time
    assert reading.preferred_time_slot is None


@pytest.mark.parametrize("text", ["it needs 2 to 3 hours to cool", "it is 4 to 6 years old"])
def test_other_numbers_are_not_times(text: str) -> None:
    reading = read_reply(text, "all", TOMORROW)
    assert reading.preferred_time_slot is None
    assert reading.possible_slots == []


@pytest.mark.parametrize(
    "text",
    [
        "the microwave is not working",
        "it does not work",
        "the fan of the AC does not spin",
        "it also makes a noise",
        "please repair my fridge",
    ],
)
def test_a_broken_appliance_is_not_another_request_or_a_refusal(text: str) -> None:
    reading = read_reply(text, "all", TOMORROW)
    assert reading.intent is None
    assert reading.other_request is None


@pytest.mark.parametrize(
    "text", ["the booked time of 4 to 6 pm is fine", "keep the same time", "keep it"]
)
def test_keeping_the_booked_time(text: str) -> None:
    reading = read_reply(text, "all", TOMORROW)
    assert reading.keeps_booked_time
    assert reading.preferred_time_slot is None


@pytest.mark.parametrize("text", ["it is near my home", "near"])
def test_a_landmark_must_name_a_place(text: str) -> None:
    assert read_reply(text, "all", TOMORROW).address_landmark is None


def test_noise_behind_the_drum_is_not_a_landmark() -> None:
    reading = read_reply("There is a noise behind the drum", "all", TOMORROW)
    assert reading.address_landmark is None
    assert reading.problem_description == "There is a noise behind the drum"


def test_devanagari() -> None:
    reading = read_reply("फ्रिज ठंडा नहीं कर रहा, मंदिर के पास, शाम ४ बजे", "all", TOMORROW)
    assert reading.appliance_type is ApplianceType.REFRIGERATOR
    assert reading.problem_description == "फ्रिज ठंडा नहीं कर रहा"
    assert reading.address_landmark == "मंदिर के पास"
    assert reading.preferred_time_slot is SlotCode.EVENING
    assert reading.language is Language.HINDI


@pytest.mark.parametrize(
    ("text", "slot"),
    [
        ("9 am", SlotCode.MORNING),
        ("subah 11 baje", SlotCode.LATE_MORNING),
        ("late morning", SlotCode.LATE_MORNING),
        ("2 to 4 pm", SlotCode.AFTERNOON),
        ("between 2 and 4 pm", SlotCode.AFTERNOON),
        ("11-1", SlotCode.LATE_MORNING),
        ("between 4 and 6", SlotCode.EVENING),
        ("not 9 am, 4 pm", SlotCode.EVENING),
        ("3", SlotCode.AFTERNOON),
        ("4:30 p.m.", SlotCode.EVENING),
        ("dopahar ko", SlotCode.AFTERNOON),
        ("दस बजे", SlotCode.MORNING),
        ("lunch ke baad", SlotCode.AFTERNOON),
    ],
)
def test_times(text: str, slot: SlotCode) -> None:
    reading = read_reply(text, "time", TOMORROW)
    assert (reading.preferred_time_slot, reading.time_is_vague) == (slot, False)


@pytest.mark.parametrize("text", ["8 pm", "at night", "1:15 pm", "not in the morning"])
def test_times_that_name_no_slot(text: str) -> None:
    reading = read_reply(text, "time", TOMORROW)
    assert reading.preferred_time_slot is None
    assert reading.possible_slots == []


def test_vague_time_is_marked_vague() -> None:
    reading = read_reply("Come sometime after lunch, maybe", "all", TOMORROW)
    assert reading.time_is_vague
    assert reading.problem_description is None
    assert reading.confidence < 0.5


@pytest.mark.parametrize(
    "text",
    [
        "There is a burning smell from it",
        "it is smoking",
        "I got an electric shock",
        "sparks are coming out",
        "jalne ki boo aa rahi hai",
        "dhuan nikal raha hai",
        "इससे जलने की बदबू आ रही है",
        "मशीन से करंट लगता है",
    ],
)
def test_danger_is_urgent(text: str) -> None:
    reading = read_reply(text, "all", TOMORROW)
    assert reading.safety_risk
    assert reading.urgency_level is Priority.URGENT


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Actually, I will not be home", Intent.RESCHEDULE),
        ("Yes, but I won't be at home", Intent.RESCHEDULE),
        ("kal ghar par koi nahi hai", Intent.RESCHEDULE),
        ("Do not call me again", Intent.DO_NOT_CALL),
        ("mujhe dobara call mat karna", Intent.DO_NOT_CALL),
        ("मुझे दोबारा फोन मत करना", Intent.DO_NOT_CALL),
        ("please cancel it", Intent.CANCEL),
        ("रद्द कर दो", Intent.CANCEL),
        ("I am busy", Intent.DECLINE),
        ("I confirm the visit", Intent.CONFIRM),
        ("The door does not close", None),
        ("Please call me before 10", None),
        ("do not cancel", None),
    ],
)
def test_intents(text: str, intent: Intent | None) -> None:
    assert read_reply(text, "all", TOMORROW).intent is intent


@pytest.mark.parametrize("asked", ["all", "problem", "landmark", "time"])
@pytest.mark.parametrize("text", ["hmm", "no", "I don't know", "...", "पता नहीं", "mujhe nahi pata"])
def test_nothing_is_invented(text: str, asked: Asked) -> None:
    reading = read_reply(text, asked, TOMORROW)
    assert reading.appliance_type is None
    assert reading.problem_description is None
    assert reading.address_landmark is None
    assert reading.preferred_time_slot is None
    assert reading.confidence < 0.5


@pytest.mark.parametrize("text", ["Actually, I will not be home", "Hello, please cancel it"])
def test_filler_words_are_not_a_problem(text: str) -> None:
    assert read_reply(text, "all", TOMORROW).problem_description is None


def test_question_is_not_a_problem() -> None:
    reading = read_reply("How much will the repair cost?", "all", TOMORROW)
    assert reading.question == "How much will the repair cost?"
    assert reading.problem_description is None


def test_days() -> None:
    assert read_reply("parso 9 am", "time", TOMORROW).preferred_date == TOMORROW + timedelta(1)
    assert read_reply("Friday evening", "time", TOMORROW).preferred_date == date(2030, 1, 18)
