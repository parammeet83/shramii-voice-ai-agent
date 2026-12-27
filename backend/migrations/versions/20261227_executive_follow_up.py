"""Executive follow-up: when a person will call, what the customer answered, and two more reasons.

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD = (
    "safety_risk",
    "unclear_response",
    "slot_unavailable",
    "unanswered_question",
    "unreachable",
    "customer_request",
    "low_confidence",
    "unsupported_request",
    "scheduling_conflict",
)
_NEW = ("different_time", "different_location")


def _set_reasons(reasons: tuple[str, ...]) -> None:
    name = op.f("ck_human_escalations_reason")
    op.drop_constraint(name, "human_escalations", type_="check")
    values = ", ".join(f"'{reason}'" for reason in reasons)
    op.create_check_constraint(name, "human_escalations", f"reason IN ({values})")


def upgrade() -> None:
    op.add_column("human_escalations", sa.Column("human_call_at", sa.DateTime(timezone=True)))
    op.add_column("human_escalations", sa.Column("customer_update", sa.Text()))
    _set_reasons(_OLD + _NEW)


def downgrade() -> None:
    # Cases with a new reason would break the old rule, so they get the closest old one.
    new = ", ".join(f"'{reason}'" for reason in _NEW)
    op.execute(f"UPDATE human_escalations SET reason = 'customer_request' WHERE reason IN ({new})")
    _set_reasons(_OLD)
    op.drop_column("human_escalations", "customer_update")
    op.drop_column("human_escalations", "human_call_at")
