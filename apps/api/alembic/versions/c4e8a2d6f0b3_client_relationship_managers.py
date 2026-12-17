"""Relationship Managers for Clients (client feedback round 4, slice 11).

Revision ID: c4e8a2d6f0b3
Revises: f219d4b6a8c1

Product decision (2026-12-04): a Relationship Manager (a Sub Admin with an
active ``relationship_manager`` grant on a department) handles Clients as well
as Agents. Each client profile (one per department) has at most one RM.

Additive:

* ``client_relationship_managers``: one row per assigned client profile
  (primary key), the RM's staff profile, the department (denormalised for
  RLS, checked against the client profile and immutable), when, by whom
  (NULL when the system chose) and the source (``auto``, ``agent`` or
  ``admin``). A trigger checks the department against the client profile and
  that the RM is a Sub Admin. RLS:

  - platform Admins read every row (``client_relationship_managers_admin_read``);
  - only the Main Admin inserts, updates or deletes;
  - a Sub Admin reads only rows naming their own staff profile while they hold
    an active ``relationship_manager`` grant on the row's department
    (``client_relationship_is_mine``);
  - Clients and every other role have no table policy: a Client reads their
    own RM card through ``my_client_relationship_managers()``.

  Automatic assignment and the backfill job run on the owner session (like
  the lead round-robin) and are audited with no actor.

* ``api_user`` grants: SELECT, INSERT, DELETE and column-level UPDATE of the
  RM, time, actor and source. Nothing is granted to PUBLIC.

* SECURITY DEFINER readers, each with a fixed ``search_path``, revoked from
  PUBLIC and granted to ``api_user`` only:

  - ``client_relationship_is_mine(staff, line, action)``: the caller is that
    active Sub Admin on their own account, with an active Relationship Manager
    grant on the line carrying the action.
  - ``client_relationship_can_access(client, action)``: the client profile is
    assigned to the caller (above) and its account is not deleted.
  - ``relationship_clients(search, line, client, limit, offset)``: the caller's
    clients: name, customer code, mobile, department, record counts, the
    latest record status and a total for paging. Search matches name,
    customer code or mobile by substring (no pattern syntax).
  - ``relationship_client_records(client)``: read-only leads (``LD-``), loan
    applications (``LN-``), property deals (``RE-``), credit-card and
    insurance enquiries (``CC-``/``IN-``), property enquiries and referrals of
    one assigned client on its department: kind, reference number, status,
    product or listing title and dates. Never KYC, documents, PAN, bank
    details, form answers, notes or third-party contacts. At most 500 rows.
  - ``my_client_relationship_managers()``: for the calling Client only, the
    RM of each of their active profiles (department, name, staff code); no
    phone or email.

  The RM's reads of leads, applications, deals and enquiries go through these
  functions; no existing table policy is changed or widened.

* ``relationship_activity`` gains a nullable ``client_profile_id`` and its
  ``agent_profile_id`` becomes nullable, with a CHECK that exactly one target
  is set, so follow-up notes reuse the table. Two new policies let an RM read
  and add notes for their assigned clients; the Agent policies are unchanged
  (a NULL Agent never matches them).

* ``client_relationship_manager_set`` audit label.

Rollout: apply before the API; then the scheduler's
``backfill_client_relationship_managers`` job (or ``python -m
app.jobs.backfill_client_relationship_managers``) assigns existing clients
with activity. Downgrade refuses while assignments or client notes exist
(Postgres cannot drop the enum label).
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "c4e8a2d6f0b3"
down_revision = "f219d4b6a8c1"
branch_labels = None
depends_on = None

_TABLE = "client_relationship_managers"

_PLATFORM_ADMIN = """
    current_setting('app.role', true) = 'admin'
    AND current_setting('app.platform_scope', true) = 'true'
"""
_MAIN_ADMIN = f"""
    ({_PLATFORM_ADMIN}) AND EXISTS (
        SELECT 1 FROM public.staff_profiles AS actor
        WHERE actor.id::text = current_setting('app.staff_profile_uuid', true)
          AND actor.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
          AND actor.is_primary_admin AND actor.status::text = 'active'
    )
