"""Call results, human handoffs and the do-not-call registry.

call_session_id identifies one phone call. MongoDB documents carry the same id, so a row here can
be matched with its transcript.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import (
    CallChannel,
    CallOutcome,
    EscalationReason,
    EscalationStatus,
    Priority,
    ReviewStage,
)
from app.models.base import E164_PATTERN, Base, IdMixin, TimestampMixin, text_enum
from app.models.people import Customer
from app.models.reviews import EscalationNote, ExecutiveDecision
from app.models.scheduling import Visit


class CallResponse(IdMixin, Base):
    """One customer response within a call. Append-only, so there is no updated_at.

    A call can have several: a customer may press 1 and then say they will not be home.
    """

    __tablename__ = "call_responses"
    __table_args__ = (
        UniqueConstraint("call_session_id", "sequence"),
        CheckConstraint("sequence > 0", name="positive_sequence"),
        CheckConstraint("key_pressed ~ '^[0-9*#]$'", name="valid_key"),
        CheckConstraint(
            "outcome <> 'no_answer' OR (key_pressed IS NULL AND reply_text IS NULL)",
            name="no_answer_is_empty",
        ),
        Index("ix_call_responses_visit_id_responded_at", "visit_id", "responded_at"),
    )

    visit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("visits.id", ondelete="CASCADE"))
    call_session_id: Mapped[uuid.UUID]
    sequence: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    channel: Mapped[CallChannel] = mapped_column(
        text_enum(CallChannel, "channel"), server_default=CallChannel.SIMULATION.value
    )
    outcome: Mapped[CallOutcome] = mapped_column(text_enum(CallOutcome, "outcome"), index=True)
    key_pressed: Mapped[str | None] = mapped_column(String(1))
    reply_text: Mapped[str | None] = mapped_column(Text)
    responded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    visit: Mapped[Visit] = relationship()


class HumanEscalation(IdMixin, TimestampMixin, Base):
    """A case an agent handed to a human operator."""

    __tablename__ = "human_escalations"
    __table_args__ = (
        CheckConstraint(
            "(status = 'resolved') = (resolved_at IS NOT NULL)", name="resolved_at_set"
        ),
        CheckConstraint(
            "(stage = 'completed') = (status = 'resolved')", name="stage_matches_status"
        ),
        Index(
            "ix_human_escalations_unresolved",
            "created_at",
            postgresql_where=text("status <> 'resolved'"),
        ),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    # NULL when the case is about a waiting-list customer who has no visit yet
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("visits.id", ondelete="CASCADE"), index=True
    )
    call_session_id: Mapped[uuid.UUID | None]
    reason: Mapped[EscalationReason] = mapped_column(text_enum(EscalationReason, "reason"))
    summary: Mapped[str] = mapped_column(Text)
    recommended_action: Mapped[str | None] = mapped_column(Text)
    # What the customer said, word for word, and what they asked for
    customer_request: Mapped[str | None] = mapped_column(Text)
    requested_day: Mapped[date | None]
    requested_slots: Mapped[list[str] | None] = mapped_column(ARRAY(String(32)))
    requested_location: Mapped[str | None] = mapped_column(Text)
    stage: Mapped[ReviewStage] = mapped_column(
        text_enum(ReviewStage, "stage"), server_default=ReviewStage.EXECUTIVE_REVIEW.value
    )
    # Set when a person will phone the customer
    human_call_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What came of the last call back
    customer_update: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[Priority] = mapped_column(
        text_enum(Priority, "priority"), server_default=Priority.NORMAL.value
    )
    status: Mapped[EscalationStatus] = mapped_column(
        text_enum(EscalationStatus, "status"), server_default=EscalationStatus.OPEN.value
    )
    assigned_to: Mapped[str | None] = mapped_column(String(120))
    resolution_notes: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer] = relationship()
    visit: Mapped[Visit | None] = relationship()
    decisions: Mapped[list[ExecutiveDecision]] = relationship(
        order_by=ExecutiveDecision.created_at, passive_deletes=True
    )
    notes: Mapped[list[EscalationNote]] = relationship(
        order_by=EscalationNote.created_at, passive_deletes=True
    )


class DoNotCallEntry(IdMixin, Base):
    """A phone number that must never be called again.

    Keyed by number, not customer: the opt-out survives if the customer record is deleted.
    """

    __tablename__ = "do_not_call_registry"
    __table_args__ = (CheckConstraint(f"phone_number ~ '{E164_PATTERN}'", name="phone_e164"),)

    phone_number: Mapped[str] = mapped_column(String(16), unique=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), index=True
    )
    reason: Mapped[str | None] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
