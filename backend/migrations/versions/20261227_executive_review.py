"""Executive review: the customer's request, the review stage, decisions and notes.

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _text_enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def _id_and_times() -> list[sa.Column]:  # type: ignore[type-arg]
    now = sa.text("now()")
    return [
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("escalation_id", sa.Uuid(), nullable=False),
    ]


def _belongs_to_case(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["escalation_id"],
        ["human_escalations.id"],
        name=op.f(f"fk_{table}_escalation_id_human_escalations"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.add_column("human_escalations", sa.Column("customer_request", sa.Text()))
    op.add_column("human_escalations", sa.Column("requested_day", sa.Date()))
    op.add_column(
        "human_escalations", sa.Column("requested_slots", postgresql.ARRAY(sa.String(length=32)))
    )
    op.add_column("human_escalations", sa.Column("requested_location", sa.Text()))
    op.add_column(
        "human_escalations",
        sa.Column("stage", sa.String(length=32), server_default="executive_review", nullable=False),
    )
    # Existing cases: a resolved one is complete, and any other is with the executive.
    op.execute("UPDATE human_escalations SET stage = 'completed' WHERE status = 'resolved'")
    op.create_check_constraint(
        op.f("ck_human_escalations_stage"),
        "human_escalations",
        "stage IN ('executive_review', 'pending_customer_acceptance', 'executive_will_call', "
        "'completed')",
    )
    op.create_check_constraint(
        op.f("ck_human_escalations_stage_matches_status"),
        "human_escalations",
        "(stage = 'completed') = (status = 'resolved')",
    )

    op.create_table(
        "executive_decisions",
        *_id_and_times(),
        sa.Column(
            "action",
            _text_enum(
                "action", "accept", "reject", "clarify", "move", "keep", "cancel", "human_call"
            ),
            nullable=False,
        ),
        sa.Column("decided_by", sa.String(length=120), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("proposed_starts_at", sa.DateTime(timezone=True)),
        sa.Column("proposed_ends_at", sa.DateTime(timezone=True)),
        sa.Column("proposed_address", sa.Text()),
        sa.Column("message", sa.Text()),
        sa.Column(
            "callback_status",
            _text_enum(
                "callback_status",
                "pending",
                "accepted",
                "rejected",
                "answered",
                "no_answer",
                "opted_out",
                "slot_taken",
                "not_needed",
            ),
            nullable=False,
        ),
        sa.Column(
            "callback_attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("customer_answer", sa.Text()),
        sa.CheckConstraint(
            "(proposed_starts_at IS NULL) = (proposed_ends_at IS NULL)",
            name=op.f("ck_executive_decisions_complete_period"),
        ),
        _belongs_to_case("executive_decisions"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_executive_decisions")),
    )
    op.create_index(
        op.f("ix_executive_decisions_escalation_id"), "executive_decisions", ["escalation_id"]
    )
    op.create_table(
        "escalation_notes",
        *_id_and_times(),
        sa.Column("author", sa.String(length=120), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        _belongs_to_case("escalation_notes"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_escalation_notes")),
    )
    op.create_index(
        op.f("ix_escalation_notes_escalation_id"), "escalation_notes", ["escalation_id"]
    )


def downgrade() -> None:
    op.drop_table("escalation_notes")
    op.drop_table("executive_decisions")
    op.drop_constraint(
        op.f("ck_human_escalations_stage_matches_status"), "human_escalations", type_="check"
    )
    op.drop_constraint(op.f("ck_human_escalations_stage"), "human_escalations", type_="check")
    for column in (
        "stage",
        "requested_location",
        "requested_slots",
        "requested_day",
        "customer_request",
    ):
        op.drop_column("human_escalations", column)
