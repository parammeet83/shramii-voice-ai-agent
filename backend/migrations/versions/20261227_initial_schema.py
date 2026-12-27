"""Initial schema: customers, technicians, visits, allocations, waiting list and call results.

Revision ID: 0001
Revises:
Create Date: 2026-12-27 20:40:46.926172
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Lets a GiST exclusion constraint compare technician_id with =. Part of standard PostgreSQL.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "customers",
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("phone_number", sa.String(length=16), nullable=False),
        sa.Column("preferred_language", sa.String(length=2), server_default="en", nullable=False),
        sa.Column("address_line", sa.Text(), nullable=False),
        sa.Column("landmark", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("postal_code", sa.String(length=10), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "phone_number ~ '^\\+[1-9][0-9]{7,14}$'", name=op.f("ck_customers_phone_e164")
        ),
        sa.CheckConstraint(
            "preferred_language IN ('en', 'hi')", name=op.f("ck_customers_preferred_language")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        sa.UniqueConstraint("phone_number", name=op.f("uq_customers_phone_number")),
    )
    op.create_table(
        "technicians",
        sa.Column("employee_code", sa.String(length=20), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("phone_number", sa.String(length=16), nullable=False),
        sa.Column("skills", postgresql.ARRAY(sa.String(length=32)), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "phone_number ~ '^\\+[1-9][0-9]{7,14}$'", name=op.f("ck_technicians_phone_e164")
        ),
        sa.CheckConstraint(
            "skills <@ ARRAY['refrigerator', 'washing_machine', 'air_conditioner', "
            "'microwave']::varchar[]",
            name=op.f("ck_technicians_known_skills"),
        ),
        sa.CheckConstraint("cardinality(skills) > 0", name=op.f("ck_technicians_has_skills")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technicians")),
        sa.UniqueConstraint("employee_code", name=op.f("uq_technicians_employee_code")),
        sa.UniqueConstraint("phone_number", name=op.f("uq_technicians_phone_number")),
    )
    op.create_table(
        "do_not_call_registry",
        sa.Column("phone_number", sa.String(length=16), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "phone_number ~ '^\\+[1-9][0-9]{7,14}$'",
            name=op.f("ck_do_not_call_registry_phone_e164"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_do_not_call_registry_customer_id_customers"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_do_not_call_registry")),
        sa.UniqueConstraint("phone_number", name=op.f("uq_do_not_call_registry_phone_number")),
    )
    op.create_index(
        op.f("ix_do_not_call_registry_customer_id"),
        "do_not_call_registry",
        ["customer_id"],
        unique=False,
    )
    op.create_table(
        "visits",
        sa.Column("reference", sa.String(length=20), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column(
            "appliance_type",
            sa.Enum(
                "refrigerator",
                "washing_machine",
                "air_conditioner",
                "microwave",
                name="appliance_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("appliance_brand", sa.String(length=60), nullable=True),
        sa.Column("issue_description", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "scheduled",
                "confirmed",
                "reschedule_requested",
                "needs_human",
                "cancelled",
                "completed",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="scheduled",
            nullable=False,
        ),
        sa.Column(
            "priority",
            sa.Enum(
                "normal",
                "high",
                "urgent",
                name="priority",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="normal",
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("ends_at > starts_at", name=op.f("ck_visits_valid_period")),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_visits_customer_id_customers"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_visits")),
        sa.UniqueConstraint("reference", name=op.f("uq_visits_reference")),
    )
    op.create_index(op.f("ix_visits_customer_id"), "visits", ["customer_id"], unique=False)
    op.create_index(op.f("ix_visits_starts_at"), "visits", ["starts_at"], unique=False)
    op.create_index("ix_visits_status_starts_at", "visits", ["status", "starts_at"], unique=False)
    op.create_table(
        "call_responses",
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("call_session_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column(
            "channel",
            sa.Enum(
                "simulation",
                "telephony",
                name="channel",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="simulation",
            nullable=False,
        ),
        sa.Column(
            "outcome",
            sa.Enum(
                "confirmed",
                "cancelled",
                "reschedule_requested",
                "invalid_key",
                "no_answer",
                "do_not_call",
                "unclear",
                name="outcome",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("key_pressed", sa.String(length=1), nullable=True),
        sa.Column("reply_text", sa.Text(), nullable=True),
        sa.Column(
            "responded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("key_pressed ~ '^[0-9*#]$'", name=op.f("ck_call_responses_valid_key")),
        sa.CheckConstraint(
            "outcome <> 'no_answer' OR (key_pressed IS NULL AND reply_text IS NULL)",
            name=op.f("ck_call_responses_no_answer_is_empty"),
        ),
        sa.CheckConstraint("sequence > 0", name=op.f("ck_call_responses_positive_sequence")),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visits.id"],
            name=op.f("fk_call_responses_visit_id_visits"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_call_responses")),
        sa.UniqueConstraint(
            "call_session_id", "sequence", name=op.f("uq_call_responses_call_session_id_sequence")
        ),
    )
    op.create_index(op.f("ix_call_responses_outcome"), "call_responses", ["outcome"], unique=False)
    op.create_index(
        "ix_call_responses_visit_id_responded_at",
        "call_responses",
        ["visit_id", "responded_at"],
        unique=False,
    )
    op.create_table(
        "human_escalations",
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=True),
        sa.Column("call_session_id", sa.Uuid(), nullable=True),
        sa.Column(
            "reason",
            sa.Enum(
                "safety_risk",
                "unclear_response",
                "slot_unavailable",
                "unanswered_question",
                "unreachable",
                "customer_request",
                name="reason",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "priority",
            sa.Enum(
                "normal",
                "high",
                "urgent",
                name="priority",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="normal",
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "open",
                "in_progress",
                "resolved",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="open",
            nullable=False,
        ),
        sa.Column("assigned_to", sa.String(length=120), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'resolved') = (resolved_at IS NOT NULL)",
            name=op.f("ck_human_escalations_resolved_at_set"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_human_escalations_customer_id_customers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visits.id"],
            name=op.f("fk_human_escalations_visit_id_visits"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_human_escalations")),
    )
    op.create_index(
        op.f("ix_human_escalations_customer_id"), "human_escalations", ["customer_id"], unique=False
    )
    op.create_index(
        "ix_human_escalations_unresolved",
        "human_escalations",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status <> 'resolved'"),
    )
    op.create_index(
        op.f("ix_human_escalations_visit_id"), "human_escalations", ["visit_id"], unique=False
    )
    op.create_table(
        "technician_schedules",
        sa.Column("technician_id", sa.Uuid(), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "booked",
                "released",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="booked",
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        postgresql.ExcludeConstraint(
            (sa.column("technician_id"), "="),
            (sa.text("tstzrange(starts_at, ends_at, '[)')"), "&&"),
            where=sa.text("status = 'booked'"),
            using="gist",
            name="ex_technician_schedules_no_overlap",
        ),
        sa.CheckConstraint(
            "(status = 'released') = (released_at IS NOT NULL)",
            name=op.f("ck_technician_schedules_released_at_set"),
        ),
        sa.CheckConstraint(
            "ends_at > starts_at", name=op.f("ck_technician_schedules_valid_period")
        ),
        sa.ForeignKeyConstraint(
            ["technician_id"],
            ["technicians.id"],
            name=op.f("fk_technician_schedules_technician_id_technicians"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visits.id"],
            name=op.f("fk_technician_schedules_visit_id_visits"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technician_schedules")),
    )
    op.create_index(
        "ix_technician_schedules_technician_id_starts_at",
        "technician_schedules",
        ["technician_id", "starts_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_technician_schedules_visit_id"), "technician_schedules", ["visit_id"], unique=False
    )
    op.create_index(
        "uq_technician_schedules_booked_visit",
        "technician_schedules",
        ["visit_id"],
        unique=True,
        postgresql_where=sa.text("status = 'booked'"),
    )
    op.create_table(
        "waiting_list",
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column(
            "appliance_type",
            sa.Enum(
                "refrigerator",
                "washing_machine",
                "air_conditioner",
                "microwave",
                name="appliance_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("appliance_brand", sa.String(length=60), nullable=True),
        sa.Column("issue_description", sa.Text(), nullable=True),
        sa.Column("preferred_date", sa.Date(), nullable=True),
        sa.Column(
            "preferred_slot",
            sa.Enum(
                "morning",
                "late_morning",
                "afternoon",
                "evening",
                name="preferred_slot",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column(
            "priority",
            sa.Enum(
                "normal",
                "high",
                "urgent",
                name="priority",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="normal",
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "waiting",
                "scheduled",
                "removed",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="waiting",
            nullable=False,
        ),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("promoted_visit_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'scheduled') = (promoted_visit_id IS NOT NULL)",
            name=op.f("ck_waiting_list_promoted_visit_set"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_waiting_list_customer_id_customers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["promoted_visit_id"],
            ["visits.id"],
            name=op.f("fk_waiting_list_promoted_visit_id_visits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_waiting_list")),
        sa.UniqueConstraint("promoted_visit_id", name=op.f("uq_waiting_list_promoted_visit_id")),
    )
    op.create_index(
        op.f("ix_waiting_list_customer_id"), "waiting_list", ["customer_id"], unique=False
    )
    op.create_index(
        "ix_waiting_list_status_joined_at", "waiting_list", ["status", "joined_at"], unique=False
    )
    op.create_index(
        "uq_waiting_list_waiting_customer",
        "waiting_list",
        ["customer_id"],
        unique=True,
        postgresql_where=sa.text("status = 'waiting'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_waiting_list_waiting_customer",
        table_name="waiting_list",
        postgresql_where=sa.text("status = 'waiting'"),
    )
    op.drop_index("ix_waiting_list_status_joined_at", table_name="waiting_list")
    op.drop_index(op.f("ix_waiting_list_customer_id"), table_name="waiting_list")
    op.drop_table("waiting_list")
    op.drop_index(
        "uq_technician_schedules_booked_visit",
        table_name="technician_schedules",
        postgresql_where=sa.text("status = 'booked'"),
    )
    op.drop_index(op.f("ix_technician_schedules_visit_id"), table_name="technician_schedules")
    op.drop_index(
        "ix_technician_schedules_technician_id_starts_at", table_name="technician_schedules"
    )
    op.drop_table("technician_schedules")
    op.drop_index(op.f("ix_human_escalations_visit_id"), table_name="human_escalations")
    op.drop_index(
        "ix_human_escalations_unresolved",
        table_name="human_escalations",
        postgresql_where=sa.text("status <> 'resolved'"),
    )
    op.drop_index(op.f("ix_human_escalations_customer_id"), table_name="human_escalations")
    op.drop_table("human_escalations")
    op.drop_index("ix_call_responses_visit_id_responded_at", table_name="call_responses")
    op.drop_index(op.f("ix_call_responses_outcome"), table_name="call_responses")
    op.drop_table("call_responses")
    op.drop_index("ix_visits_status_starts_at", table_name="visits")
    op.drop_index(op.f("ix_visits_starts_at"), table_name="visits")
    op.drop_index(op.f("ix_visits_customer_id"), table_name="visits")
    op.drop_table("visits")
    op.drop_index(op.f("ix_do_not_call_registry_customer_id"), table_name="do_not_call_registry")
    op.drop_table("do_not_call_registry")
    op.drop_table("technicians")
    op.drop_table("customers")
    op.execute("DROP EXTENSION IF EXISTS btree_gist")
