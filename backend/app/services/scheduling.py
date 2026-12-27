"""Transaction-safe allocation of technicians to visits.

Changes to the schedule take turns, using one PostgreSQL lock held until the transaction ends. The
exclusion constraint on technician_schedules still has the final say, and protects the schedule
from code that does not use this module.

The constraint alone is not enough: PostgreSQL checks it after inserting, so two simultaneous
inserts can wait for each other and fail with a deadlock. Keep transactions that call these
functions short, and never wait for a customer or a language model inside one.

Callers own the transaction: these functions flush but never commit.
"""

import uuid
from datetime import date, datetime

import structlog
from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.enums import AllocationStatus, SlotCode, VisitStatus
from app.core.errors import (
    InvalidPeriodError,
    InvalidStateError,
    NotFoundError,
    SlotUnavailableError,
)
from app.core.slots import SLOTS
from app.models import Technician, TechnicianSchedule, Visit

logger = structlog.get_logger(__name__)

# SQLSTATE that PostgreSQL returns when an exclusion constraint rejects a row
EXCLUSION_VIOLATION = "23P01"

# Any fixed number works, as long as nothing else in this database uses it
_SCHEDULE_LOCK_KEY = 7_426_001

_CLOSED_STATUSES = frozenset({VisitStatus.CANCELLED, VisitStatus.COMPLETED})


def allocate_visit(
    session: Session,
    visit_id: uuid.UUID,
    starts_at: datetime,
    ends_at: datetime,
    *,
    technician_id: uuid.UUID | None = None,
    reason: str | None = None,
) -> TechnicianSchedule:
    """Book a technician for a visit, moving the visit if it already has a booking.

    Tries the given technician, or every suitable technician from least to most busy. If nobody is
    free, raises SlotUnavailableError and leaves the visit's existing booking as it was.
    """
    if starts_at.tzinfo is None or ends_at.tzinfo is None:
        raise InvalidPeriodError("The start and end need a time zone")
    if ends_at <= starts_at:
        raise InvalidPeriodError("The end must be after the start")

    _wait_for_turn(session)
    visit = _lock_visit(session, visit_id)
    if visit.status in _CLOSED_STATUSES:
        raise InvalidStateError(f"Visit {visit.reference} is {visit.status} and cannot be booked")

    # Everything in this savepoint is undone together if no technician can be booked.
    with session.begin_nested():
        _release_booking(session, visit.id)
        for candidate_id in _candidates(session, visit, starts_at, ends_at, technician_id):
            allocation = TechnicianSchedule(
                technician_id=candidate_id,
                visit_id=visit.id,
                starts_at=starts_at,
                ends_at=ends_at,
                reason=reason,
            )
            if _try_insert(session, allocation):
                visit.starts_at = starts_at
                visit.ends_at = ends_at
                session.flush()
                logger.info(
                    "visit_allocated",
                    visit=visit.reference,
                    technician_id=str(candidate_id),
                    starts_at=starts_at.isoformat(),
                )
                return allocation
        raise SlotUnavailableError(
            f"No suitable technician is free from {starts_at:%d %b %H:%M} to {ends_at:%H:%M}"
        )


def release_visit(session: Session, visit_id: uuid.UUID) -> bool:
    """Free the technician's time held by a visit. Returns False if nothing was booked."""
    _wait_for_turn(session)
    visit = _lock_visit(session, visit_id)
    released = _release_booking(session, visit.id)
    if released:
        logger.info("visit_released", visit=visit.reference)
    return released


def get_booking(session: Session, visit_id: uuid.UUID) -> TechnicianSchedule | None:
    """The visit's active booking, if it has one."""
    return session.scalars(
        select(TechnicianSchedule).where(
            TechnicianSchedule.visit_id == visit_id,
            TechnicianSchedule.status == AllocationStatus.BOOKED,
        )
    ).one_or_none()


def last_released(session: Session, visit_id: uuid.UUID) -> TechnicianSchedule | None:
    """The booking this visit gave up most recently."""
    return session.scalars(
        select(TechnicianSchedule)
        .where(
            TechnicianSchedule.visit_id == visit_id,
            TechnicianSchedule.status == AllocationStatus.RELEASED,
        )
        .order_by(TechnicianSchedule.released_at.desc())
        .limit(1)
    ).one_or_none()


def free_slots(session: Session, visit: Visit, day: date) -> list[SlotCode]:
    """Slots in which a technician who can repair this appliance is free."""
    tz = get_settings().tz
    return [
        code for code, slot in SLOTS.items() if _candidates(session, visit, *slot.on(day, tz), None)
    ]


def _wait_for_turn(session: Session) -> None:
    session.execute(select(func.pg_advisory_xact_lock(_SCHEDULE_LOCK_KEY)))


def _lock_visit(session: Session, visit_id: uuid.UUID) -> Visit:
    """Read the latest visit and lock it against changes made outside this module."""
    visit = session.scalars(
        select(Visit)
        .where(Visit.id == visit_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if visit is None:
        raise NotFoundError(f"Visit {visit_id} does not exist")
    return visit


def _release_booking(session: Session, visit_id: uuid.UUID) -> bool:
    released_id = session.scalar(
        update(TechnicianSchedule)
        .where(
            TechnicianSchedule.visit_id == visit_id,
            TechnicianSchedule.status == AllocationStatus.BOOKED,
        )
        .values(status=AllocationStatus.RELEASED, released_at=func.now())
        .returning(TechnicianSchedule.id)
    )
    return released_id is not None


def _candidates(
    session: Session,
    visit: Visit,
    starts_at: datetime,
    ends_at: datetime,
    technician_id: uuid.UUID | None,
) -> list[uuid.UUID]:
    """Active technicians who can repair the appliance and look free, least busy first."""
    booked = TechnicianSchedule.status == AllocationStatus.BOOKED
    overlapping = exists().where(
        TechnicianSchedule.technician_id == Technician.id,
        booked,
        TechnicianSchedule.starts_at < ends_at,
        TechnicianSchedule.ends_at > starts_at,
    )
    nearby_bookings = (
        select(func.count())
        .where(
            TechnicianSchedule.technician_id == Technician.id,
            booked,
            func.abs(func.extract("epoch", TechnicianSchedule.starts_at - starts_at)) < 12 * 3600,
        )
        .scalar_subquery()
    )
    query = (
        select(Technician.id)
        .where(
            Technician.is_active,
            Technician.skills.contains([visit.appliance_type.value]),
            ~overlapping,
        )
        .order_by(nearby_bookings, Technician.employee_code)
    )
    if technician_id is not None:
        query = query.where(Technician.id == technician_id)
    return list(session.scalars(query))


def _try_insert(session: Session, allocation: TechnicianSchedule) -> bool:
    """Insert the allocation. Returns False if the constraint finds the time already taken."""
    try:
        with session.begin_nested():
            session.add(allocation)
            session.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) != EXCLUSION_VIOLATION:
            raise
        logger.info("allocation_conflict", technician_id=str(allocation.technician_id))
        return False
    return True
