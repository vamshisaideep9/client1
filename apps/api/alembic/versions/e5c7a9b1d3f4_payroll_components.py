"""Payroll components: ESI, GST, salary advances and staff statutory details.

Revision ID: e5c7a9b1d3f4
Revises: d9f1b3c5e7a2

Client feedback round 4, slice 8. Additive only.

* ``salary_structures`` gains the employee's ESI share as a fixed amount
  (``esi_paise``) or a rate (``esi_bps``, never both) and a GST rate
  (``gst_bps``). Existing structures read as zero, so earlier payroll is
  unchanged. The special allowances (house rent, mobile, petrol) need no column:
  they are named keys inside the existing ``components`` JSON and the run's
  incentives; income tax is a named amount in the run's deductions.
* ``salary_advances``: one advance per row (amount, the month whose payroll pays
  it, a fixed monthly installment from a recovery start month, the outstanding
  balance and a status). CHECKs tie the status to the outstanding amount, the
  paying payroll item and the cancellation fields.
* ``salary_advance_recoveries``: one recovery per advance and month (primary
  key), written when that month's payroll is approved for release, so a
  regenerated or re-approved draft can never recover twice.
* ``staff_statutory_profiles``: PAN (AES-GCM ciphertext under the payment
  destination key plus a masked ``ABCDE****F`` form), UAN, PF number, date of
  birth and work location per staff profile. Gender is reused from
  ``auth_users.gender``.
* Four audit labels.

Privileges
----------
Every new table has RLS enabled and ``PUBLIC`` and ``api_user`` revoked. Writes
run only through the owner-session finance service, which checks the caller's
live Account Manager payroll grant for the department (or platform Admin) and
audits each change.

* ``salary_advances``: ``api_user`` may only SELECT, and the policy admits a
  platform Admin, an Account Manager with an active payroll grant for the row's
  department (the ``payroll_requests`` predicate), or the staff member whose
  advance it is.
* ``salary_advance_recoveries`` and ``staff_statutory_profiles`` stay deny-all
  for ``api_user`` (like ``payment_destinations`` and ``salary_structures``): the
  PAN ciphertext is never selectable by the request role, and a line predicate
  on the statutory row would need a new definer function to see employment.

Rollout: apply before the API. Downgrade refuses while any advance, statutory
detail or ESI/GST rate exists (Postgres cannot drop the enum labels).
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "e5c7a9b1d3f4"
down_revision = "d9f1b3c5e7a2"
branch_labels = None
depends_on = None

AUDIT_ACTIONS = (
    "salary_advance_created",
    "salary_advance_cancelled",
    "salary_advance_settled",
    "staff_statutory_updated",
)
_ADMIN = """current_setting('app.role', true) = 'admin'
    AND current_setting('app.platform_scope', true) = 'true'"""
_AM_PAYROLL = """EXISTS (
    SELECT 1 FROM public.sub_admin_access AS a
    WHERE a.staff_profile_uuid::text = current_setting('app.staff_profile_uuid', true)
      AND a.status = 'active'
      AND a.grants @> jsonb_build_array(jsonb_build_object(
          'assignment', 'account_manager',
          'business_line', salary_advances.business_line::text,
          'actions', jsonb_build_array('payroll'))))"""
_SELF = "staff_profile_uuid::text = current_setting('app.staff_profile_uuid', true)"
_FIRST_OF_MONTH = "extract(day FROM {column}) = 1"


def upgrade() -> None:
    for action in AUDIT_ACTIONS:
        op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{action}'")

    op.execute("""
        ALTER TABLE salary_structures
          ADD esi_paise bigint NOT NULL DEFAULT 0
              CHECK (esi_paise BETWEEN 0 AND 10000000000),
          ADD esi_bps integer NOT NULL DEFAULT 0 CHECK (esi_bps BETWEEN 0 AND 10000),
          ADD gst_bps integer NOT NULL DEFAULT 0 CHECK (gst_bps BETWEEN 0 AND 10000),
          ADD CONSTRAINT ck_salary_structures_esi_one_form
              CHECK (esi_paise = 0 OR esi_bps = 0)
    """)

    op.create_table(
        "salary_advances",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("staff_profile_uuid", sa.UUID(), nullable=False),
        sa.Column("business_line", sa.String(12), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("paid_month", sa.Date(), nullable=False),
        sa.Column("recovery_start_month", sa.Date(), nullable=False),
        sa.Column("installment_paise", sa.BigInteger(), nullable=False),
        sa.Column("outstanding_paise", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="scheduled"),
        sa.Column("note", sa.String(240), nullable=False),
        sa.Column("paid_item_id", sa.UUID()),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("cancelled_by", sa.UUID()),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("cancel_note", sa.String(240)),
        sa.ForeignKeyConstraint(["staff_profile_uuid"], ["staff_profiles.id"]),
        sa.ForeignKeyConstraint(["paid_item_id"], ["payment_run_items.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["auth_users.id"]),
        sa.ForeignKeyConstraint(["cancelled_by"], ["auth_users.id"]),
        sa.CheckConstraint("business_line IN ('loans', 'real_estate')", name="line"),
        sa.CheckConstraint("amount_paise BETWEEN 1 AND 10000000000", name="amount"),
        sa.CheckConstraint("installment_paise BETWEEN 1 AND amount_paise", name="installment"),
        sa.CheckConstraint("outstanding_paise BETWEEN 0 AND amount_paise", name="outstanding"),
        sa.CheckConstraint(_FIRST_OF_MONTH.format(column="paid_month"), name="paid_month"),
        sa.CheckConstraint(
            _FIRST_OF_MONTH.format(column="recovery_start_month"), name="recovery_month"
        ),
        sa.CheckConstraint("recovery_start_month > paid_month", name="recovery_after_payment"),
        sa.CheckConstraint("length(btrim(note)) BETWEEN 1 AND 240", name="note"),
        sa.CheckConstraint(
            "status IN ('scheduled', 'recovering', 'recovered', 'cancelled')", name="status"
        ),
        # Unpaid (scheduled or cancelled) advances owe their full amount and have
        # no paying item; a paid one is recovering until nothing is outstanding.
        sa.CheckConstraint(
            "(status IN ('scheduled', 'cancelled')) = (paid_item_id IS NULL)", name="paid_item"
        ),
        sa.CheckConstraint(
            "status NOT IN ('scheduled', 'cancelled') OR outstanding_paise = amount_paise",
            name="unpaid_outstanding",
        ),
        sa.CheckConstraint(
            "(status = 'recovered') = (outstanding_paise = 0)", name="recovered_outstanding"
        ),
        sa.CheckConstraint(
            "(status = 'cancelled') = (cancelled_by IS NOT NULL AND cancelled_at IS NOT NULL "
            "AND cancel_note IS NOT NULL AND length(btrim(cancel_note)) BETWEEN 1 AND 240)",
            name="cancellation",
        ),
    )
    op.create_index(
        "ix_salary_advances_staff_profile_uuid", "salary_advances", ["staff_profile_uuid"]
    )
    op.create_index(
        "ix_salary_advances_line_status", "salary_advances", ["business_line", "status"]
    )

    op.create_table(
        "salary_advance_recoveries",
        sa.Column("advance_id", sa.UUID(), primary_key=True),
        sa.Column("month", sa.Date(), primary_key=True),
        sa.Column("payment_run_item_id", sa.UUID(), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["advance_id"], ["salary_advances.id"]),
        sa.ForeignKeyConstraint(["payment_run_item_id"], ["payment_run_items.id"]),
        sa.CheckConstraint("amount_paise BETWEEN 1 AND 10000000000", name="amount"),
        sa.CheckConstraint(_FIRST_OF_MONTH.format(column="month"), name="month"),
    )
    op.create_index(
        "ix_salary_advance_recoveries_item",
        "salary_advance_recoveries",
        ["payment_run_item_id"],
    )

    op.create_table(
        "staff_statutory_profiles",
        sa.Column("staff_profile_uuid", sa.UUID(), primary_key=True),
        sa.Column("pan_encrypted", postgresql.BYTEA()),
        sa.Column("pan_masked", sa.String(10)),
        sa.Column("pan_version", sa.UUID()),
        sa.Column("uan", sa.String(12)),
        sa.Column("pf_number", sa.String(30)),
        sa.Column("date_of_birth", sa.Date()),
        sa.Column("work_location", sa.String(120)),
        sa.Column("updated_by", sa.UUID(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["staff_profile_uuid"], ["staff_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["auth_users.id"]),
        sa.CheckConstraint(
            "(pan_encrypted IS NULL) = (pan_masked IS NULL) "
            "AND (pan_masked IS NULL) = (pan_version IS NULL)",
            name="pan_parts",
        ),
        sa.CheckConstraint(r"pan_masked ~ '^[A-Z]{5}\*{4}[A-Z]$'", name="pan_masked"),
        sa.CheckConstraint("uan ~ '^[0-9]{12}$'", name="uan"),
        sa.CheckConstraint("pf_number ~ '^[A-Z0-9/-]{5,30}$'", name="pf_number"),
        sa.CheckConstraint("date_of_birth >= DATE '1900-01-01'", name="date_of_birth"),
        sa.CheckConstraint("length(btrim(work_location)) BETWEEN 1 AND 120", name="work_location"),
    )

    for table in ("salary_advances", "salary_advance_recoveries", "staff_statutory_profiles"):
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC, api_user")
    op.execute("GRANT SELECT ON salary_advances TO api_user")
    op.execute("ALTER TABLE salary_advances ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE salary_advance_recoveries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE staff_statutory_profiles ENABLE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY salary_advances_read ON salary_advances FOR SELECT TO api_user USING (
            ({_ADMIN})
            OR (current_setting('app.role', true) = 'sub_admin' AND {_AM_PAYROLL})
            OR ({_SELF})
        )
    """)


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM salary_advances)
           OR EXISTS (SELECT 1 FROM staff_statutory_profiles)
           OR EXISTS (SELECT 1 FROM salary_structures
                      WHERE esi_paise <> 0 OR esi_bps <> 0 OR gst_bps <> 0) THEN
            RAISE EXCEPTION
                'Preserve salary advances, statutory details and ESI/GST rates before downgrading';
        END IF; END $$""")
    op.drop_table("staff_statutory_profiles")
    op.drop_table("salary_advance_recoveries")
    op.drop_table("salary_advances")
    op.execute("""
        ALTER TABLE salary_structures
          DROP CONSTRAINT ck_salary_structures_esi_one_form,
          DROP COLUMN gst_bps,
          DROP COLUMN esi_bps,
          DROP COLUMN esi_paise
    """)
