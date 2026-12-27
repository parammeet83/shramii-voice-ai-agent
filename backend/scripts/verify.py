"""Check both databases independently, with real reads and writes.

    python -m scripts.verify [postgres|mongodb|all]

Exits with 1 if any check fails. Nothing it writes is left behind.
"""

import argparse
import uuid
from collections.abc import Callable, Iterator

from pymongo.errors import PyMongoError
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.config import get_settings
from app.core.enums import AllocationStatus, WaitingStatus
from app.core.slots import day_bounds, tomorrow
from app.database.mongo import COLLECTIONS, get_mongo_database, ping_mongo
from app.database.postgres import get_session_factory, ping_postgres
from app.models import Base, Technician, TechnicianSchedule, Visit, WaitingListEntry
from app.services.scheduling import EXCLUSION_VIOLATION

Check = tuple[str, bool, str]


def check_postgres() -> Iterator[Check]:
    yield "connected", True, f"PostgreSQL {ping_postgres()}"
    settings = get_settings()
    start, end = day_bounds(tomorrow(settings.tz), settings.tz)
    with get_session_factory()() as session:
        existing = set(
            session.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        )
        missing = set(Base.metadata.tables) - existing
        found = len(Base.metadata.tables) - len(missing)
        yield "tables", not missing, f"{found} of {len(Base.metadata.tables)} present"

        counts = {
            "visits tomorrow": (
                10,
                select(func.count()).where(Visit.starts_at >= start, Visit.starts_at < end),
            ),
            "technicians": (3, select(func.count()).select_from(Technician)),
            "waiting list": (
                4,
                select(func.count()).where(WaitingListEntry.status == WaitingStatus.WAITING),
            ),
        }
        for name, (expected, query) in counts.items():
            actual = session.scalar(query) or 0
            # Calls cancel visits and move people off the waiting list, so other numbers are fine.
            yield name, actual > 0, f"{actual} (fresh demo data has {expected})"

        yield _double_booking_is_rejected(session)


def _double_booking_is_rejected(session) -> Check:  # type: ignore[no-untyped-def]
    """Bypass the application and try to book a busy technician with a plain insert."""
    name = "double booking rejected"
    booked = session.scalars(
        select(TechnicianSchedule)
        .where(TechnicianSchedule.status == AllocationStatus.BOOKED)
        .limit(1)
    ).first()
    if booked is None:
        return name, False, "no booking to test against"
    source = session.get_one(Visit, booked.visit_id)
    clash = Visit(
        reference=f"TEST-{uuid.uuid4().hex[:8]}",
        customer_id=source.customer_id,
        appliance_type=source.appliance_type,
        starts_at=booked.starts_at,
        ends_at=booked.ends_at,
    )
    session.add(clash)
    session.flush()
    session.add(
        TechnicianSchedule(
            technician_id=booked.technician_id,
            visit_id=clash.id,
            starts_at=booked.starts_at,
            ends_at=booked.ends_at,
        )
    )
    try:
        session.flush()
    except IntegrityError as exc:
        rejected = getattr(exc.orig, "sqlstate", None) == EXCLUSION_VIOLATION
        return name, rejected, "PostgreSQL refused the second booking"
    finally:
        session.rollback()
    return name, False, "PostgreSQL accepted a second booking"


def check_mongodb() -> Iterator[Check]:
    yield "connected", True, f"MongoDB {ping_mongo()}"
    database = get_mongo_database()
    present = set(database.list_collection_names())
    missing = set(COLLECTIONS) - present
    found = len(COLLECTIONS) - len(missing)
    yield "collections", not missing, f"{found} of {len(COLLECTIONS)} present"

    # A separate collection keeps the test document away from real data.
    collection = database["connection_test"]
    token = uuid.uuid4().hex
    try:
        inserted = collection.insert_one({"token": token})
        yield "insert", inserted.acknowledged, f"_id {inserted.inserted_id}"
        document = collection.find_one({"_id": inserted.inserted_id})
        matches = document is not None and document["token"] == token
        yield "read", matches, "the same document came back" if matches else "document not found"
        deleted = collection.delete_one({"_id": inserted.inserted_id}).deleted_count
        gone = deleted == 1 and collection.find_one({"_id": inserted.inserted_id}) is None
        yield "delete", gone, "the document is gone" if gone else "document still present"
    finally:
        collection.drop()


def run(name: str, checks: Callable[[], Iterator[Check]]) -> bool:
    print(f"\n{name}")
    passed = True
    try:
        for label, ok, detail in checks():
            print(f"  {'PASS' if ok else 'FAIL'}  {label}: {detail}")
            passed = passed and ok
    except (SQLAlchemyError, PyMongoError) as exc:
        print(f"  FAIL  {type(exc).__name__}: {str(exc).splitlines()[0]}")
        return False
    return passed


def main() -> int:
    parser = argparse.ArgumentParser(description="Check both databases")
    parser.add_argument(
        "database", nargs="?", choices=["postgres", "mongodb", "all"], default="all"
    )
    selected = parser.parse_args().database
    results = []
    if selected in ("postgres", "all"):
        results.append(run("PostgreSQL", check_postgres))
    if selected in ("mongodb", "all"):
        results.append(run("MongoDB", check_mongodb))
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
