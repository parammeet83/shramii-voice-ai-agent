"""The typed state shared by all three agents. LangGraph saves it after every step.

Values are plain JSON types, so a paused call can be loaded again after a restart.
"""

from datetime import date
from operator import add
from typing import Annotated, Any, Literal, TypedDict

from app.core.config import get_settings
from app.core.slots import tomorrow


class Turn(TypedDict):
    speaker: Literal["agent", "customer", "system"]
    text: str
    at: str


class Period(TypedDict):
    starts_at: str
    ends_at: str


class AgentError(TypedDict):
    step: str
    message: str
    at: str


class CallState(TypedDict, total=False):
    # Fixed when the call starts
    call_session_id: str
    customer_id: str
    visit_id: str
    customer_name: str
    phone_number: str
    # The day the call is about. It stays the same when a call is still open after midnight.
    service_day: str

    # The conversation
    call_status: Literal[
        "in_progress", "no_answer", "not_called", "waiting_for_human", "calling_back", "completed"
    ]
    conversation_language: Literal["en", "hi"]
    # New turns are added to the end
    conversation_history: Annotated[list[Turn], add]
    # What the customer just did: {"type": "key" | "text" | "no_answer" | "hang_up", "value": ...}
    last_input: dict[str, str]
    # Number of responses saved, used as their order in call_responses
    responses: int
    invalid_attempts: int

    # What the customer wants. A later explicit statement replaces an earlier one.
    customer_choice: Literal["confirm", "cancel", "reschedule"] | None
    intent: str | None

    # Details. The first three repeat values inside extracted_details, which holds all of them.
    appliance_problem: str | None
    address_landmark: str | None
    preferred_time_slot: str | None
    extracted_details: dict[str, Any]
    urgency_level: Literal["normal", "high", "urgent"]
    asking: Literal["all", "problem", "landmark", "time"]
    times_asked: dict[str, int]
    possible_slots: list[str]
    # Slots the agent named in its last question, so that "yes" can be understood
    offered_slots: list[str]
    time_is_vague: bool
    requested_day: str | None
    safety_risk: bool
    questions: list[str]
    # Set when the customer wants the visit at another address
    new_location: str | None
    # Set when the customer asks for something this service does not arrange
    other_request: str | None
    # Why a reply could not be read safely. The executive then reads the customer's own words.
    model_failure: str | None
    # The customer gives up this appointment and wants another, which only the executive arranges
    cancels_and_rearranges: bool
    # The customer clearly does not want the repair any more
    refuses_service: bool
    # A question that answer_question still has to look up: the customer's words, and in English
    pending_question: dict[str, str | None] | None
    # The latest answer from the FAQ or price list
    rag_answer: str | None

    # Decisions
    decision: dict[str, Any]
    decision_reason: str
    decisions: Annotated[list[dict[str, Any]], add]
    technician_id: str | None
    scheduled_slot: dict[str, Any] | None
    freed: Period | None

    # Human handoff
    human_handoff_required: bool
    handoff_reason: str | None
    handoff: dict[str, Any] | None
    escalation_id: str | None
    operator_input: dict[str, Any]
    operator_error: str | None
    callbacks: int
    callback_attempts: int
    callback_result: str

    errors: Annotated[list[AgentError], add]


def service_day(state: CallState) -> date:
    """The day of the visit the agent called about, which it names "tomorrow"."""
    if day := state.get("service_day"):
        return date.fromisoformat(day)
    return tomorrow(get_settings().tz)
