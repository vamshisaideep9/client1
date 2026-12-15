"""Unowned generated payroll drafts and the payroll notification type (CS-032).

Additive:

* ``payment_runs.owner_id`` becomes nullable so the scheduler (or an attendance
  close) can create the department's regular salary draft before any Account
  Manager claims it. A CHECK keeps every submitted or approved run owned.
* ``payroll_updated`` notification type.

The tables stay deny-all for ``api_user``; only the owner-session finance
service reads or writes them. Rollback refuses while an unowned draft exists.
"""

from alembic import op

revision = "f216a4c8e2d7"
down_revision = "f215d9e3a6b1"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'payroll_updated'")
    op.execute("ALTER TABLE payment_runs ALTER COLUMN owner_id DROP NOT NULL")
    op.execute(
        "ALTER TABLE payment_runs ADD CONSTRAINT ck_payment_runs_owned_unless_draft "
        "CHECK (owner_id IS NOT NULL OR state = 'draft')"
    )


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM payment_runs WHERE owner_id IS NULL) THEN
        RAISE EXCEPTION 'Claim or remove generated payroll drafts before downgrading';
        END IF; END $$""")
    op.execute("ALTER TABLE payment_runs DROP CONSTRAINT ck_payment_runs_owned_unless_draft")
    op.execute("ALTER TABLE payment_runs ALTER COLUMN owner_id SET NOT NULL")
    op.execute("DELETE FROM notifications WHERE type::text = 'payroll_updated'")