"""

# An active Relationship Manager on ``{line}`` with ``{action}``: the staff,
# identity and access rows are aliased ``staff``, ``manager`` and ``access``.
_RM_ELIGIBLE = """
    staff.role::text = 'sub_admin' AND staff.status::text = 'active'
    AND manager.status::text NOT IN ('soft_deleted', 'suspended')
    AND access.status = 'active'
    AND EXISTS (
        SELECT 1 FROM jsonb_array_elements(access.grants) AS grant_item
        WHERE grant_item ->> 'assignment' = 'relationship_manager'
          AND grant_item ->> 'business_line' = {line}
          AND (grant_item -> 'actions') ? {action}
    )
"""

_VALIDATE_FUNCTION = "client_relationship_managers_validate"
_VALIDATE_SQL = f"""
CREATE FUNCTION public.{_VALIDATE_FUNCTION}() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND (
        NEW.client_profile_uuid IS DISTINCT FROM OLD.client_profile_uuid
        OR NEW.business_line IS DISTINCT FROM OLD.business_line
    ) THEN
        RAISE EXCEPTION 'client and business_line are immutable'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.client_profiles client
        WHERE client.id = NEW.client_profile_uuid
          AND client.business_line = NEW.business_line
    ) THEN
        RAISE EXCEPTION 'business_line does not match the client profile'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.staff_profiles staff
        WHERE staff.id = NEW.staff_profile_uuid AND staff.role::text = 'sub_admin'
    ) THEN
        RAISE EXCEPTION 'a Relationship Manager must be a Sub Admin'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$
"""

_IS_MINE_SQL = f"""
CREATE FUNCTION public.client_relationship_is_mine(
    target_staff uuid, row_line text, action text
)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp AS $$
    SELECT current_setting('app.role', true) = 'sub_admin'
       AND target_staff::text = current_setting('app.staff_profile_uuid', true)
       AND row_line IN ('loans', 'real_estate')
       AND EXISTS (
           SELECT 1 FROM public.staff_profiles staff
           JOIN public.auth_users manager ON manager.id = staff.auth_user_uuid
           JOIN public.sub_admin_access access ON access.staff_profile_uuid = staff.id
           WHERE staff.id = target_staff
             AND staff.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
             AND {_RM_ELIGIBLE.format(line="row_line", action="action")}
       )
$$
"""

_CAN_ACCESS_SQL = """
CREATE FUNCTION public.client_relationship_can_access(target_client uuid, action text)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.client_relationship_managers assignment
        JOIN public.client_profiles client ON client.id = assignment.client_profile_uuid
        JOIN public.auth_users identity ON identity.id = client.auth_user_uuid
        WHERE assignment.client_profile_uuid = target_client
          AND client.business_line = assignment.business_line
          AND identity.status::text <> 'soft_deleted'
          AND public.client_relationship_is_mine(
              assignment.staff_profile_uuid, assignment.business_line::text, action
          )
    )
$$
"""

# One row per record of a client profile on its own department. ``owner`` is
# the client profile row (id, auth_user_uuid, business_line as text).
_RECORDS_UNION = """
    SELECT 'lead'::text AS kind, lead.id, lead.lead_number AS ref_number,
           NULL::text AS ref_category, lead.business_line::text AS business_line,
           lead.status::text AS status, product.label::text AS product_label,
           lead.created_at, lead.updated_at
    FROM public.leads lead
    LEFT JOIN public.loan_types product ON product.id = lead.product_id
    WHERE lead.client_profile_uuid = owner.id AND lead.business_line::text = owner.line
    UNION ALL
    SELECT 'loan_application', application.id, application.application_number, NULL,
           application.business_line::text, application.status::text, product.label::text,
           application.opened_at,
           GREATEST(application.opened_at, application.submitted_at,
                    application.sanctioned_at, application.disbursed_at, application.closed_at)
    FROM public.loan_applications application
    LEFT JOIN public.loan_types product ON product.id = application.loan_type_id
    WHERE application.client_profile_uuid = owner.id
      AND application.business_line::text = owner.line
    UNION ALL
    SELECT 'property_deal', deal.id, deal.deal_number, NULL, deal.business_line::text,
           deal.status::text, listing.title::text, deal.opened_at,
           GREATEST(deal.opened_at, deal.site_visit_done_at, deal.booked_at,
                    deal.agreement_signed_at, deal.closed_at)
    FROM public.property_deals deal
    LEFT JOIN public.properties listing ON listing.id = deal.property_id
    WHERE deal.client_profile_uuid = owner.id AND deal.business_line::text = owner.line
    UNION ALL
    SELECT 'service_enquiry', enquiry.id, enquiry.enquiry_number,
           enquiry.product_category::text, enquiry.business_line::text,
           enquiry.status::text, product.label::text, enquiry.submitted_at,
           enquiry.submitted_at
    FROM public.financial_service_enquiries enquiry
    LEFT JOIN public.loan_types product ON product.id = enquiry.product_id
    WHERE enquiry.client_profile_uuid = owner.id
      AND enquiry.business_line::text = owner.line
    UNION ALL
    SELECT 'property_enquiry', enquiry.id, NULL, NULL, enquiry.business_line::text,
           enquiry.status::text, enquiry.title::text, enquiry.created_at, enquiry.updated_at
    FROM public.enquiries enquiry
    WHERE enquiry.user_uuid = owner.auth_user_uuid AND enquiry.business_line::text = owner.line
