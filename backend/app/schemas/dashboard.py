"""Responses of the read-only dashboard endpoints."""

import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict

from app.core.enums import (
    ApplianceType,
    EscalationReason,
    EscalationStatus,
    Priority,
    SlotCode,
    VisitStatus,
)


class FromRow(BaseModel):
    """Base for responses built directly from a SQLAlchemy row."""

    model_config = ConfigDict(from_attributes=True)


class SlotLoad(BaseModel):
    code: SlotCode
    start: time
    end: time
    booked: int
    free: int


class OverviewOut(BaseModel):
    date: date
    customers: int
    visits: int
    visits_by_status: dict[VisitStatus, int]
    visits_by_appliance: dict[ApplianceType, int]
    technicians: int
    waiting: int
    unresolved_escalations: int
    slots: list[SlotLoad]


class CustomerOut(FromRow):
    id: uuid.UUID
    full_name: str
    phone_number: str
    preferred_language: str
    address_line: str
    landmark: str | None
    city: str
    postal_code: str


class CustomerPage(BaseModel):
    total: int
    items: list[CustomerOut]


class TechnicianOut(FromRow):
    id: uuid.UUID
    employee_code: str
    full_name: str
    skills: list[ApplianceType]
    is_active: bool


class VisitOut(FromRow):
    id: uuid.UUID
    reference: str
    appliance_type: ApplianceType
    appliance_brand: str | None
    issue_description: str | None
    starts_at: datetime
    ends_at: datetime
    status: VisitStatus
    priority: Priority
    customer: CustomerOut


class AllocationOut(FromRow):
    id: uuid.UUID
    technician_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    reason: str | None
    visit: VisitOut


class ScheduleOut(BaseModel):
    date: date
    slots: list[SlotLoad]
    technicians: list[TechnicianOut]
    allocations: list[AllocationOut]


class WaitingListOut(FromRow):
    id: uuid.UUID
    appliance_type: ApplianceType
    appliance_brand: str | None
    issue_description: str | None
    preferred_date: date | None
    preferred_slot: SlotCode | None
    priority: Priority
    joined_at: datetime
    customer: CustomerOut


class EscalationOut(FromRow):
    id: uuid.UUID
    reason: EscalationReason
    summary: str
    priority: Priority
    status: EscalationStatus
    assigned_to: str | None
    created_at: datetime
    customer: CustomerOut
    visit_id: uuid.UUID | None
