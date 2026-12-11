"""TDS on Agent and Client payouts (CS-034).

Additive:

* ``tds_rates``: one user-entered default rate (basis points) per department and
  payout category (commission, cashback, referral bonus, Agent contest prize).
* ``tds_overrides``: an optional per-recipient rate for a department.
  Both are deny-all for ``api_user``; only the owner-session finance service,
  which checks the caller's live department grant and audits each change,
  reads or writes them.
* ``payouts`` and ``transactions`` gain nullable ``gross_amount_paise``,
  ``tds_bps`` and ``tds_paise``. ``amount_paise`` stays the money moved (net);
  ``gross = amount + tds`` is enforced. Legacy rows keep NULLs, read as gross =
  amount and no TDS.
* ``tds_rate_updated`` audit label.

The system encodes no statutory thresholds; the business confirms rates with
its accountant.
"""

from alembic import op

revision = "f218c8e2a6b3"
down_revision = "f217b6d0c4e9"
branch_labels = None
depends_on = None

CATEGORIES = "('commission', 'cashback', 'referral_bonus', 'contest_reward')"


def upgrade():
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'tds_rate_updated'")
    op.execute(f"""
        CREATE TABLE tds_rates (
            business_line varchar(12) NOT NULL
                CHECK (business_line IN ('loans', 'real_estate')),
            category varchar(20) NOT NULL CHECK (category IN {CATEGORIES}),
            rate_bps integer NOT NULL CHECK (rate_bps BETWEEN 0 AND 10000),
            updated_by uuid NOT NULL REFERENCES auth_users,
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (business_line, category)
        )
    """)
    op.execute("""
        CREATE TABLE tds_overrides (
            user_id uuid NOT NULL REFERENCES auth_users ON DELETE CASCADE,
            business_line varchar(12) NOT NULL
                CHECK (business_line IN ('loans', 'real_estate')),
            rate_bps integer NOT NULL CHECK (rate_bps BETWEEN 0 AND 10000),
            note varchar(240) NOT NULL CHECK (length(btrim(note)) BETWEEN 1 AND 240),
            updated_by uuid NOT NULL REFERENCES auth_users,
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, business_line),
            CHECK (updated_by <> user_id)
        )
    """)
    for table in ("tds_rates", "tds_overrides"):
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC, api_user")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    for table in ("payouts", "transactions"):
        op.execute(f"""
            ALTER TABLE {table}
              ADD gross_amount_paise bigint,
              ADD tds_bps integer,
              ADD tds_paise bigint,
              ADD CONSTRAINT ck_{table}_tds_split CHECK (
                  (gross_amount_paise IS NULL AND tds_bps IS NULL AND tds_paise IS NULL)
                  OR (gross_amount_paise IS NOT NULL AND tds_paise IS NOT NULL
                      AND tds_bps BETWEEN 0 AND 10000
                      AND gross_amount_paise = amount_paise + tds_paise))
        """)
    op.execute(
        "ALTER TABLE payouts ADD CONSTRAINT ck_payouts_tds_nonnegative CHECK (tds_paise >= 0)"
    )


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM payouts WHERE tds_paise > 0) THEN
        RAISE EXCEPTION 'Preserve recorded TDS history before downgrading';
        END IF; END $$""")
    op.execute("ALTER TABLE payouts DROP CONSTRAINT ck_payouts_tds_nonnegative")
    for table in ("transactions", "payouts"):
        op.execute(f"""
            ALTER TABLE {table}
              DROP CONSTRAINT ck_{table}_tds_split,
              DROP COLUMN tds_paise,
              DROP COLUMN tds_bps,
              DROP COLUMN gross_amount_paise
        """)
    op.drop_table("tds_overrides")
    op.drop_table("tds_rates")
