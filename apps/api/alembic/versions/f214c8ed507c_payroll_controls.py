"""Opening balances, supplemental payroll, payout visibility and retention."""

from alembic import op

revision = "f214c8ed507c"
down_revision = "f213c7ed406b"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE payment_runs ADD supplemental boolean NOT NULL DEFAULT false")
    op.execute("DROP INDEX uq_regular_payroll")
    op.execute("""CREATE UNIQUE INDEX uq_regular_payroll ON payment_runs(business_line, month)
                  WHERE category='salary' AND NOT supplemental""")
    op.execute("""CREATE TABLE payroll_opening_balances (
        staff_id uuid NOT NULL REFERENCES staff_profiles, fiscal_year integer NOT NULL,
        effective_from date NOT NULL, earnings bigint NOT NULL CHECK (earnings>=0),
        deductions bigint NOT NULL CHECK(deductions>=0),
        entered_by uuid NOT NULL REFERENCES auth_users,
        PRIMARY KEY(staff_id,fiscal_year))""")
    op.execute("REVOKE ALL ON payroll_opening_balances FROM PUBLIC,api_user")
    op.execute("ALTER TABLE payroll_opening_balances ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE payment_run_items DROP CONSTRAINT payment_run_items_payout_id_fkey")
    op.execute("""ALTER TABLE payment_run_items ADD CONSTRAINT payment_run_items_payout_id_fkey
               FOREIGN KEY(payout_id) REFERENCES payouts ON DELETE SET NULL""")
    finance = """(current_setting('app.role',true)='admin'
              AND current_setting('app.platform_scope',true)='true')
              OR (current_setting('app.role',true)='sub_admin'
                  AND EXISTS (SELECT 1 FROM sub_admin_access a
                    WHERE a.staff_profile_uuid::text=current_setting('app.staff_profile_uuid',true)
                      AND a.status='active' AND a.grants @> jsonb_build_array(jsonb_build_object(
                        'assignment','account_manager','business_line',%s.business_line::text,
                        'actions',jsonb_build_array('payroll')))))"""
    op.execute(
        "CREATE POLICY payroll_read ON payouts AS RESTRICTIVE FOR SELECT TO api_user USING "
        "(type::text <> 'salary' OR " + finance % "payouts" + ")"
    )
    op.execute(
        "CREATE POLICY payroll_read ON transactions AS RESTRICTIVE FOR SELECT TO api_user USING "
        "(type::text <> 'salary' OR user_uuid::text=current_setting('app.auth_user_uuid',true) OR "
        + finance % "transactions"
        + ")"
    )


def downgrade():
    op.execute("DROP POLICY payroll_read ON transactions")
    op.execute("DROP POLICY payroll_read ON payouts")
    op.execute("ALTER TABLE payment_run_items DROP CONSTRAINT payment_run_items_payout_id_fkey")
    op.execute("""ALTER TABLE payment_run_items ADD CONSTRAINT payment_run_items_payout_id_fkey
               FOREIGN KEY(payout_id) REFERENCES payouts""")
    op.drop_table("payroll_opening_balances")
    op.execute("DROP INDEX uq_regular_payroll")
    op.execute("""CREATE UNIQUE INDEX uq_regular_payroll ON payment_runs(business_line, month)
                  WHERE category='salary'""")
    op.execute("ALTER TABLE payment_runs DROP COLUMN supplemental")
