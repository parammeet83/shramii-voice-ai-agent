"""Requests and responses of the call, agent and conversation endpoints."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.agents.types import DecisionType, ExtractedDetails, Handoff, Method
from app.core.enums import ReviewAction, SlotCode

CallStatus = Literal[
    "in_progress", "no_answer", "not_called", "waiting_for_human", "calling_back", "completed"
]


class _TextIn(BaseModel):
    """Input typed by a person."""

    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def _can_be_stored(cls, value: Any) -> Any:
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("the text contains a character that cannot be stored")
        return value


class ReplyIn(_TextIn):
    """What the customer does next in a simulated call."""

    type: Literal["key", "text", "no_answer", "hang_up"]
    value: str | None = Field(None, max_length=1000)

    @model_validator(mode="after")
    def _value_fits_type(self) -> Self:
        if self.type == "key" and (self.value is None or self.value not in tuple("0123456789*#")):
            raise ValueError("a key is one of 0-9, * and #")
        if self.type == "text" and not self.value:
            raise ValueError("text cannot be empty")
        if self.type in ("no_answer", "hang_up") and self.value is not None:
            raise ValueError(f"{self.type} takes no value")
        return self


class SimulateCallIn(BaseModel):
    visit_id: uuid.UUID
    # Play a whole call at once. Without it, the call waits for /respond.
    responses: Annotated[list[ReplyIn], Field(max_length=20)] = []


class ProcessIn(_TextIn):
    """One message to analyse. Nothing is saved or changed."""

    visit_id: uuid.UUID
    customer_choice: Literal["confirm", "cancel", "reschedule"] = "confirm"
    message: str = Field(min_length=1, max_length=1000)


class ProcessOut(BaseModel):
    extracted_details: ExtractedDetails
    method: Method
    decision: DecisionType
    reason: str
    handoff: Handoff | None
    # Set when more must be asked before the decision would be made
    next_question: Literal["all", "problem", "landmark", "time"] | None
    errors: list[str]


class OperatorDecisionIn(_TextIn):
    """What a person decides about an escalated case."""

    # accept: offer the customer what they asked for. reject: keep the booked appointment.
    # clarify: ask the customer a question. human_call: the executive will phone, and the agent
    # announces it. move, keep and cancel propose exactly that.
    action: ReviewAction
    # True when the executive already spoke with the customer. Otherwise the agent calls back, and
    # the visit changes only if the customer accepts.
    agreed: bool = False
    slot: SlotCode | None = None
    # Defaults to tomorrow
    day: date | None = None
    call_at: datetime | None = None
    # A new address for the visit
    address: str | None = Field(None, max_length=300)
    # Something the agent should tell the customer, in the executive's own words
    message: str | None = Field(None, max_length=500)
    operator: str = Field(min_length=1, max_length=120)
    notes: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def _fits_together(self) -> Self:
        if self.action is ReviewAction.HUMAN_CALL and self.call_at is None:
            raise ValueError("give the time at which you will phone the customer")
        if self.action is ReviewAction.CLARIFY and not self.message:
            raise ValueError("write the question for the customer")
        if self.agreed and self.action in (ReviewAction.HUMAN_CALL, ReviewAction.CLARIFY):
            raise ValueError("this decision needs a call to the customer")
        if self.action is ReviewAction.MOVE and self.slot is None:
            raise ValueError("choose a slot to move the visit to")
        return self


class NoteIn(_TextIn):
    operator: str = Field(min_length=1, max_length=120)
    note: str = Field(min_length=1, max_length=2000)


class TurnOut(BaseModel):
    speaker: Literal["agent", "customer", "system"]
    text: str
    at: datetime


class AgentErrorOut(BaseModel):
    step: str
    message: str
    at: datetime


class CallOut(BaseModel):
    call_id: uuid.UUID
    visit_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    call_status: CallStatus
    # What the customer can do now: press a key or speak, or only speak
    # or accept what the executive decided
    expects: Literal["key", "reply", "callback", "callback_reply"] | None
    customer_choice: str | None
    conversation_language: str
    conversation_history: list[TurnOut]
    # None until the detail agent has read a reply
    extracted_details: ExtractedDetails | None
    urgency_level: str
    decisions: list[dict[str, Any]]
    human_handoff_required: bool
    handoff_reason: str | None
    escalation_id: uuid.UUID | None
    technician_id: uuid.UUID | None
    scheduled_slot: dict[str, Any] | None
    errors: list[AgentErrorOut]


class StepOut(BaseModel):
    number: int
    step: str
    agent: str
    at: datetime


class RunOut(CallOut):
    """A call with the graph steps that ran, in order."""

    steps: list[StepOut]
    # The step the graph is paused at
    paused_at: str | None


class AgentInfo(BaseModel):
    name: str
    uses_language_model: bool
    steps: list[str]


class AgentStatusOut(BaseModel):
    mode: Literal["language_model", "deterministic_fallback"]
    provider: str | None
    model: str | None
    # Why the fallback is used, or why the model cannot be asked now
    note: str | None
    # Requests to the model in the last 24 hours, and how many are allowed
    requests_used: int
    requests_allowed: int
    tracing: bool
    agents: list[AgentInfo]
    calls_by_status: dict[str, int]


class ConversationOut(BaseModel):
    call_id: uuid.UUID
    visit_reference: str | None
    customer_name: str | None
    status: CallStatus
    customer_choice: str | None
    turns: list[TurnOut]
    extracted_details: dict[str, Any] | None
    extraction_method: str | None
    created_at: datetime


class AgentDecisionOut(BaseModel):
    id: str
    call_id: uuid.UUID
    visit_reference: str | None
    customer_name: str | None
    agent: Literal["calling", "detail", "decision"]
    decision: str
    reason: str
    method: str | None
    sent_to_human: bool
    created_at: datetime
