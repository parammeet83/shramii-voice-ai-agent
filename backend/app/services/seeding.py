"""Load the fictional demo data from data/seed.

Each record has a fixed id derived from its natural key, so a second run finds the first run's
rows instead of adding more.
"""

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT
from app.core.enums import SlotCode
from app.core.slots import SLOTS, day_bounds
from app.models import (
    Customer,
    DoNotCallEntry,
    HumanEscalation,
    Technician,
    Visit,
    WaitingListEntry,
)
from app.services.scheduling import allocate_visit

SEED_DIR = REPO_ROOT / "data" / "seed"
_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://shramii.example/seed")


@dataclass(frozen=True, slots=True)
class SeedResult:
    added: int
    # True when the demo visits are for a day that has passed, so nothing was added
    out_of_date: bool


def seed(session: Session, day: date, tz: ZoneInfo) -> SeedResult:
    """Add any missing demo records, with visits on the given day. Existing rows are not changed."""
    added = 0
    for row in _load("customers.json"):
        added += _add_missing(session, Customer(id=customer_id(row["phone_number"]), **row))
    for row in _load("technicians.json"):
        added += _add_missing(session, Technician(id=_technician_id(row["employee_code"]), **row))
    session.flush()

    visits = _load("visits.json")
    latest = session.scalar(
        select(func.max(Visit.starts_at)).where(
            Visit.reference.in_([row["reference"] for row in visits])
        )
    )
    if latest is not None and latest < day_bounds(day, tz)[0]:
        return SeedResult(added, out_of_date=True)

    for row in visits:
        added += _add_visit(session, row, day, tz)
    for row in _load("waiting_list.json"):
        phone = row.pop("customer_phone")
        joined_at = datetime.now(tz) - timedelta(days=row.pop("days_waiting"))
        entry = WaitingListEntry(
            id=_seed_id("waiting", phone),
            customer_id=customer_id(phone),
            preferred_date=day,
            joined_at=joined_at,
            **row,
        )
        added += _add_missing(session, entry)
    session.flush()
    return SeedResult(added, out_of_date=False)


def clear_demo_activity(session: Session) -> list[uuid.UUID]:
    """Delete the demo customers' visits, calls, escalations and opt-outs, and the customers.

    Technicians stay. Rows that belong to other customers are not touched. Returns the ids of the
    demo customers, so that their MongoDB documents can be deleted too.
    """
    phones = [row["phone_number"] for row in _load("customers.json")]
    ids = [customer_id(phone) for phone in phones]
    # Allocations and call responses are deleted with their visit.
    session.execute(delete(WaitingListEntry).where(WaitingListEntry.customer_id.in_(ids)))
    session.execute(delete(HumanEscalation).where(HumanEscalation.customer_id.in_(ids)))
    session.execute(delete(Visit).where(Visit.customer_id.in_(ids)))
    session.execute(delete(DoNotCallEntry).where(DoNotCallEntry.phone_number.in_(phones)))
    session.execute(delete(Customer).where(Customer.id.in_(ids)))
    session.expire_all()
    return ids


def customer_id(phone: str) -> uuid.UUID:
    return _seed_id("customer", phone)


def is_demo_customer(customer: uuid.UUID, phone: str) -> bool:
    """True only for the fictional customers in data/seed."""
    phones = {row["phone_number"] for row in _load("customers.json")}
    return phone in phones and customer == customer_id(phone)


def _technician_id(employee_code: str) -> uuid.UUID:
    return _seed_id("technician", employee_code)


def _seed_id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, f"{kind}:{key}")


def _load(filename: str) -> list[dict[str, Any]]:
    path: Path = SEED_DIR / filename
    rows: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    return rows


def _add_missing(session: Session, record: Customer | Technician | WaitingListEntry) -> bool:
    if session.get(type(record), record.id) is not None:
        return False
    session.add(record)
    return True


def _add_visit(session: Session, row: dict[str, Any], day: date, tz: ZoneInfo) -> bool:
    visit_id = _seed_id("visit", row["reference"])
    if session.get(Visit, visit_id) is not None:
        return False
    starts_at, ends_at = SLOTS[SlotCode(row["slot"])].on(day, tz)
    session.add(
        Visit(
            id=visit_id,
            reference=row["reference"],
            customer_id=customer_id(row["customer_phone"]),
            appliance_type=row["appliance_type"],
            appliance_brand=row["appliance_brand"],
            issue_description=row["issue_description"],
            starts_at=starts_at,
            ends_at=ends_at,
        )
    )
    session.flush()
    allocate_visit(
        session,
        visit_id,
        starts_at,
        ends_at,
        technician_id=_technician_id(row["technician"]),
        reason="Original booking",
    )
    return True
