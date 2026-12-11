"""Payroll schedules, verified destinations and shared finance runs."""

from alembic import op

revision = "f213c7ed406b"
down_revision = "e7b3c1f9a5d2"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TYPE payout_type ADD VALUE IF NOT EXISTS 'salary'")
    op.execute("ALTER TYPE transaction_type ADD VALUE IF NOT EXISTS 'salary'")
    op.execute("""
        CREATE TABLE salary_structures (
            staff_id uuid REFERENCES staff_profiles NOT NULL, effective_from date NOT NULL,
            business_line varchar(12) NOT NULL CHECK (business_line IN ('loans','real_estate')),
            components jsonb NOT NULL, entered_by uuid REFERENCES auth_users NOT NULL,
            PRIMARY KEY(staff_id,effective_from))
    """)
    op.execute("""
        CREATE TABLE payment_destinations (
            user_id uuid REFERENCES auth_users ON DELETE CASCADE,
            business_line varchar(12) CHECK (business_line IN ('loans','real_estate')),
            version uuid NOT NULL, method varchar(20) NOT NULL, encrypted bytea NOT NULL,
            hint varchar(80) NOT NULL, verified_by uuid REFERENCES auth_users,
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(user_id,business_line), CHECK (verified_by <> user_id))
    """)
    op.execute("""
        CREATE TABLE payment_runs (
            id uuid PRIMARY KEY, category varchar(20) NOT NULL CHECK
            (category IN ('salary','commission','referral_bonus','contest_reward','cashback')),
            business_line varchar(12) NOT NULL CHECK (business_line IN ('loans','real_estate')),
            month date NOT NULL CHECK (extract(day from month)=1),
            owner_id uuid NOT NULL REFERENCES auth_users, state varchar(16) NOT NULL
            CHECK (state IN ('draft','submitted','approved')), version integer NOT NULL,
            attendance_revision integer, history jsonb NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT now())
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_regular_payroll ON payment_runs(business_line,month)
        WHERE category='salary'
    """)
    op.execute("""
        CREATE TABLE payment_run_items (
            id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES payment_runs,
            user_id uuid REFERENCES auth_users ON DELETE SET NULL,
            source_key varchar(100) UNIQUE NOT NULL, destination_version uuid,
            amount_paise bigint NOT NULL CHECK (amount_paise >= 0),
            snapshot jsonb NOT NULL, payout_id uuid UNIQUE REFERENCES payouts)
    """)
    op.execute("CREATE INDEX ix_payment_run_items_run_id ON payment_run_items(run_id)")
    op.execute("ALTER TABLE contest_results ADD payroll_item_id uuid REFERENCES payment_run_items")
    op.execute("ALTER TABLE contest_results DROP CONSTRAINT ck_contest_results_payout_link")
    op.execute("""ALTER TABLE contest_results ADD CONSTRAINT ck_contest_results_payout_link CHECK (
        (payout_uuid IS NULL OR (agent_profile_uuid IS NOT NULL
             AND payment_status IN ('payout_pending','paid')))
        AND (payment_status <> 'payout_pending' OR payout_uuid IS NOT NULL
             OR payroll_item_id IS NOT NULL)
        AND (payout_txn_uuid IS NULL OR (agent_profile_uuid IS NOT NULL AND payment_status='paid'))
        AND (payroll_item_id IS NULL OR (staff_profile_uuid IS NOT NULL
             AND agent_profile_uuid IS NULL
             AND payout_uuid IS NULL AND payment_status IN ('payout_pending','paid'))))""")
    op.execute(
        "CREATE INDEX ix_contest_payroll_item ON contest_results(payroll_item_id) "
        "WHERE payroll_item_id IS NOT NULL"
    )
    # Owner-session finance services perform identity, assignment and line checks inside
    # each transaction. No app-role access to unmasked earnings or encrypted bank data.
    for table in ("salary_structures", "payment_destinations", "payment_runs", "payment_run_items"):
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC, api_user")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM payment_runs WHERE state='approved') THEN
        RAISE EXCEPTION 'Preserve authorized financial history before downgrading payroll';
        END IF; END $$""")
    op.execute("ALTER TABLE contest_results DROP CONSTRAINT ck_contest_results_payout_link")
    op.execute("ALTER TABLE contest_results DROP COLUMN payroll_item_id")
    op.execute("""ALTER TABLE contest_results ADD CONSTRAINT ck_contest_results_payout_link CHECK (
        (payout_uuid IS NULL OR (agent_profile_uuid IS NOT NULL
             AND payment_status IN ('payout_pending','paid')))
        AND (payment_status <> 'payout_pending' OR payout_uuid IS NOT NULL)
        AND (payout_txn_uuid IS NULL OR (agent_profile_uuid IS NOT NULL AND payment_status='paid')))
    """)
    for table in ("payment_run_items", "payment_runs", "payment_destinations", "salary_structures"):
        op.drop_table(table)
    # Existing ledger entries may retain the additive enum value.
