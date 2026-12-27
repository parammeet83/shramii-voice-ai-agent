"""Customers and technicians."""

from sqlalchemy import CheckConstraint, String, Text, true
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ApplianceType
from app.models.base import E164_PATTERN, Base, IdMixin, TimestampMixin

_KNOWN_SKILLS = ", ".join(f"'{appliance.value}'" for appliance in ApplianceType)


class Customer(IdMixin, TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(f"phone_number ~ '{E164_PATTERN}'", name="phone_e164"),
        CheckConstraint("preferred_language IN ('en', 'hi')", name="preferred_language"),
    )

    full_name: Mapped[str] = mapped_column(String(120))
    phone_number: Mapped[str] = mapped_column(String(16), unique=True)
    preferred_language: Mapped[str] = mapped_column(String(2), server_default="en")
    address_line: Mapped[str] = mapped_column(Text)
    landmark: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(80))
    postal_code: Mapped[str] = mapped_column(String(10))


class Technician(IdMixin, TimestampMixin, Base):
    __tablename__ = "technicians"
    __table_args__ = (
        CheckConstraint(f"phone_number ~ '{E164_PATTERN}'", name="phone_e164"),
        CheckConstraint("cardinality(skills) > 0", name="has_skills"),
        CheckConstraint(f"skills <@ ARRAY[{_KNOWN_SKILLS}]::varchar[]", name="known_skills"),
    )

    employee_code: Mapped[str] = mapped_column(String(20), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    phone_number: Mapped[str] = mapped_column(String(16), unique=True)
    # Appliance types this technician can repair
    skills: Mapped[list[str]] = mapped_column(ARRAY(String(32)))
    is_active: Mapped[bool] = mapped_column(server_default=true())