"""

_REFERRALS = """
    SELECT 'referral', referral.id, NULL, NULL, referral.business_line::text,
           referral.conversion_status::text, NULL, referral.created_at, referral.updated_at
    FROM public.referrals referral
    WHERE referral.referrer_auth_user_uuid = owner.auth_user_uuid
      AND referral.business_line::text = owner.line
"""

_CLIENTS_SQL = f"""
CREATE FUNCTION public.relationship_clients(
    search text, line text, only_client uuid, page_limit integer, page_offset integer
)
RETURNS TABLE (
    id uuid, name text, customer_code text, mobile text, business_line text,
    lead_count bigint, application_count bigint, deal_count bigint, enquiry_count bigint,
    latest_kind text, latest_status text, latest_at timestamptz,
    assigned_at timestamptz, total_count bigint
) LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp AS $$
    WITH mine AS (
        SELECT client.id, client.auth_user_uuid, client.business_line::text AS line,
               client.customer_code::text AS customer_code,
               nullif(btrim(concat_ws(' ', identity.first_name, identity.last_name)), '')
                   AS name,
               identity.mobile::text AS mobile, assignment.assigned_at
        FROM public.client_relationship_managers assignment
        JOIN public.client_profiles client ON client.id = assignment.client_profile_uuid
        JOIN public.auth_users identity ON identity.id = client.auth_user_uuid
        WHERE assignment.staff_profile_uuid
                = nullif(current_setting('app.staff_profile_uuid', true), '')::uuid
          AND client.business_line = assignment.business_line
          AND identity.status::text <> 'soft_deleted'
          AND (line IS NULL OR assignment.business_line::text = line)
          AND (only_client IS NULL OR assignment.client_profile_uuid = only_client)
          AND public.client_relationship_is_mine(
              assignment.staff_profile_uuid, assignment.business_line::text, 'view'
          )
          AND (
              coalesce(search, '') = ''
              OR strpos(lower(concat_ws(' ', identity.first_name, identity.last_name)),
                        lower(search)) > 0
              OR strpos(lower(client.customer_code), lower(search)) > 0
              OR strpos(identity.mobile, search) > 0
          )
    )
    SELECT owner.id, owner.name, owner.customer_code, owner.mobile, owner.line,
           counts.lead_count, counts.application_count, counts.deal_count,
           counts.enquiry_count, latest.kind, latest.status, latest.updated_at,
           owner.assigned_at, count(*) OVER ()
    FROM mine AS owner
    CROSS JOIN LATERAL (
        SELECT
            (SELECT count(*) FROM public.leads lead
             WHERE lead.client_profile_uuid = owner.id
               AND lead.business_line::text = owner.line) AS lead_count,
            (SELECT count(*) FROM public.loan_applications application
             WHERE application.client_profile_uuid = owner.id
               AND application.business_line::text = owner.line) AS application_count,
            (SELECT count(*) FROM public.property_deals deal
             WHERE deal.client_profile_uuid = owner.id
               AND deal.business_line::text = owner.line) AS deal_count,
            (SELECT count(*) FROM public.financial_service_enquiries enquiry
             WHERE enquiry.client_profile_uuid = owner.id
               AND enquiry.business_line::text = owner.line)
            + (SELECT count(*) FROM public.enquiries enquiry
               WHERE enquiry.user_uuid = owner.auth_user_uuid
                 AND enquiry.business_line::text = owner.line) AS enquiry_count
    ) AS counts
    LEFT JOIN LATERAL (
        SELECT records.kind, records.status, records.updated_at
        FROM ({_RECORDS_UNION}) AS records
        ORDER BY records.updated_at DESC NULLS LAST, records.kind
        LIMIT 1
    ) AS latest ON true
    ORDER BY latest.updated_at DESC NULLS LAST, owner.name NULLS LAST,
             owner.customer_code, owner.id
    LIMIT least(greatest(coalesce(page_limit, 25), 1), 100)
    OFFSET greatest(coalesce(page_offset, 0), 0)
