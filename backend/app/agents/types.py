"""Structured values the agents exchange."""

from datetime import date
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import ApplianceType, EscalationReason, Priority, SlotCode

# How a result was produced. Shown in logs, in MongoDB and in the dashboard.
Method = Literal["language_model", "fallback_no_model", "fallback_model_error", "rules"]

# What the customer was last asked about
Asked = Literal["menu", "all", "problem", "landmark", "time"]


class Intent(StrEnum):
    """What the customer wants. The latest explicit one wins over earlier ones."""

    CONFIRM = "confirm"
    CANCEL = "cancel"
    RESCHEDULE = "reschedule"
    DO_NOT_CALL = "do_not_call"
    # Does not want to continue this conversation
    DECLINE = "decline"


class Language(StrEnum):
    ENGLISH = "en"
    HINDI = "hi"
    HINGLISH = "hinglish"


class ExtractedDetails(BaseModel):
    """The details in one or more customer replies. Anything not said stays empty."""

    appliance_type: ApplianceType | None = Field(None, description="Only if the reply names it")
    problem_description: str | None = Field(
        None, max_length=500, description="What is wrong, briefly, in the customer's own words"
    )
    address_landmark: str | None = Field(
        None, max_length=300, description="A landmark near the customer's home"
    )
    preferred_time_slot: SlotCode | None = Field(
        None,
        description="morning is 9 to 11, late_morning is 11 to 13, afternoon is 14 to 16, "
        "evening is 16 to 18. Empty if the time does not fit exactly one of these",
    )
    urgency_level: Priority = Field(
        Priority.NORMAL,
        description="urgent: danger, or the customer says it is urgent. high: spoiling food or "
        "leaking water. Otherwise normal",
    )
    language: Language = Language.ENGLISH
    confidence: float = Field(
        0.0,
        ge=0,
        le=1,
        description="From 0 to 1: how sure you are that you understood the whole reply",
    )
    missing_fields: list[str] = Field(
        default_factory=list, description="Names of the fields above that the reply does not give"
    )
    requires_human: bool = Field(
        False, description="True for danger, or for something this system cannot arrange"
    )


def _require_every_field(schema: dict[str, Any]) -> None:
    schema["required"] = list(schema["properties"])
    for field in schema["properties"].values():
        field.pop("default", None)


class ReplyReading(ExtractedDetails):
    """Everything one reply says. This is the form the language model fills in."""

    # Without this, every field is optional and the model may answer with an empty form.
    model_config = ConfigDict(json_schema_extra=_require_every_field)

    intent: Intent | None = Field(
        None,
        description="Only if the reply states it. reschedule includes not being home at the booked "
        "time. do_not_call means never phone again. decline means not wanting to talk now",
    )
    cancels_and_rearranges: bool = Field(
        False,
        description="True if the reply gives up this appointment and also asks for another day or "
        "time",
    )
    refuses_service: bool = Field(
        False, description="True only if the reply clearly says the repair is not wanted any more"
    )
    keeps_booked_time: bool = Field(
        False, description="True only if the reply clearly wants the time that is already booked"
    )
    possible_slots: list[SlotCode] = Field(
        default_factory=list,
        description="If the time the customer wants touches several slots, such as 10 to 12, list "
        "them",
    )
    time_is_vague: bool = Field(
        False, description="True for an indefinite time, such as 'sometime' or 'maybe'"
    )
    preferred_date: date | None = Field(
        None, description="Only if the reply names a day. Work it out from the dates given"
    )
    safety_risk: bool = Field(
        False, description="Burning smell, smoke, sparks, fire, electric shock or gas"
    )
    new_location: str | None = Field(
        None,
        max_length=300,
        description="Only if the customer wants the visit at another address than their home, or "
        "says the address has changed: what they say about it",
    )
    other_request: str | None = Field(
        None,
        max_length=300,
        description="Something else the customer asks for, such as another appliance, another "
        "service, a refund or a discount: what they ask, in their words",
    )
    question: str | None = Field(
        None, max_length=300, description="A question the customer asks, such as the repair cost"
    )
    question_in_english: str | None = Field(
        None, max_length=300, description="The same question in simple English"
    )


class DecisionType(StrEnum):
    CONFIRM_VISIT = "CONFIRM_VISIT"
    CANCEL_VISIT = "CANCEL_VISIT"
    RESCHEDULE_VISIT = "RESCHEDULE_VISIT"
    ASSIGN_WAITLIST_CUSTOMER = "ASSIGN_WAITLIST_CUSTOMER"
    HUMAN_HANDOFF = "HUMAN_HANDOFF"
    NO_ANSWER_RETRY = "NO_ANSWER_RETRY"
    INVALID_INPUT_RETRY = "INVALID_INPUT_RETRY"
    DO_NOT_CALL = "DO_NOT_CALL"


class AssignedSlot(BaseModel):
    day: date
    slot: SlotCode | None


class Decision(BaseModel):
    decision: DecisionType
    reason: str
    customer_id: str
    visit_id: str
    technician_id: str | None = None
    assigned_slot: AssignedSlot | None = None
    human_handoff_required: bool = False


class Handoff(BaseModel):
    """A case for a person. Saved in human_escalations."""

    category: EscalationReason
    reason: str
    recommended_action: str
    priority: Priority = Priority.NORMAL
