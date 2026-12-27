"""The working day: four two-hour visit windows, with a lunch break from 13:00 to 14:00."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.enums import SlotCode


@dataclass(frozen=True, slots=True)
class Slot:
    code: SlotCode
    start: time
    end: time

    def on(self, day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
        """Return the slot's timezone-aware start and end on the given day."""
        return datetime.combine(day, self.start, tz), datetime.combine(day, self.end, tz)


SLOTS: dict[SlotCode, Slot] = {
    slot.code: slot
    for slot in (
        Slot(SlotCode.MORNING, time(9), time(11)),
        Slot(SlotCode.LATE_MORNING, time(11), time(13)),
        Slot(SlotCode.AFTERNOON, time(14), time(16)),
        Slot(SlotCode.EVENING, time(16), time(18)),
    )
}


def slot_at(local: datetime) -> SlotCode | None:
    """The slot that starts at this local time, if there is one."""
    return next((code for code, slot in SLOTS.items() if slot.start == local.time()), None)


def tomorrow(tz: ZoneInfo) -> date:
    return datetime.now(tz).date() + timedelta(days=1)


def day_bounds(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Return midnight to midnight for a business day, as a half-open range."""
    return (
        datetime.combine(day, time.min, tz),
        datetime.combine(day + timedelta(days=1), time.min, tz),
    )
