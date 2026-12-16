"""Team Manager payroll amount requests reviewed by Account Managers (CS-033).

One row per requested performance bonus, allowance or Officer petrol allowance
for a team member's department and pay month. An Account Manager accepts
(optionally changing the amount) or rejects it; accepted amounts pre-fill the
member's named incentives in that month's payroll.

Writes run only through the owner-session payroll service, which re-checks live
team reach, grants, the payroll state and separation of duties, and audits each
change. ``api_user`` may only SELECT, and RLS limits rows to platform Admins,
Account Managers with an active payroll grant for the row's department, and
Team Managers who currently reach the member in that department.
"""

from alembic import op

revision = "f217b6d0c4e9"
down_revision = "f216a4c8e2d7"
branch_labels = None
depends_on = None

_AM_PAYROLL = """EXISTS (
    SELECT 1 FROM public.sub_admin_access AS a
    WHERE a.staff_profile_uuid::text = current_setting('app.staff_profile_uuid', true)
      AND a.status = 'active'
      AND a.grants @> jsonb_build_array(jsonb_build_object(
          'assignment', 'account_manager',
          'business_line', payroll_requests.business_line::text,
          'actions', jsonb_build_array('payroll'))))"""


def upgrade():
    for action in ("payroll_request_created", "payroll_request_decided"):
        op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{action}'")
    op.execute("""
        CREATE TABLE payroll_requests (
            id uuid PRIMARY KEY,
            staff_profile_uuid uuid NOT NULL REFERENCES staff_profiles ON DELETE CASCADE,
            business_line varchar(12) NOT NULL
                CHECK (business_line IN ('loans', 'real_estate')),
            month date NOT NULL CHECK (extract(day FROM month) = 1),
            kind varchar(20) NOT NULL
                CHECK (kind IN ('performance_bonus', 'allowance', 'petrol_allowance')),
            amount_paise bigint NOT NULL CHECK (amount_paise BETWEEN 1 AND 10000000000),
            note varchar(240) NOT NULL CHECK (length(btrim(note)) BETWEEN 1 AND 240),
            team_uuid uuid REFERENCES staff_teams ON DELETE SET NULL,
            requested_by uuid NOT NULL REFERENCES auth_users,
            status varchar(12) NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'accepted', 'rejected', 'cancelled')),
            approved_paise bigint CHECK (approved_paise BETWEEN 1 AND 10000000000),
            decided_by uuid REFERENCES auth_users,
            decision_note varchar(240),
            decided_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_payroll_requests_accepted_amount
                CHECK ((status = 'accepted') = (approved_paise IS NOT NULL)),
            CONSTRAINT ck_payroll_requests_decided
                CHECK ((status IN ('accepted', 'rejected')) = (decided_by IS NOT NULL)),
            CONSTRAINT ck_payroll_requests_independent CHECK (decided_by <> requested_by)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_payroll_requests_open
        ON payroll_requests (staff_profile_uuid, business_line, month, kind)
        WHERE status IN ('pending', 'accepted')
    """)
    op.execute(
        "CREATE INDEX ix_payroll_requests_line_month ON payroll_requests "
        "(business_line, month, status)"
    )
    op.execute("REVOKE ALL ON payroll_requests FROM PUBLIC, api_user")
    op.execute("GRANT SELECT ON payroll_requests TO api_user")
    op.execute("ALTER TABLE payroll_requests ENABLE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY payroll_requests_read ON payroll_requests FOR SELECT TO api_user USING (
            (current_setting('app.role', true) = 'admin'
             AND current_setting('app.platform_scope', true) = 'true')
            OR (current_setting('app.role', true) = 'sub_admin' AND (
                {_AM_PAYROLL}
                OR public.team_manager_reaches(staff_profile_uuid, business_line::text)))
        )
    """)


def downgrade():
    op.execute("DROP TABLE payroll_requests")
