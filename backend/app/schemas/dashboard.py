"""Responses of the read-only dashboard endpoints."""

import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core.enums import (
    ApplianceType,
    CallbackStatus,
    EscalationReason,
    EscalationStatus,
    Priority,
    ReviewAction,
    ReviewStage,
    SlotCode,
    VisitStatus,
)
from app.schemas.calls import TurnOut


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
    # Open cases with the highest priority, such as a danger
    urgent_escalations: int
    # Phone numbers on the do-not-call registry
    do_not_call: int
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
    # True when the number is on the do-not-call registry
    do_not_phone: bool = False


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


class ExecutiveDecisionOut(FromRow):
    """A decision, the appointment it proposes, and what came of the call back."""

    id: uuid.UUID
    action: ReviewAction
    decided_by: str
    notes: str
    proposed_starts_at: datetime | None
    proposed_ends_at: datetime | None
    proposed_address: str | None
    message: str | None
    callback_status: CallbackStatus
    callback_attempts: int
    customer_answer: str | None
    created_at: datetime


class NoteOut(FromRow):
    id: uuid.UUID
    author: str
    note: str
    created_at: datetime


class EscalationOut(FromRow):
    id: uuid.UUID
    reason: EscalationReason
    summary: str
    recommended_action: str | None
    stage: ReviewStage
    customer_request: str | None
    requested_day: date | None
    requested_slots: list[SlotCode] | None
    requested_location: str | None
    decisions: list[ExecutiveDecisionOut]
    notes: list[NoteOut]
    human_call_at: datetime | None
    customer_update: str | None
    priority: Priority
    status: EscalationStatus
    assigned_to: str | None
    created_at: datetime
    customer: CustomerOut
    visit_id: uuid.UUID | None
    visit: VisitOut | None
    call_session_id: uuid.UUID | None
    # None when the case has no call, or MongoDB is down
    conversation_history: list[TurnOut] | None = None
    # True while the customer has not answered the agent's call back
    calling_back: bool = False
    # True when the number is on the do-not-call registry, whatever the reason for the case
    do_not_phone: bool = False
    # The danger the customer was warned about. Fire, smoke and sparks count as electrical.
    danger: Literal["gas", "electrical"] | None = None
