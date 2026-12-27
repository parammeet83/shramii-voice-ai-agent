"""What the customer care executive decided about a case, and notes they added."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, SmallInteger, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import CallbackStatus, ReviewAction
from app.models.base import Base, IdMixin, TimestampMixin, text_enum


class ExecutiveDecision(IdMixin, TimestampMixin, Base):
    """One decision, the appointment change it proposes, and the customer's answer to it.

    A proposal changes nothing by itself. The visit changes only when the customer accepts.
    """

    __tablename__ = "executive_decisions"
    __table_args__ = (
        CheckConstraint(
            "(proposed_starts_at IS NULL) = (proposed_ends_at IS NULL)", name="complete_period"
        ),
    )

    escalation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("human_escalations.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[ReviewAction] = mapped_column(text_enum(ReviewAction, "action"))
    decided_by: Mapped[str] = mapped_column(String(120))
    notes: Mapped[str] = mapped_column(Text)
    # The appointment as it would be. Empty when the decision proposes no appointment.
    proposed_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposed_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposed_address: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str | None] = mapped_column(Text)
    callback_status: Mapped[CallbackStatus] = mapped_column(
        text_enum(CallbackStatus, "callback_status")
    )
    callback_attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    customer_answer: Mapped[str | None] = mapped_column(Text)


class EscalationNote(IdMixin, TimestampMixin, Base):
    """A note an executive added to a case, separate from any decision."""

    __tablename__ = "escalation_notes"

    escalation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("human_escalations.id", ondelete="CASCADE"), index=True
    )
    author: Mapped[str] = mapped_column(String(120))
    note: Mapped[str] = mapped_column(Text)
