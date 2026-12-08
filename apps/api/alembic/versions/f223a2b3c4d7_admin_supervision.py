"""Admin supervision and reviewed permission grants."""

from alembic import op

revision = "f223a2b3c4d7"
down_revision = "f222a2b3c4d6"
branch_labels = None
depends_on = None

ACTOR = """SELECT id FROM public.staff_profiles
    WHERE id::text=current_setting('app.staff_profile_uuid',true)
    AND auth_user_uuid::text=current_setting('app.auth_user_uuid',true)
    AND current_setting('app.role',true)='admin'
    AND role='admin' AND scope='platform' AND status='active'"""
MAIN = f"EXISTS ({ACTOR} AND is_primary_admin)"
ROSTER_ACCESS = f"""EXISTS (SELECT 1 FROM public.admin_authorities a
    CROSS JOIN public.admin_hierarchy_rollout r
    WHERE a.staff_id IN ({ACTOR}) AND (NOT a.legacy OR r.enforced)
    AND a.grants @> '[{{"action":"staff.view","scope":"platform"}}]'::jsonb)"""


# Existing departmental records reached from Admin endpoints using api_user.
LINE_TABLES = (
    "agent_applications",
    "attendance_days",
    "attendance_employment",
    "attendance_line_holidays",
    "attendance_recurring_holidays",
    "attendance_requests",
    "banners",
    "campaign_media_assets",
    "client_relationship_managers",
    "commissions",
    "content_blocks",
    "contest_results",
    "contests",
    "enquiries",
    "fee_cashbacks",
    "financial_service_enquiries",
    "lead_activities",
    "lead_intake_attempts",
    "leads",
    "loan_applications",
    "loan_documents",
    "loan_txn_history",
    "offers",
    "payment_destinations",
    "payment_runs",
    "payouts",
    "payroll_requests",
    "person_gst_rates",
    "properties",
    "property_deals",
    "property_media",
    "property_submission_media",
    "property_submissions",
    "referral_bonus_config",
    "referrals",
    "salary_advances",
    "salary_structures",
    "site_visits",
    "staff_team_members",
    "staff_teams",
    "task_feedback_media",
    "tasks",
    "tds_overrides",
    "tds_rates",
    "team_work_notes",
    "transactions",
    "vehicle_arrangements",
)


