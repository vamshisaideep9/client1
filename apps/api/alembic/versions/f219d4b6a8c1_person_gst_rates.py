"""Per-person GST on Agent and Client payouts (client feedback round 4, slice 10).

Revision ID: f219d4b6a8c1
Revises: e5c7a9b1d3f4

Additive:

* ``person_gst_rates``: an optional GST rate (basis points) per Agent or Client
  and department, entered by an Account Manager with the department's
  preparation grant or a platform Admin, with a required reason. No row means
  0 %, so every existing payout and every person without a rate is unchanged.
  RLS enabled and deny-all for ``api_user`` (like ``tds_overrides``): only the
  owner-session finance service, which checks the caller's live grant and
  audits each change, reads or writes it.
* ``payouts`` and ``transactions`` gain nullable ``gst_bps`` and ``gst_paise``,
  recorded with the TDS split when the payout is authorized and never
  recomputed. The split CHECK becomes ``gross = amount + tds + gst``; rows
  without GST (every existing row) satisfy it exactly as before.
* ``gst_rate_updated`` audit label.

The system encodes no statutory GST rule; the business confirms the rate and
its base with its accountant (flagged with the existing TDS sign-off).

Rollout: apply before the API. Downgrade refuses once any GST was withheld or
any person has a GST rate (Postgres cannot drop the enum label).
"""

import sqlalchemy as sa

from alembic import op

revision = "f219d4b6a8c1"
down_revision = "e5c7a9b1d3f4"
branch_labels = None
depends_on = None

_NEW_SPLIT = """
    (gross_amount_paise IS NULL AND tds_bps IS NULL AND tds_paise IS NULL
     AND gst_bps IS NULL AND gst_paise IS NULL)
    OR (gross_amount_paise IS NOT NULL AND tds_paise IS NOT NULL
        AND tds_bps BETWEEN 0 AND 10000
        AND ((gst_bps IS NULL AND gst_paise IS NULL)
             OR (gst_paise IS NOT NULL AND gst_bps BETWEEN 0 AND 10000))
        AND gross_amount_paise = amount_paise + tds_paise + coalesce(gst_paise, 0))
"""
_OLD_SPLIT = """
    (gross_amount_paise IS NULL AND tds_bps IS NULL AND tds_paise IS NULL)
    OR (gross_amount_paise IS NOT NULL AND tds_paise IS NOT NULL
        AND tds_bps BETWEEN 0 AND 10000
        AND gross_amount_paise = amount_paise + tds_paise)
"""


def upgrade() -> None:
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'gst_rate_updated'")
    op.create_table(
        "person_gst_rates",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("business_line", sa.String(12), nullable=False),
        sa.Column("rate_bps", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(240), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("user_id", "business_line"),
        sa.ForeignKeyConstraint(["user_id"], ["auth_users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["auth_users.id"]),
        sa.CheckConstraint("business_line IN ('loans', 'real_estate')", name="line"),
        sa.CheckConstraint("rate_bps BETWEEN 0 AND 10000", name="rate"),
        sa.CheckConstraint("length(btrim(note)) BETWEEN 1 AND 240", name="note"),
        sa.CheckConstraint("updated_by <> user_id", name="not_self"),
    )
    op.execute("REVOKE ALL ON person_gst_rates FROM PUBLIC, api_user")
    op.execute("ALTER TABLE person_gst_rates ENABLE ROW LEVEL SECURITY")
    for table in ("payouts", "transactions"):
        op.execute(f"""
            ALTER TABLE {table}
              ADD gst_bps integer,
              ADD gst_paise bigint,
              DROP CONSTRAINT ck_{table}_tds_split,
              ADD CONSTRAINT ck_{table}_withholding_split CHECK ({_NEW_SPLIT})
        """)
    op.execute(
        "ALTER TABLE payouts ADD CONSTRAINT ck_payouts_gst_nonnegative CHECK (gst_paise >= 0)"
    )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM payouts WHERE gst_paise > 0)
           OR EXISTS (SELECT 1 FROM transactions WHERE gst_paise <> 0)
           OR EXISTS (SELECT 1 FROM person_gst_rates) THEN
            RAISE EXCEPTION 'Preserve recorded GST history and rates before downgrading';
        END IF; END $$""")
    op.execute("ALTER TABLE payouts DROP CONSTRAINT ck_payouts_gst_nonnegative")
    for table in ("transactions", "payouts"):
        op.execute(f"""
            ALTER TABLE {table}
              DROP CONSTRAINT ck_{table}_withholding_split,
              DROP COLUMN gst_paise,
              DROP COLUMN gst_bps,
              ADD CONSTRAINT ck_{table}_tds_split CHECK ({_OLD_SPLIT})
        """)
    op.drop_table("person_gst_rates")
