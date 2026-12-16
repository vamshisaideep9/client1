"""Standing payroll deductions, staff designation and its audit label (CS-031).

Additive only:

* ``salary_structures`` gains fixed Provident Fund, Gratuity and Professional
  Tax amounts in paise and a TDS rate in basis points, effective-dated with the
  structure. Existing structures read as zero, so earlier payroll is unchanged.
* ``staff_profiles.designation`` is an optional payslip job title written only
  by the payroll-scoped finance service (owner session). Existing table grants
  and policies are unchanged; no new table is created.
* ``staff_designation_updated`` audit label.

Rollout: apply before the API. Rollback drops the columns and keeps the enum
label (Postgres cannot drop an enum value).
"""

from alembic import op

revision = "f215d9e3a6b1"
down_revision = "f214c8ed507c"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'staff_designation_updated'")
    op.execute("""
        ALTER TABLE salary_structures
          ADD provident_fund_paise bigint NOT NULL DEFAULT 0
              CHECK (provident_fund_paise BETWEEN 0 AND 10000000000),
          ADD gratuity_paise bigint NOT NULL DEFAULT 0
              CHECK (gratuity_paise BETWEEN 0 AND 10000000000),
          ADD professional_tax_paise bigint NOT NULL DEFAULT 0
              CHECK (professional_tax_paise BETWEEN 0 AND 10000000000),
          ADD tds_bps integer NOT NULL DEFAULT 0 CHECK (tds_bps BETWEEN 0 AND 10000)
    """)
    op.execute(
        "ALTER TABLE staff_profiles ADD designation varchar(80) "
        "CHECK (designation IS NULL OR length(btrim(designation)) BETWEEN 1 AND 80)"
    )


def downgrade():
    op.execute("ALTER TABLE staff_profiles DROP COLUMN designation")
    op.execute("""
        ALTER TABLE salary_structures
          DROP COLUMN tds_bps,
          DROP COLUMN professional_tax_paise,
          DROP COLUMN gratuity_paise,
          DROP COLUMN provident_fund_paise
    """)
