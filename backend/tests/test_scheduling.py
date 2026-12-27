"""Double-booking protection, in the database and in the allocation service."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.enums import AllocationStatus, ApplianceType, SlotCode, VisitStatus
from app.core.errors import InvalidPeriodError, InvalidStateError, SlotUnavailableError
from app.core.slots import SLOTS
from app.database.postgres import get_session_factory
from app.models import Customer, Technician, TechnicianSchedule, Visit
from app.services.scheduling import allocate_visit, release_visit

TZ = ZoneInfo("Asia/Kolkata")
DAY = date(2030, 1, 15)
MORNING = SLOTS[SlotCode.MORNING].on(DAY, TZ)
EVENING = SLOTS[SlotCode.EVENING].on(DAY, TZ)


def add_technician(session: Session, code: str, *skills: ApplianceType) -> Technician:
    technician = Technician(
        employee_code=code,
        full_name=f"Technician {code}",
        phone_number=f"+91090000{len(code):02d}{ord(code[-1]):03d}",
        skills=[skill.value for skill in skills or (ApplianceType.MICROWAVE,)],
    )
    session.add(technician)
    session.commit()
    return technician


def add_visit(session: Session, period: tuple[datetime, datetime] = MORNING) -> Visit:
    number = (session.scalar(select(func.count()).select_from(Visit)) or 0) + 1
    customer = Customer(
        full_name=f"Customer {number}",
        phone_number=f"+91080000{number:05d}",
        address_line="1 Sample Road",
        city="Pune",
        postal_code="411001",
    )
    session.add(customer)
    session.flush()
    visit = Visit(
        reference=f"V-{number}",
        customer_id=customer.id,
        appliance_type=ApplianceType.MICROWAVE,
        starts_at=period[0],
        ends_at=period[1],
    )
    session.add(visit)
    session.commit()
    return visit


def booking(
    technician: Technician, visit: Visit, start: datetime, end: datetime
) -> TechnicianSchedule:
    return TechnicianSchedule(
        technician_id=technician.id, visit_id=visit.id, starts_at=start, ends_at=end
    )


def booked_count(session: Session) -> int:
    return (
        session.scalar(
            select(func.count()).where(TechnicianSchedule.status == AllocationStatus.BOOKED)
        )
        or 0
    )


@pytest.mark.parametrize("shift_minutes", [0, 60, -60], ids=["same", "later", "earlier"])
def test_database_rejects_overlapping_bookings(session: Session, shift_minutes: int) -> None:
    technician = add_technician(session, "A")
    first, second = add_visit(session), add_visit(session)
    session.add(booking(technician, first, *MORNING))
    session.commit()

    shift = timedelta(minutes=shift_minutes)
    session.add(booking(technician, second, MORNING[0] + shift, MORNING[1] + shift))
    with pytest.raises(IntegrityError, match="ex_technician_schedules_no_overlap"):
        session.commit()


def test_database_allows_back_to_back_bookings(session: Session) -> None:
    technician = add_technician(session, "A")
    first, second = add_visit(session), add_visit(session)
    session.add(booking(technician, first, *MORNING))
    session.add(booking(technician, second, MORNING[1], MORNING[1] + timedelta(hours=2)))
    session.commit()
    assert booked_count(session) == 2


def test_database_allows_one_active_booking_per_visit(session: Session) -> None:
    visit = add_visit(session)
    session.add(booking(add_technician(session, "A"), visit, *MORNING))
    session.add(booking(add_technician(session, "B"), visit, *MORNING))
    with pytest.raises(IntegrityError, match="uq_technician_schedules_booked_visit"):
        session.commit()


def test_simultaneous_requests_fill_each_technician_once(session: Session) -> None:
    """Eight threads ask for the same slot at once. Two technicians means two bookings."""
    add_technician(session, "A")
    add_technician(session, "B")
    visit_ids = [add_visit(session).id for _ in range(8)]
    barrier = Barrier(len(visit_ids))

    def attempt(visit_id: uuid.UUID) -> bool:
        barrier.wait()
        try:
            with get_session_factory().begin() as own_session:
                allocate_visit(own_session, visit_id, *MORNING)
        except SlotUnavailableError:
            return False
        return True

    with ThreadPoolExecutor(len(visit_ids)) as pool:
        for _ in range(20):
            results = list(pool.map(attempt, visit_ids))
            assert sum(results) == 2
            assert booked_count(session) == 2
            session.execute(delete(TechnicianSchedule))
            session.commit()


def test_schedule_changes_take_turns(session: Session) -> None:
    """A second change waits for the first, even for another slot, so inserts cannot deadlock."""
    add_technician(session, "A")
    first, second = add_visit(session), add_visit(session)
    with get_session_factory()() as other:
        allocate_visit(other, first.id, *MORNING)

        session.execute(text("SET LOCAL lock_timeout = '200ms'"))
        with pytest.raises(OperationalError, match="lock timeout"):
            allocate_visit(session, second.id, *EVENING)
        session.rollback()

        other.commit()
    allocate_visit(session, second.id, *EVENING)
    session.commit()
    assert booked_count(session) == 2


def test_only_technicians_with_the_skill_are_used(session: Session) -> None:
    add_technician(session, "A", ApplianceType.REFRIGERATOR)
    visit = add_visit(session)
    with pytest.raises(SlotUnavailableError):
        allocate_visit(session, visit.id, *MORNING)


def test_least_busy_technician_is_chosen(session: Session) -> None:
    busy, idle = add_technician(session, "A"), add_technician(session, "B")
    allocate_visit(session, add_visit(session).id, *EVENING, technician_id=busy.id)
    allocation = allocate_visit(session, add_visit(session).id, *MORNING)
    assert allocation.technician_id == idle.id


def test_moving_a_visit_frees_its_old_slot(session: Session) -> None:
    add_technician(session, "A")
    first, second = add_visit(session), add_visit(session)
    allocate_visit(session, first.id, *MORNING)
    allocate_visit(session, first.id, *EVENING)
    allocate_visit(session, second.id, *MORNING)
    session.commit()

    assert (first.starts_at, first.ends_at) == EVENING
    assert booked_count(session) == 2


def test_failed_move_keeps_the_original_booking(session: Session) -> None:
    add_technician(session, "A")
    first, second = add_visit(session), add_visit(session, EVENING)
    kept = allocate_visit(session, first.id, *MORNING)
    allocate_visit(session, second.id, *EVENING)
    session.commit()

    with pytest.raises(SlotUnavailableError):
        allocate_visit(session, first.id, *EVENING)
    session.commit()

    session.refresh(kept)
    session.refresh(first)
    assert kept.status == AllocationStatus.BOOKED
    assert (first.starts_at, first.ends_at) == MORNING


def test_released_slot_can_be_booked_again(session: Session) -> None:
    add_technician(session, "A")
    first, second = add_visit(session), add_visit(session)
    allocate_visit(session, first.id, *MORNING)
    assert release_visit(session, first.id) is True
    assert release_visit(session, first.id) is False
    allocate_visit(session, second.id, *MORNING)
    session.commit()
    assert booked_count(session) == 1


def test_cancelled_visit_cannot_be_booked(session: Session) -> None:
    add_technician(session, "A")
    visit = add_visit(session)
    visit.status = VisitStatus.CANCELLED
    session.commit()
    with pytest.raises(InvalidStateError):
        allocate_visit(session, visit.id, *MORNING)


@pytest.mark.parametrize(
    "period",
    [
        (MORNING[1], MORNING[0]),
        (MORNING[0], MORNING[0]),
        (MORNING[0].replace(tzinfo=None), MORNING[1].replace(tzinfo=None)),
    ],
    ids=["reversed", "empty", "no time zone"],
)
def test_invalid_period_is_refused(session: Session, period: tuple[datetime, datetime]) -> None:
    add_technician(session, "A")
    with pytest.raises(InvalidPeriodError):
        allocate_visit(session, add_visit(session).id, *period)