def upgrade():
    op.execute(
        "ALTER TABLE staff_profiles ADD COLUMN staff_session_version integer NOT NULL DEFAULT 1"
    )
    op.execute("""
        CREATE TABLE admin_authorities (
            staff_id uuid PRIMARY KEY REFERENCES staff_profiles(id) ON DELETE CASCADE,
            legacy boolean NOT NULL DEFAULT false,
            reviewed boolean NOT NULL DEFAULT false,
            version integer NOT NULL DEFAULT 1,
            grants jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(grants)='array')
        )
    """)
    op.execute("""
        CREATE TABLE admin_hierarchy_rollout (
            singleton boolean PRIMARY KEY CHECK (singleton),
            enforced boolean NOT NULL DEFAULT false
        )
    """)
    op.execute("INSERT INTO admin_hierarchy_rollout(singleton) VALUES (true)")
    op.execute("""
        INSERT INTO admin_authorities(staff_id,legacy)
        SELECT id,true FROM staff_profiles WHERE role='admin' AND NOT is_primary_admin
    """)
    op.execute("""
        CREATE TABLE sub_admin_supervision (
            staff_id uuid PRIMARY KEY REFERENCES staff_profiles(id) ON DELETE CASCADE,
            supervisor_id uuid NOT NULL REFERENCES staff_profiles(id) ON DELETE RESTRICT,
            version integer NOT NULL DEFAULT 1,
            suspended_by_main boolean NOT NULL DEFAULT false,
            CHECK (staff_id <> supervisor_id)
        )
    """)
    op.execute("CREATE INDEX ix_sub_admin_supervisor ON sub_admin_supervision(supervisor_id)")
    op.execute("""
        INSERT INTO sub_admin_supervision(staff_id, supervisor_id)
        SELECT s.id,m.id FROM staff_profiles s CROSS JOIN staff_profiles m
        WHERE s.role='sub_admin' AND m.is_primary_admin
    """)
    # Initialize all provisioning paths, including imports and staff created before the root.
    op.execute("""
        CREATE FUNCTION public.initialize_admin_supervision() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
        BEGIN
            IF NEW.is_primary_admin THEN
                DELETE FROM public.admin_authorities WHERE staff_id=NEW.id;
                INSERT INTO public.sub_admin_supervision(staff_id,supervisor_id)
                SELECT id,NEW.id FROM public.staff_profiles WHERE role='sub_admin'
                ON CONFLICT DO NOTHING;
            ELSIF NEW.role='admin' THEN
                INSERT INTO public.admin_authorities(staff_id) VALUES(NEW.id)
                ON CONFLICT DO NOTHING;
            ELSIF NEW.role='sub_admin' THEN
                INSERT INTO public.sub_admin_supervision(staff_id,supervisor_id)
                SELECT NEW.id,id FROM public.staff_profiles
                WHERE role='admin' AND status='active'
                  AND (is_primary_admin OR
                    (id::text=current_setting('app.staff_profile_uuid',true)
                    AND auth_user_uuid::text=current_setting('app.auth_user_uuid',true)
                    AND current_setting('app.role',true)='admin'))
                ORDER BY is_primary_admin LIMIT 1 FOR SHARE;
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.initialize_admin_supervision() FROM PUBLIC")
    op.execute("""CREATE TRIGGER initialize_admin_supervision AFTER INSERT OR UPDATE OF
        is_primary_admin ON staff_profiles FOR EACH ROW EXECUTE FUNCTION
                initialize_admin_supervision()""")
    for name, read in (
        ("admin_authorities", f"staff_id IN ({ACTOR})"),
        ("sub_admin_supervision", f"supervisor_id IN ({ACTOR}) AND {ROSTER_ACCESS}"),
        ("admin_hierarchy_rollout", f"EXISTS ({ACTOR})"),
    ):
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"GRANT SELECT, UPDATE ON {name} TO api_user")
        op.execute(f"CREATE POLICY read_rows ON {name} FOR SELECT USING ({MAIN} OR {read})")
        op.execute(
            f"CREATE POLICY main_write ON {name} FOR UPDATE USING ({MAIN}) WITH CHECK ({MAIN})"
        )
    roster_action = """EXISTS (SELECT 1 FROM public.admin_authorities a,
        jsonb_array_elements(a.grants) g WHERE a.staff_id=sub_admin_supervision.supervisor_id
        AND g->>'scope'='platform' AND g->>'action'=current_setting('app.admin_action',true)
        AND g->>'action' IN ('staff.invite','staff.restore','staff.suspend'))"""
    op.execute(f"""CREATE POLICY supervisor_status ON sub_admin_supervision FOR UPDATE
        USING (supervisor_id IN ({ACTOR}) AND {ROSTER_ACCESS}
            AND {roster_action} AND NOT suspended_by_main)
        WITH CHECK (supervisor_id IN ({ACTOR}) AND {ROSTER_ACCESS}
            AND {roster_action} AND NOT suspended_by_main)""")
    op.execute("""
        CREATE FUNCTION public.keep_supervision_identity() RETURNS trigger LANGUAGE plpgsql
        SET search_path=pg_catalog,public AS $$
        BEGIN
          IF current_user='api_user'
            AND current_setting('app.admin_action',true)='staff.invite' THEN
            RAISE EXCEPTION 'An invitation cannot update supervision';
          END IF;
          IF NEW.staff_id <> OLD.staff_id THEN
            RAISE EXCEPTION 'Supervision profile is immutable';
          END IF;
          RETURN NEW;
        END $$
    """)
    op.execute("""CREATE TRIGGER keep_supervision_identity BEFORE UPDATE ON sub_admin_supervision
        FOR EACH ROW EXECUTE FUNCTION public.keep_supervision_identity()""")
    op.execute("""
        CREATE FUNCTION public.admin_has_live_reports(target uuid) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
          SELECT EXISTS(SELECT 1 FROM public.sub_admin_supervision s
            JOIN public.staff_profiles p ON p.id=s.staff_id
            JOIN public.auth_users u ON u.id=p.auth_user_uuid
            WHERE s.supervisor_id=target AND u.status<>'soft_deleted')
            AND EXISTS(SELECT 1 FROM public.staff_profiles actor
              WHERE actor.auth_user_uuid::text=current_setting('app.auth_user_uuid',true)
              AND (actor.id=target OR (actor.role='admin' AND actor.status='active'
                AND actor.id::text=current_setting('app.staff_profile_uuid',true))))
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.admin_has_live_reports(uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.admin_has_live_reports(uuid) TO api_user")
    # Look up the live grant once per statement. Security-definer reads only the
    # authenticated actor's authority, with a pinned search path and no caller input.
    op.execute("""
        CREATE FUNCTION public.admin_operation_scopes() RETURNS text[]
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
          SELECT CASE WHEN current_setting('app.role',true) IS DISTINCT FROM 'admin'
            THEN ARRAY['platform']::text[] ELSE COALESCE((
                SELECT CASE WHEN p.is_primary_admin OR (a.legacy AND NOT r.enforced)
                  THEN ARRAY['platform']::text[]
                  ELSE ARRAY(SELECT g->>'scope' FROM jsonb_array_elements(a.grants) g
                    WHERE g->>'action'=current_setting('app.admin_action',true)) END
                FROM public.staff_profiles p CROSS JOIN public.admin_hierarchy_rollout r
                LEFT JOIN public.admin_authorities a ON a.staff_id=p.id
                WHERE p.id::text=current_setting('app.staff_profile_uuid',true)
                  AND p.auth_user_uuid::text=current_setting('app.auth_user_uuid',true)
                  AND p.role='admin' AND p.scope='platform' AND p.status='active'
            ),ARRAY[]::text[]) END
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.admin_operation_scopes() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.admin_operation_scopes() TO api_user")
    for table in LINE_TABLES:
        check = """(SELECT public.admin_operation_scopes()) &&
              ARRAY['platform',business_line::text] OR
              (business_line::text='both' AND
               (SELECT public.admin_operation_scopes()) @> ARRAY['loans','real_estate'])"""
        op.execute(
            f"CREATE POLICY delegated_admin_line ON {table} AS RESTRICTIVE TO api_user "
            f"USING ({check}) WITH CHECK ({check})"
        )
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'admin_supervision_changed'")


def downgrade():
    for table in LINE_TABLES:
        op.execute(f"DROP POLICY delegated_admin_line ON {table}")
    op.execute("DROP FUNCTION public.admin_operation_scopes()")
    op.execute("DROP FUNCTION public.admin_has_live_reports(uuid)")
    op.execute("ALTER TABLE staff_profiles DROP COLUMN staff_session_version")
    op.execute("DROP TRIGGER initialize_admin_supervision ON staff_profiles")
    op.execute("DROP FUNCTION public.initialize_admin_supervision()")
    op.execute("DROP TABLE sub_admin_supervision, admin_authorities, admin_hierarchy_rollout")
    op.execute("DROP FUNCTION public.keep_supervision_identity()")
