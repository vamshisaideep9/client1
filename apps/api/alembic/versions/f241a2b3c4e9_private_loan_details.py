"""Private loan intake and confirmed disbursement totals."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "f241a2b3c4e9"
down_revision = "f240a2b3c4e8"
branch_labels = None
depends_on = None

# Parent application and lead must both be visible under the caller's RLS.
_ADMIN = """(current_setting('app.role', true) = 'admin'
        AND current_setting('app.platform_scope', true) = 'true')"""
_ASSIGNED = """(current_setting('app.role', true) = 'telecaller'
        AND current_setting('app.business_line', true) = 'loans'
        AND l.assigned_telecaller_profile_uuid::text
            = current_setting('app.staff_profile_uuid',true))"""
_MANAGER = """team_manager_reaches(l.assigned_telecaller_profile_uuid, l.business_line::text)"""


def _scope(roles: str) -> str:
    return f"""EXISTS (SELECT 1 FROM loan_applications a JOIN leads l ON a.lead_uuid=l.id
        WHERE a.id=loan_application_details.application_id
        AND a.business_line::text='loans' AND l.business_line::text='loans'
        AND ({roles}))"""


def upgrade() -> None:
    op.add_column("loan_applications", sa.Column("final_loan_amount", sa.Numeric(14, 2)))
    op.add_column(
        "loan_applications",
        sa.Column("final_amount_pending", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_check_constraint(
        "ck_loan_final_amount",
        "loan_applications",
        "(final_loan_amount IS NULL OR (final_loan_amount > 0 AND status='closed' AND "
        "disbursed_at IS NOT NULL AND NOT final_amount_pending)) "
        "AND (NOT final_amount_pending OR (disbursed_at IS NOT NULL AND status <> 'closed'))",
    )
    op.create_table(
        "loan_application_details",
        sa.Column(
            "application_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("loan_applications.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("information", postgresql.JSONB(none_as_null=True)),
        sa.Column("disbursements", postgresql.JSONB(none_as_null=True)),
        sa.CheckConstraint(
            "disbursements IS NULL OR (jsonb_typeof(disbursements)='array' AND "
            "jsonb_array_length(disbursements) BETWEEN 1 AND 20)",
            name="ck_disbursement_list",
        ),
    )
    op.execute("ALTER TABLE loan_application_details ENABLE ROW LEVEL SECURITY")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (information, disbursements) ON "
        "loan_application_details TO api_user"
    )
    op.execute(
        "GRANT UPDATE (amount_requested,final_loan_amount,final_amount_pending) ON "
        "loan_applications TO api_user"
    )
    read = _scope(f"{_ADMIN} OR {_ASSIGNED} OR {_MANAGER}")
    write = _scope(f"{_ADMIN} OR {_ASSIGNED}")
    op.execute(f"CREATE POLICY details_read ON loan_application_details FOR SELECT USING ({read})")
    op.execute(
        f"CREATE POLICY details_insert ON loan_application_details FOR INSERT WITH CHECK ({write})"
    )
    op.execute(
        "CREATE POLICY details_update ON loan_application_details FOR UPDATE USING "
        f"({write}) WITH CHECK ({write})"
    )
    # Also protect the shared application columns against writes by the owning Client.
    op.execute("""
    CREATE FUNCTION guard_loan_information() RETURNS trigger LANGUAGE plpgsql
    SET search_path = pg_catalog, public, pg_temp AS $$
    BEGIN
        IF TG_TABLE_NAME='leads' THEN
            IF NEW.status='closed' AND OLD.status IS DISTINCT FROM NEW.status AND EXISTS (
                SELECT FROM loan_applications
                    WHERE lead_uuid=NEW.id AND final_amount_pending AND status <> 'rejected'
            ) THEN RAISE EXCEPTION 'an application or deal on the lead is still open'
                    USING ERRCODE='check_violation';
            END IF;
            RETURN NEW;
        END IF;
        IF current_user <> 'api_user' THEN RETURN NEW; END IF;
        IF TG_TABLE_NAME='loan_application_details' THEN
            IF NEW.information IS DISTINCT FROM OLD.information AND
               (current_setting('app.role',true) IS DISTINCT FROM 'telecaller' OR
                NOT EXISTS (SELECT 1 FROM loan_applications a WHERE a.id=NEW.application_id
                    AND a.status IN ('new','assigned','contacted'))) THEN
                RAISE EXCEPTION 'loan intake is unavailable' USING ERRCODE='insufficient_privilege';
            END IF;
        ELSIF TG_OP='INSERT' THEN
            IF NEW.final_loan_amount IS NOT NULL OR NEW.final_amount_pending THEN
                RAISE EXCEPTION 'invalid loan opening' USING ERRCODE='insufficient_privilege';
            END IF;
        ELSE
            IF NEW.amount_requested IS DISTINCT FROM OLD.amount_requested AND
                (current_setting('app.role',true) IS DISTINCT FROM 'telecaller'
                 OR OLD.status NOT IN ('new','assigned','contacted')) THEN
                RAISE EXCEPTION 'loan intake is unavailable' USING ERRCODE='insufficient_privilege';
            END IF;
            IF (NEW.final_amount_pending, NEW.final_loan_amount) IS DISTINCT FROM
               (OLD.final_amount_pending, OLD.final_loan_amount) AND
               (NOT COALESCE((current_setting('app.role',true)='admin'
                 AND current_setting('app.platform_scope',true)='true')
                    OR current_setting('app.role',true)='telecaller',false)
                OR OLD.final_loan_amount IS NOT NULL
                OR (OLD.final_amount_pending AND NEW.final_loan_amount IS NULL)) THEN
                RAISE EXCEPTION 'invalid final amount change'
                    USING ERRCODE='insufficient_privilege';
            END IF;
        END IF;
        RETURN NEW;
    END $$""")
    op.execute("""CREATE TRIGGER guard_pending_loans BEFORE UPDATE OF status ON leads
      FOR EACH ROW EXECUTE FUNCTION guard_loan_information()""")
    op.execute("""CREATE TRIGGER guard_details BEFORE INSERT OR UPDATE ON loan_application_details
      FOR EACH ROW EXECUTE FUNCTION guard_loan_information()""")
    op.execute("""CREATE TRIGGER guard_amounts BEFORE INSERT OR UPDATE OF
      amount_requested,final_loan_amount,final_amount_pending
      ON loan_applications FOR EACH ROW EXECUTE FUNCTION guard_loan_information()""")


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM loan_application_details)
        OR EXISTS (SELECT FROM loan_applications
                    WHERE final_amount_pending OR final_loan_amount IS NOT NULL)
        THEN RAISE EXCEPTION 'loan details exist, refusing data loss'; END IF; END $$""")
    op.execute("DROP TRIGGER guard_pending_loans ON leads")
    op.execute("DROP TRIGGER guard_amounts ON loan_applications")
    op.drop_table("loan_application_details")
    op.execute("DROP FUNCTION guard_loan_information()")
    op.execute(
        "REVOKE UPDATE (amount_requested,final_loan_amount,final_amount_pending) ON "
        "loan_applications FROM api_user"
    )
    op.drop_constraint(
        op.f("ck_loan_applications_ck_loan_final_amount"), "loan_applications", type_="check"
    )
    op.drop_column("loan_applications", "final_amount_pending")
    op.drop_column("loan_applications", "final_loan_amount")