$$
"""

_RECORDS_SQL = f"""
CREATE FUNCTION public.relationship_client_records(target_client uuid)
RETURNS TABLE (
    kind text, id uuid, ref_number bigint, ref_category text, business_line text,
    status text, product_label text, created_at timestamptz, updated_at timestamptz
) LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp AS $$
    WITH owner AS (
        SELECT client.id, client.auth_user_uuid, client.business_line::text AS line
        FROM public.client_profiles client
        WHERE client.id = target_client
          AND public.client_relationship_can_access(target_client, 'view')
    )
    SELECT records.*
    FROM owner
    CROSS JOIN LATERAL ({_RECORDS_UNION} UNION ALL {_REFERRALS}) AS records
    ORDER BY records.created_at DESC NULLS LAST, records.id DESC
    LIMIT 500
$$
"""

_MY_MANAGERS_SQL = f"""
CREATE FUNCTION public.my_client_relationship_managers()
RETURNS TABLE (business_line text, name text, staff_code text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp AS $$
    SELECT assignment.business_line::text,
           nullif(btrim(concat_ws(' ', manager.first_name, manager.last_name)), ''),
           staff.staff_code::text
    FROM public.client_relationship_managers assignment
    JOIN public.client_profiles client ON client.id = assignment.client_profile_uuid
    JOIN public.staff_profiles staff ON staff.id = assignment.staff_profile_uuid
    JOIN public.auth_users manager ON manager.id = staff.auth_user_uuid
    JOIN public.sub_admin_access access ON access.staff_profile_uuid = staff.id
    WHERE current_setting('app.role', true) = 'client'
      AND client.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
      AND client.status::text = 'active'
      AND client.business_line = assignment.business_line
      AND {_RM_ELIGIBLE.format(line="assignment.business_line::text", action="'view'")}
    ORDER BY assignment.business_line
$$
"""

_FUNCTIONS = (
    ("client_relationship_is_mine(uuid, text, text)", _IS_MINE_SQL),
    ("client_relationship_can_access(uuid, text)", _CAN_ACCESS_SQL),
    ("relationship_clients(text, text, uuid, integer, integer)", _CLIENTS_SQL),
    ("relationship_client_records(uuid)", _RECORDS_SQL),
    ("my_client_relationship_managers()", _MY_MANAGERS_SQL),
)


def upgrade() -> None:
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'client_relationship_manager_set'")

    # Literal names: scripts/check_migration_rls.py pairs each created table
    # with its ENABLE ROW LEVEL SECURITY statement by text.
    op.create_table(
        "client_relationship_managers",
        sa.Column("client_profile_uuid", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("staff_profile_uuid", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "business_line",
            postgresql.ENUM(name="business_line_enum", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("assigned_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source", sa.String(10), nullable=False),
        sa.ForeignKeyConstraint(
            ["client_profile_uuid"], ["client_profiles.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["staff_profile_uuid"], ["staff_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_by"], ["auth_users.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "business_line::text IN ('loans', 'real_estate')",
            name=op.f("ck_client_relationship_managers_business_line_operational"),
        ),
        sa.CheckConstraint(
            "source IN ('auto', 'agent', 'admin')",
            name=op.f("ck_client_relationship_managers_valid_source"),
        ),
        sa.CheckConstraint(
            "source <> 'admin' OR assigned_by IS NOT NULL",
            name=op.f("ck_client_relationship_managers_admin_actor"),
        ),
    )
    op.create_index(
        "ix_client_relationship_managers_staff_line",
        _TABLE,
        ["staff_profile_uuid", "business_line", "assigned_at"],
    )

    op.execute(_VALIDATE_SQL)
    op.execute(f"REVOKE ALL ON FUNCTION public.{_VALIDATE_FUNCTION}() FROM PUBLIC")
    op.execute(
        f"CREATE TRIGGER trg_{_TABLE}_validate BEFORE INSERT OR UPDATE ON {_TABLE} "
        f"FOR EACH ROW EXECUTE FUNCTION public.{_VALIDATE_FUNCTION}()"
    )

    op.execute(f"REVOKE ALL ON {_TABLE} FROM PUBLIC")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON {_TABLE} TO api_user")
    op.execute(
        f"GRANT UPDATE (staff_profile_uuid, assigned_at, assigned_by, source) "
        f"ON {_TABLE} TO api_user"
    )
    op.execute("ALTER TABLE client_relationship_managers ENABLE ROW LEVEL SECURITY")

    # Functions first: the Relationship Manager read policy calls one.
    for signature, sql in _FUNCTIONS:
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION public.{signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{signature} TO api_user")

    op.execute(f"""
        CREATE POLICY {_TABLE}_admin_read ON {_TABLE} FOR SELECT TO api_user
        USING ({_PLATFORM_ADMIN})
    """)
    op.execute(f"""
        CREATE POLICY {_TABLE}_manager_read ON {_TABLE} FOR SELECT TO api_user
        USING (public.client_relationship_is_mine(
            staff_profile_uuid, business_line::text, 'view'
        ))
    """)
    op.execute(f"""
        CREATE POLICY {_TABLE}_admin_insert ON {_TABLE} FOR INSERT TO api_user
        WITH CHECK ({_MAIN_ADMIN})
    """)
    op.execute(f"""
        CREATE POLICY {_TABLE}_admin_update ON {_TABLE} FOR UPDATE TO api_user
        USING ({_MAIN_ADMIN}) WITH CHECK ({_MAIN_ADMIN})
    """)
    op.execute(f"""
        CREATE POLICY {_TABLE}_admin_delete ON {_TABLE} FOR DELETE TO api_user
        USING ({_MAIN_ADMIN})
    """)

    # Follow-up notes for clients reuse relationship_activity.
    op.alter_column("relationship_activity", "agent_profile_id", nullable=True)
    op.add_column(
        "relationship_activity",
        sa.Column(
            "client_profile_id",
            sa.UUID(),
            sa.ForeignKey(
                "client_profiles.id",
                ondelete="CASCADE",
                name=op.f("fk_relationship_activity_client_profile_id_client_profiles"),
            ),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        op.f("ck_relationship_activity_one_target"),
        "relationship_activity",
        "num_nonnulls(agent_profile_id, client_profile_id) = 1",
    )
    op.create_index(
        "ix_relationship_activity_client",
        "relationship_activity",
        ["client_profile_id", "created_at"],
        postgresql_where=sa.text("client_profile_id IS NOT NULL"),
    )
    op.execute("""
        CREATE POLICY relationship_activity_client_select ON relationship_activity
        FOR SELECT TO api_user
        USING (
            client_profile_id IS NOT NULL
            AND public.client_relationship_can_access(client_profile_id, 'view')
        )
    """)
    op.execute("""
        CREATE POLICY relationship_activity_client_insert ON relationship_activity
        FOR INSERT TO api_user
        WITH CHECK (
            client_profile_id IS NOT NULL
            AND staff_profile_id::text = current_setting('app.staff_profile_uuid', true)
            AND public.client_relationship_can_access(client_profile_id, 'follow_up')
        )
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM {_TABLE})
               OR EXISTS (
                   SELECT 1 FROM relationship_activity WHERE client_profile_id IS NOT NULL
               ) THEN
                RAISE EXCEPTION
                    'Cannot remove client Relationship Managers while assignments or notes exist';
            END IF;
        END $$
    """)
    op.execute("DROP POLICY relationship_activity_client_insert ON relationship_activity")
    op.execute("DROP POLICY relationship_activity_client_select ON relationship_activity")
    op.drop_index("ix_relationship_activity_client", table_name="relationship_activity")
    op.drop_constraint(
        op.f("ck_relationship_activity_one_target"), "relationship_activity", type_="check"
    )
    op.drop_column("relationship_activity", "client_profile_id")
    op.alter_column("relationship_activity", "agent_profile_id", nullable=False)

    for policy in ("admin_delete", "admin_update", "admin_insert", "manager_read", "admin_read"):
        op.execute(f"DROP POLICY {_TABLE}_{policy} ON {_TABLE}")
    op.drop_table(_TABLE)
    for signature, _sql in reversed(_FUNCTIONS):
        op.execute(f"DROP FUNCTION IF EXISTS public.{signature}")
    op.execute(f"DROP FUNCTION IF EXISTS public.{_VALIDATE_FUNCTION}()")
