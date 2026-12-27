"""Domain values stored in PostgreSQL.

They are stored as text with CHECK constraints rather than native PostgreSQL enums, so that a
later phase can add a value with a plain constraint change.
"""

from enum import StrEnum


class ApplianceType(StrEnum):
    REFRIGERATOR = "refrigerator"
    WASHING_MACHINE = "washing_machine"
    AIR_CONDITIONER = "air_conditioner"
    MICROWAVE = "microwave"


class VisitStatus(StrEnum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    RESCHEDULE_REQUESTED = "reschedule_requested"
    NEEDS_HUMAN = "needs_human"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class Priority(StrEnum):
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class AllocationStatus(StrEnum):
    """RELEASED rows are kept as history and no longer block the technician's time."""

    BOOKED = "booked"
    RELEASED = "released"


class WaitingStatus(StrEnum):
    WAITING = "waiting"
    SCHEDULED = "scheduled"
    REMOVED = "removed"


class CallChannel(StrEnum):
    SIMULATION = "simulation"
    TELEPHONY = "telephony"


class CallOutcome(StrEnum):
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    RESCHEDULE_REQUESTED = "reschedule_requested"
    INVALID_KEY = "invalid_key"
    NO_ANSWER = "no_answer"
    DO_NOT_CALL = "do_not_call"
    UNCLEAR = "unclear"


class EscalationReason(StrEnum):
    SAFETY_RISK = "safety_risk"
    UNCLEAR_RESPONSE = "unclear_response"
    LOW_CONFIDENCE = "low_confidence"
    SLOT_UNAVAILABLE = "slot_unavailable"
    SCHEDULING_CONFLICT = "scheduling_conflict"
    UNANSWERED_QUESTION = "unanswered_question"
    UNSUPPORTED_REQUEST = "unsupported_request"
    UNREACHABLE = "unreachable"
    CUSTOMER_REQUEST = "customer_request"
    DIFFERENT_TIME = "different_time"
    DIFFERENT_LOCATION = "different_location"


class EscalationStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"


class ReviewStage(StrEnum):
    """Where an executive review case stands. Allowed moves are in app.services.reviews."""

    EXECUTIVE_REVIEW = "executive_review"
    PENDING_CUSTOMER_ACCEPTANCE = "pending_customer_acceptance"
    EXECUTIVE_WILL_CALL = "executive_will_call"
    COMPLETED = "completed"


class ReviewAction(StrEnum):
    """What an executive can decide about a case."""

    ACCEPT = "accept"
    REJECT = "reject"
    CLARIFY = "clarify"
    MOVE = "move"
    KEEP = "keep"
    CANCEL = "cancel"
    HUMAN_CALL = "human_call"


class CallbackStatus(StrEnum):
    """What came of calling the customer back about a decision."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    # The customer answered the executive's question
    ANSWERED = "answered"
    NO_ANSWER = "no_answer"
    OPTED_OUT = "opted_out"
    # The customer accepted, but the time was no longer free
    SLOT_TAKEN = "slot_taken"
    # The executive had already agreed it with the customer
    NOT_NEEDED = "not_needed"


class SlotCode(StrEnum):
    """The four bookable windows in a working day. Times are in app.core.slots."""

    MORNING = "morning"
    LATE_MORNING = "late_morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
