"""Read-only queries behind the dashboard."""

from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy import Case, case, func, select
from sqlalchemy.orm import InstrumentedAttribute, Session, joinedload, selectinload
from sqlalchemy.sql.base import ExecutableOption

from app.core.enums import (
    AllocationStatus,
    EscalationStatus,
    Priority,
    VisitStatus,
    WaitingStatus,
)
from app.core.slots import SLOTS, day_bounds
from app.models import (
    Customer,
    DoNotCallEntry,
    HumanEscalation,
    Technician,
    TechnicianSchedule,
    Visit,
    WaitingListEntry,
)
from app.schemas.dashboard import OverviewOut, SlotLoad


def get_overview(session: Session, day: date, tz: ZoneInfo) -> OverviewOut:
    start, end = day_bounds(day, tz)
    on_day = (Visit.starts_at >= start, Visit.starts_at < end)

    by_status = {
        key: count
        for key, count in session.execute(
            select(Visit.status, func.count()).where(*on_day).group_by(Visit.status)
        )
    }
    by_appliance = {
        key: count
        for key, count in session.execute(
            select(Visit.appliance_type, func.count())
            .where(*on_day, Visit.status != VisitStatus.CANCELLED)
            .group_by(Visit.appliance_type)
            .order_by(func.count().desc(), Visit.appliance_type)
        )
    }
    return OverviewOut(
        date=day,
        customers=session.scalar(select(func.count()).select_from(Customer)) or 0,
        visits=sum(by_status.values()),
        visits_by_status=by_status,
        visits_by_appliance=by_appliance,
        technicians=session.scalar(select(func.count()).where(Technician.is_active)) or 0,
        waiting=session.scalar(
            select(func.count()).where(WaitingListEntry.status == WaitingStatus.WAITING)
        )
        or 0,
        unresolved_escalations=session.scalar(
            select(func.count()).where(HumanEscalation.status != EscalationStatus.RESOLVED)
        )
        or 0,
        urgent_escalations=session.scalar(
            select(func.count()).where(
                HumanEscalation.status != EscalationStatus.RESOLVED,
                HumanEscalation.priority == Priority.URGENT,
            )
        )
        or 0,
        do_not_call=session.scalar(select(func.count()).select_from(DoNotCallEntry)) or 0,
        slots=get_slot_loads(session, day, tz),
    )


def get_slot_loads(session: Session, day: date, tz: ZoneInfo) -> list[SlotLoad]:
    """Count technicians booked and free in each slot.

    A booking counts in every slot it overlaps. A technician who is no longer active can still
    have bookings, but is never counted as free.
    """
    active = set(session.scalars(select(Technician.id).where(Technician.is_active)))
    bookings = _bookings_on(session, day, tz)
    loads = []
    for slot in SLOTS.values():
        start, end = slot.on(day, tz)
        busy = {b.technician_id for b in bookings if b.starts_at < end and b.ends_at > start}
        loads.append(
            SlotLoad(
                code=slot.code,
                start=slot.start,
                end=slot.end,
                booked=len(busy),
                free=len(active - busy),
            )
        )
    return loads


def list_customers(session: Session, limit: int, offset: int) -> tuple[int, list[Customer]]:
    total = session.scalar(select(func.count()).select_from(Customer)) or 0
    rows = session.scalars(
        select(Customer).order_by(Customer.full_name, Customer.id).limit(limit).offset(offset)
    )
    return total, list(rows)


def list_technicians(session: Session) -> list[Technician]:
    return list(session.scalars(select(Technician).order_by(Technician.employee_code)))


def list_allocations(session: Session, day: date, tz: ZoneInfo) -> list[TechnicianSchedule]:
    return _bookings_on(
        session, day, tz, joinedload(TechnicianSchedule.visit).joinedload(Visit.customer)
    )


def list_visits(session: Session, day: date, tz: ZoneInfo) -> list[Visit]:
    start, end = day_bounds(day, tz)
    return list(
        session.scalars(
            select(Visit)
            .where(Visit.starts_at >= start, Visit.starts_at < end)
            .options(joinedload(Visit.customer))
            .order_by(Visit.starts_at, Visit.reference)
        )
    )


def list_waiting(session: Session) -> list[WaitingListEntry]:
    """Customers still waiting: urgent first, then whoever has waited longest."""
    return list(
        session.scalars(
            select(WaitingListEntry)
            .where(WaitingListEntry.status == WaitingStatus.WAITING)
            .options(joinedload(WaitingListEntry.customer))
            .order_by(most_urgent_first(WaitingListEntry.priority), WaitingListEntry.joined_at)
        )
    )


def list_escalations(session: Session, *, resolved: bool, limit: int) -> list[HumanEscalation]:
    """Open cases by urgency and age, or settled cases with the latest first."""
    query = select(HumanEscalation).options(
        joinedload(HumanEscalation.customer),
        joinedload(HumanEscalation.visit).joinedload(Visit.customer),
        selectinload(HumanEscalation.decisions),
        selectinload(HumanEscalation.notes),
    )
    if resolved:
        query = query.where(HumanEscalation.status == EscalationStatus.RESOLVED).order_by(
            HumanEscalation.resolved_at.desc()
        )
    else:
        query = query.where(HumanEscalation.status != EscalationStatus.RESOLVED).order_by(
            most_urgent_first(HumanEscalation.priority), HumanEscalation.created_at
        )
    return list(session.scalars(query.limit(limit)))


def most_urgent_first(column: InstrumentedAttribute[Priority]) -> Case[int]:
    return case({Priority.URGENT: 0, Priority.HIGH: 1}, value=column, else_=2)


def _bookings_on(
    session: Session, day: date, tz: ZoneInfo, *options: ExecutableOption
) -> list[TechnicianSchedule]:
    start, end = day_bounds(day, tz)
    return list(
        session.scalars(
            select(TechnicianSchedule)
            .where(
                TechnicianSchedule.status == AllocationStatus.BOOKED,
                TechnicianSchedule.starts_at >= start,
                TechnicianSchedule.starts_at < end,
            )
            .options(*options)
            .order_by(TechnicianSchedule.starts_at)
        )
    )
