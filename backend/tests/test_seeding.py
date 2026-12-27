"""The demo data: exact counts, and no duplicates however often it runs."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import VisitStatus
from app.models import (
    Base,
    Customer,
    Technician,
    TechnicianSchedule,
    Visit,
    WaitingListEntry,
)
from app.services.seeding import clear_demo_activity, seed

TZ = ZoneInfo("Asia/Kolkata")
DAY = date(2030, 1, 15)
EXPECTED = {
    Customer: 14,
    Technician: 3,
    Visit: 10,
    TechnicianSchedule: 10,
    WaitingListEntry: 4,
}


def counts(session: Session) -> dict[type[Base], int]:
    return {
        model: session.scalar(select(func.count()).select_from(model)) or 0 for model in EXPECTED
    }


def test_seed_creates_the_exact_demo_data(session: Session) -> None:
    result = seed(session, DAY, TZ)
    session.commit()
    assert result.added == 14 + 3 + 10 + 4
    assert counts(session) == EXPECTED
    assert {start.astimezone(TZ).date() for start in session.scalars(select(Visit.starts_at))} == {
        DAY
    }


def test_seed_twice_adds_nothing_and_keeps_changes(session: Session) -> None:
    seed(session, DAY, TZ)
    visit = session.scalars(select(Visit).where(Visit.reference == "SHR-1001")).one()
    visit.status = VisitStatus.CONFIRMED
    session.commit()

    assert seed(session, DAY, TZ).added == 0
    session.commit()
    session.refresh(visit)
    assert visit.status == VisitStatus.CONFIRMED
    assert counts(session) == EXPECTED


def test_next_day_reports_old_visits_and_reset_moves_them(session: Session) -> None:
    seed(session, DAY, TZ)
    session.commit()
    next_day = DAY + timedelta(days=1)

    assert seed(session, next_day, TZ).out_of_date is True

    clear_demo_activity(session)
    assert seed(session, next_day, TZ).out_of_date is False
    session.commit()
    assert counts(session) == EXPECTED
    earliest = session.scalar(select(func.min(Visit.starts_at)))
    assert earliest is not None
    assert earliest.astimezone(TZ).date() == next_day
