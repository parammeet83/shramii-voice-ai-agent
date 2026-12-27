"""Move customers from the waiting list into freed slots."""

import uuid
from datetime import datetime

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.enums import WaitingStatus
from app.core.errors import InvalidStateError
from app.core.slots import slot_at
from app.models import Customer, DoNotCallEntry, Visit, WaitingListEntry
from app.services.queries import most_urgent_first
from app.services.scheduling import allocate_visit

# Starts the reason of a booking made from the waiting list
PROMOTED = "From the waiting list: "


def eligible_entries(session: Session, starts_at: datetime) -> list[WaitingListEntry]:
    """Waiting customers whose date and slot fit, most urgent and longest waiting first.

    A promoted customer must be phoned to confirm, so anyone who opted out of calls is left out.
    """
    local = starts_at.astimezone(get_settings().tz)
    opted_out = exists().where(DoNotCallEntry.phone_number == Customer.phone_number)
    return list(
        session.scalars(
            select(WaitingListEntry)
            .join(WaitingListEntry.customer)
            .where(
                WaitingListEntry.status == WaitingStatus.WAITING,
                or_(
                    WaitingListEntry.preferred_slot.is_(None),
                    WaitingListEntry.preferred_slot == slot_at(local),
                ),
                or_(
                    WaitingListEntry.preferred_date.is_(None),
                    WaitingListEntry.preferred_date == local.date(),
                ),
                ~opted_out,
            )
            .order_by(most_urgent_first(WaitingListEntry.priority), WaitingListEntry.joined_at)
        )
    )


def promote(
    session: Session,
    entry_id: uuid.UUID,
    starts_at: datetime,
    ends_at: datetime,
    reason: str,
    *,
    visit_id: uuid.UUID,
) -> Visit:
    """Turn a waiting-list entry into a booked visit, or raise if that is no longer possible."""
    entry = session.scalars(
        select(WaitingListEntry).where(WaitingListEntry.id == entry_id).with_for_update()
    ).one()
    if entry.status is not WaitingStatus.WAITING:
        raise InvalidStateError("This customer is no longer waiting")
    visit = Visit(
        id=visit_id,
        reference=f"WL-{entry.id.hex[:8].upper()}",
        customer_id=entry.customer_id,
        appliance_type=entry.appliance_type,
        appliance_brand=entry.appliance_brand,
        issue_description=entry.issue_description,
        priority=entry.priority,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    session.add(visit)
    session.flush()
    allocate_visit(session, visit.id, starts_at, ends_at, reason=f"{PROMOTED}{reason}")
    entry.status = WaitingStatus.SCHEDULED
    entry.promoted_visit_id = visit.id
    session.flush()
    return visit
