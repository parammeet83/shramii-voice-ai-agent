"""Visits, technician allocations and the waiting list."""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import (
    AllocationStatus,
    ApplianceType,
    Priority,
    SlotCode,
    VisitStatus,
    WaitingStatus,
)
from app.models.base import Base, IdMixin, TimestampMixin, text_enum
from app.models.people import Customer, Technician


class Visit(IdMixin, TimestampMixin, Base):
    """A repair appointment. Who attends is recorded in technician_schedules, not here."""

    __tablename__ = "visits"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="valid_period"),
        Index("ix_visits_status_starts_at", "status", "starts_at"),
    )

    reference: Mapped[str] = mapped_column(String(20), unique=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    appliance_type: Mapped[ApplianceType] = mapped_column(
        text_enum(ApplianceType, "appliance_type")
    )
    appliance_brand: Mapped[str | None] = mapped_column(String(60))
    issue_description: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[VisitStatus] = mapped_column(
        text_enum(VisitStatus, "status"), server_default=VisitStatus.SCHEDULED.value
    )
    priority: Mapped[Priority] = mapped_column(
        text_enum(Priority, "priority"), server_default=Priority.NORMAL.value
    )

    customer: Mapped[Customer] = relationship()


class TechnicianSchedule(IdMixin, TimestampMixin, Base):
    """One block of a technician's time, held for one visit.

    PostgreSQL itself rejects two booked rows for one technician whose times overlap.
    """

    __tablename__ = "technician_schedules"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="valid_period"),
        CheckConstraint(
            "(status = 'released') = (released_at IS NOT NULL)", name="released_at_set"
        ),
        ExcludeConstraint(
            ("technician_id", "="),
            (text("tstzrange(starts_at, ends_at, '[)')"), "&&"),
            where=text("status = 'booked'"),
            using="gist",
            name="ex_technician_schedules_no_overlap",
        ),
        Index(
            "uq_technician_schedules_booked_visit",
            "visit_id",
            unique=True,
            postgresql_where=text("status = 'booked'"),
        ),
        Index("ix_technician_schedules_technician_id_starts_at", "technician_id", "starts_at"),
    )

    technician_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("technicians.id", ondelete="RESTRICT")
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("visits.id", ondelete="CASCADE"), index=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[AllocationStatus] = mapped_column(
        text_enum(AllocationStatus, "status"), server_default=AllocationStatus.BOOKED.value
    )
    # One-line explanation of why this technician got this visit
    reason: Mapped[str | None] = mapped_column(Text)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    technician: Mapped[Technician] = relationship()
    visit: Mapped[Visit] = relationship()


class WaitingListEntry(IdMixin, TimestampMixin, Base):
    """A customer waiting for a slot to open up."""

    __tablename__ = "waiting_list"
    __table_args__ = (
        CheckConstraint(
            "(status = 'scheduled') = (promoted_visit_id IS NOT NULL)", name="promoted_visit_set"
        ),
        Index(
            "uq_waiting_list_waiting_customer",
            "customer_id",
            unique=True,
            postgresql_where=text("status = 'waiting'"),
        ),
        Index("ix_waiting_list_status_joined_at", "status", "joined_at"),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    appliance_type: Mapped[ApplianceType] = mapped_column(
        text_enum(ApplianceType, "appliance_type")
    )
    appliance_brand: Mapped[str | None] = mapped_column(String(60))
    issue_description: Mapped[str | None] = mapped_column(Text)
    preferred_date: Mapped[date | None]
    # NULL means any slot suits the customer
    preferred_slot: Mapped[SlotCode | None] = mapped_column(text_enum(SlotCode, "preferred_slot"))
    priority: Mapped[Priority] = mapped_column(
        text_enum(Priority, "priority"), server_default=Priority.NORMAL.value
    )
    status: Mapped[WaitingStatus] = mapped_column(
        text_enum(WaitingStatus, "status"), server_default=WaitingStatus.WAITING.value
    )
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    promoted_visit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("visits.id", ondelete="RESTRICT"), unique=True
    )

    customer: Mapped[Customer] = relationship()
