"""Staff salary advance requests decided by the Account Manager.

Revision ID: f232a2b3c4e0
Revises: f231a2b3c4df

Client feedback round 5, item 1: a staff member asks for an advance (an amount
and a payback period of 1-12 months). The department's Account Manager, or a
platform Admin, approves or rejects it with a note; nobody decides their own
request. Approval records a ``salary_advances`` row (round 4) that payroll pays
with the next open salary run and recovers from the following month.

``salary_advance_requests`` keeps one request per row:

* ``business_line`` is the department of the salary structure in effect when
  the request was made, and ``limit_paise`` is that structure's monthly gross
  (the limit the amount was checked against); the amount never exceeds it.
* ``months`` is 1-12. The installment is derived (ceil(amount / months)), so it
  is not stored here; the advance row carries it.
* CHECKs tie the status to its fields: a decision (approved or rejected) has a
  decider and a time, a rejection has a note, only an approval links an
  advance, only a cancellation has ``cancelled_at``, and the decider is never
  the requester.
* A partial unique index allows one pending request per staff profile, and an
  advance belongs to at most one request.

Privileges
----------
RLS is enabled with no policy, and ``PUBLIC`` and ``api_user`` are revoked, the
same deny-all shape as ``salary_advance_recoveries`` and ``salary_structures``.
Every read and write runs through ``services/salary_advance_requests.py`` on the
owner-session finance connection: the requester reaches only their own rows
(matched on their live staff profile and account), and a decider must hold the
department's live Account Manager payroll grant or be a platform Admin.

Four audit labels are added. Enum DDL: run directly against postgres:5432, not
through pgBouncer, and restart the API (twice under the rolling procedure,
ADR-0004) so pooled connections see the new labels.

Rollback drops the table. Postgres cannot drop enum labels, so they stay unused,
like every other additive enum value here. Approved advances stay in
``salary_advances``; the audit log keeps who requested and decided them.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f232a2b3c4e0"
down_revision: str | Sequence[str] | None = "f231a2b3c4df"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "salary_advance_requests"
AUDIT_ACTIONS = (
    "salary_advance_requested",
    "salary_advance_request_approved",
    "salary_advance_request_rejected",
    "salary_advance_request_cancelled",
)


def upgrade() -> None:
    for action in AUDIT_ACTIONS:
        op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{action}'")

    op.create_table(
        TABLE,
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("staff_profile_uuid", sa.UUID(), nullable=False),
        sa.Column("business_line", sa.String(12), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("months", sa.SmallInteger(), nullable=False),
        sa.Column("limit_paise", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(240), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="pending"),
        sa.Column("requested_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("decided_by", sa.UUID()),
        sa.Column("decision_note", sa.String(240)),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("advance_id", sa.UUID()),
        sa.ForeignKeyConstraint(["staff_profile_uuid"], ["staff_profiles.id"]),
        sa.ForeignKeyConstraint(["requested_by"], ["auth_users.id"]),
        sa.ForeignKeyConstraint(["decided_by"], ["auth_users.id"]),
        sa.ForeignKeyConstraint(["advance_id"], ["salary_advances.id"]),
        sa.CheckConstraint("business_line IN ('loans', 'real_estate')", name="line"),
        sa.CheckConstraint("amount_paise BETWEEN 1 AND 10000000000", name="amount"),
        sa.CheckConstraint("months BETWEEN 1 AND 12", name="months"),
        sa.CheckConstraint("limit_paise >= amount_paise", name="within_limit"),
        sa.CheckConstraint("length(btrim(reason)) BETWEEN 1 AND 240", name="reason"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')", name="status"
        ),
        sa.CheckConstraint(
            "(status IN ('approved', 'rejected')) = "
            "(decided_by IS NOT NULL AND decided_at IS NOT NULL)",
            name="decision",
        ),
        sa.CheckConstraint(
            "decision_note IS NULL OR (status IN ('approved', 'rejected') "
            "AND length(btrim(decision_note)) BETWEEN 1 AND 240)",
            name="decision_note",
        ),
        sa.CheckConstraint(
            "status <> 'rejected' OR decision_note IS NOT NULL", name="rejection_note"
        ),
        sa.CheckConstraint("(status = 'approved') = (advance_id IS NOT NULL)", name="advance"),
        sa.CheckConstraint("(status = 'cancelled') = (cancelled_at IS NOT NULL)", name="cancel"),
        sa.CheckConstraint(
            "decided_by IS NULL OR decided_by <> requested_by", name="not_self_decided"
        ),
    )
    op.create_index("ix_salary_advance_requests_staff_profile_uuid", TABLE, ["staff_profile_uuid"])
    op.create_index(
        "ix_salary_advance_requests_line_status",
        TABLE,
        ["business_line", "status", "created_at"],
    )
    op.create_index(
        "uq_salary_advance_requests_one_pending",
        TABLE,
        ["staff_profile_uuid"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "uq_salary_advance_requests_advance",
        TABLE,
        ["advance_id"],
        unique=True,
        postgresql_where=sa.text("advance_id IS NOT NULL"),
    )

    op.execute(f"REVOKE ALL ON {TABLE} FROM PUBLIC, api_user")
    op.execute("ALTER TABLE salary_advance_requests ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table(TABLE)
