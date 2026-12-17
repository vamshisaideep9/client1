"""Record every property deal stage change for the Telecaller's full deal view.

Revision ID: f231a2b3c4df
Revises: f230a2b3c4de

Client feedback round 5, item 5: a Telecaller sees a property deal from start
to end, so each status a deal passes through is kept with when it happened,
who moved it (their role) and the reason given.

``property_deal_status_history`` is written only by
``trg_property_deal_status_history`` (AFTER INSERT OR UPDATE OF status on
``property_deals``, row level). An UPDATE writes a row only when the status
really changes. The trigger function ``record_property_deal_status_change`` is
SECURITY DEFINER with a pinned ``search_path`` and no PUBLIC execute, so the
API role inserts nothing itself: ``api_user`` holds SELECT only, and a guard
trigger refuses every UPDATE, even by the owner. The actor is read from the
RLS settings the API installs (``app.auth_user_uuid``, ``app.role``); a
bypass-session write (scheduler, scripts) records no actor. The deal's
``status_reason`` at the change is copied into ``reason`` (bounded to 1,000
characters, the API's limit).

Read access mirrors ``property_deals`` and never exceeds it:

- ``..._telecaller_select``: the Telecaller who currently holds the deal's
  lead, on the deal's line (the ``property_deals_rls`` Telecaller branch);
- ``..._admin_select``: a platform Admin, narrowed by the restrictive
  ``delegated_admin_line`` like every departmental table (f223a2b3c4d7);
- ``..._team_manager_select``: a Team Manager who reaches the lead's holder,
  through the SECURITY DEFINER ``team_manager_reaches_lead_holder`` helper
  (f230a2b3c4de) rather than an inline read of ``leads``.

Every branch also needs the deal itself to be visible to the caller. No policy
on another table reads this one, so it cannot join a policy recursion.

Existing deals are backfilled from their milestone timestamps (``opened_at``,
``site_visit_done_at``, ``booked_at``, ``agreement_signed_at``, ``closed_at``)
with ``source = 'backfill'`` and no actor; the trigger is created first, which
locks out concurrent deal writes until the migration commits. Statuses with no
timestamp (contacted, negotiation, on hold) cannot be dated and are not
invented.

``telecaller_visit_pickups(uuid[])`` gives a Telecaller the pickup status and
times of site visits on leads they hold (``vehicle_arrangements`` stays closed
to them): visit id, status, scheduled pickup, completed and cancelled times.
No pickup address, driver, phone, vehicle or staff column leaves it. It
answers only for an active Telecaller session on the Real Estate line whose
profile matches the session identity, and refuses more than 100 ids.

Rollback drops the trigger, the table (with its policies and guard trigger)
and the three functions.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f231a2b3c4df"
down_revision: str | Sequence[str] | None = "f230a2b3c4de"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "property_deal_status_history"
_DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp"
_RECORD_FN = "record_property_deal_status_change()"
_GUARD_FN = "reject_property_deal_status_history_update()"
_PICKUPS_FN = "telecaller_visit_pickups(uuid[])"
REASON_MAX_CHARS = 1000
_UUID_PATTERN = "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
PICKUP_IDS_MAX = 100

# One row per known milestone of a deal that has no history yet, oldest first,
# each chained to the previous status. ``{deal_filter}`` is ``TRUE`` here; the
# test suite runs the same statement narrowed to its own seeded deals.
BACKFILL_SQL = f"""
INSERT INTO public.property_deal_status_history
    (id, deal_uuid, business_line, from_status, to_status, reason,
     actor_user_uuid, actor_role, changed_at, source)
SELECT gen_random_uuid(), m.deal_uuid, m.business_line,
       lag(m.to_status) OVER (PARTITION BY m.deal_uuid ORDER BY m.changed_at, m.stage),
       m.to_status, m.reason, NULL, NULL, m.changed_at, 'backfill'
FROM (
    SELECT deal.id AS deal_uuid, deal.business_line, milestone.to_status,
           milestone.changed_at, milestone.stage,
           CASE WHEN milestone.stage = 6
                THEN left(deal.status_reason, {REASON_MAX_CHARS}) END AS reason
    FROM public.property_deals AS deal
    CROSS JOIN LATERAL (VALUES
        ('new'::public.property_deal_status, deal.opened_at, 0),
        ('site_visit_done'::public.property_deal_status, deal.site_visit_done_at, 2),
        ('booked'::public.property_deal_status, deal.booked_at, 4),
        ('agreement_signed'::public.property_deal_status, deal.agreement_signed_at, 5),
        (CASE WHEN deal.status::text IN ('closed', 'rejected') THEN deal.status END,
         deal.closed_at, 6)
    ) AS milestone (to_status, changed_at, stage)
    WHERE milestone.to_status IS NOT NULL
      AND milestone.changed_at IS NOT NULL
      AND ({{deal_filter}})
      AND NOT EXISTS (
          SELECT 1 FROM public.property_deal_status_history AS existing
          WHERE existing.deal_uuid = deal.id
      )
) AS m
"""

_DEAL_VISIBLE = (
    "EXISTS (SELECT 1 FROM public.property_deals AS deal "
    "WHERE deal.id = property_deal_status_history.deal_uuid)"
)

_POLICIES: tuple[tuple[str, str], ...] = (
    (
        f"{TABLE}_telecaller_select",
        "current_setting('app.role', true) = 'telecaller' "
        "AND current_setting('app.staff_profile_uuid', true) <> '' "
        "AND current_setting('app.business_line', true) <> '' "
        "AND business_line::text = current_setting('app.business_line', true) "
        "AND EXISTS (SELECT 1 FROM public.property_deals AS deal "
        "JOIN public.leads AS held_lead ON held_lead.id = deal.lead_uuid "
        "WHERE deal.id = property_deal_status_history.deal_uuid "
        "AND held_lead.assigned_telecaller_profile_uuid IS NOT NULL "
        "AND held_lead.assigned_telecaller_profile_uuid::text "
        "= current_setting('app.staff_profile_uuid', true))",
    ),
    (
        f"{TABLE}_admin_select",
        "current_setting('app.platform_scope', true) = 'true' "
        "AND current_setting('app.role', true) = 'admin' "
        f"AND {_DEAL_VISIBLE}",
    ),
    (
        f"{TABLE}_team_manager_select",
        "EXISTS (SELECT 1 FROM public.property_deals AS deal "
        "WHERE deal.id = property_deal_status_history.deal_uuid "
        "AND deal.business_line = property_deal_status_history.business_line "
        "AND team_manager_reaches_lead_holder(deal.lead_uuid, deal.business_line::text))",
    ),
)

_DELEGATED_LINE = (
    "(SELECT public.admin_operation_scopes()) && ARRAY['platform', business_line::text] "
    "OR (business_line::text = 'both' "
    "AND (SELECT public.admin_operation_scopes()) @> ARRAY['loans', 'real_estate'])"
)


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("deal_uuid", sa.UUID(), nullable=False),
        sa.Column(
            "business_line",
            postgresql.ENUM(name="business_line_enum", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "from_status",
            postgresql.ENUM(name="property_deal_status", create_type=False),
            nullable=True,
        ),
        sa.Column(
            "to_status",
            postgresql.ENUM(name="property_deal_status", create_type=False),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("actor_user_uuid", sa.UUID(), nullable=True),
        sa.Column("actor_role", sa.Text(), nullable=True),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("source", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["deal_uuid"],
            ["property_deals.id"],
            name=op.f("fk_property_deal_status_history_deal_uuid_property_deals"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_property_deal_status_history")),
        sa.CheckConstraint(
            "business_line::text = 'real_estate'",
            name=op.f("ck_property_deal_status_history_business_line_fixed"),
        ),
        sa.CheckConstraint(
            "source IN ('live', 'backfill')",
            name=op.f("ck_property_deal_status_history_source"),
        ),
        sa.CheckConstraint(
            f"char_length(reason) <= {REASON_MAX_CHARS}",
            name=op.f("ck_property_deal_status_history_reason_length"),
        ),
        sa.CheckConstraint(
            "char_length(actor_role) <= 40",
            name=op.f("ck_property_deal_status_history_actor_role_length"),
        ),
    )
    op.create_index(
        "ix_property_deal_status_history_deal_changed",
        TABLE,
        ["deal_uuid", "changed_at"],
    )

    # Append-only: SELECT for the API role, nothing else. The guard refuses an
    # UPDATE from any session, owner included; deletes happen only through the
    # deal's ON DELETE CASCADE.
    op.execute(f"REVOKE ALL ON {TABLE} FROM PUBLIC, api_user")
    op.execute(f"GRANT SELECT ON {TABLE} TO api_user")
    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    for name, predicate in _POLICIES:
        op.execute(f"CREATE POLICY {name} ON {TABLE} FOR SELECT USING ({predicate})")
    op.execute(
        f"CREATE POLICY delegated_admin_line ON {TABLE} AS RESTRICTIVE TO api_user "
        f"USING ({_DELEGATED_LINE}) WITH CHECK ({_DELEGATED_LINE})"
    )

    op.execute(
        f"""
        CREATE FUNCTION {_GUARD_FN}
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        BEGIN
            RAISE EXCEPTION 'property deal status history is append-only'
                USING ERRCODE = '42501';
        END
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {_GUARD_FN} FROM PUBLIC")
    op.execute(
        f"CREATE TRIGGER trg_property_deal_status_history_append_only "
        f"BEFORE UPDATE ON {TABLE} FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}"
    )

    op.execute(
        f"""
        CREATE FUNCTION {_RECORD_FN}
        RETURNS trigger
        LANGUAGE plpgsql
        {_DEFINER}
        AS $$
        DECLARE
            actor_text text := nullif(current_setting('app.auth_user_uuid', true), '');
            role_text text := nullif(current_setting('app.role', true), '');
            actor uuid;
        BEGIN
            IF TG_OP = 'UPDATE' AND OLD.status IS NOT DISTINCT FROM NEW.status THEN
                RETURN NULL;
            END IF;
            IF actor_text ~* '{_UUID_PATTERN}' THEN
                actor := actor_text::uuid;
            END IF;
            INSERT INTO public.property_deal_status_history
                (id, deal_uuid, business_line, from_status, to_status, reason,
                 actor_user_uuid, actor_role, changed_at, source)
            VALUES (
                gen_random_uuid(), NEW.id, NEW.business_line,
                CASE WHEN TG_OP = 'UPDATE' THEN OLD.status END, NEW.status,
                left(NEW.status_reason, {REASON_MAX_CHARS}), actor, left(role_text, 40),
                clock_timestamp(), 'live'
            );
            RETURN NULL;
        END
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {_RECORD_FN} FROM PUBLIC")
    op.execute(
        "CREATE TRIGGER trg_property_deal_status_history "
        "AFTER INSERT OR UPDATE OF status ON property_deals "
        f"FOR EACH ROW EXECUTE FUNCTION {_RECORD_FN}"
    )
    op.execute(BACKFILL_SQL.format(deal_filter="TRUE"))

    op.execute(
        f"""
        CREATE FUNCTION telecaller_visit_pickups(p_visit_uuids uuid[])
        RETURNS TABLE (
            visit_uuid uuid,
            pickup_status text,
            pickup_scheduled_at timestamptz,
            pickup_completed_at timestamptz,
            pickup_cancelled_at timestamptz
        )
        LANGUAGE plpgsql
        STABLE
        {_DEFINER}
        AS $$
        BEGIN
            IF cardinality(p_visit_uuids) > {PICKUP_IDS_MAX} THEN
                RAISE EXCEPTION 'at most {PICKUP_IDS_MAX} site visits per call'
                    USING ERRCODE = '22023';
            END IF;
            RETURN QUERY
            SELECT arrangement.site_visit_uuid, arrangement.status::text,
                   arrangement.pickup_at, arrangement.completed_at,
                   arrangement.cancelled_at
            FROM public.vehicle_arrangements AS arrangement
            JOIN public.site_visits AS visit
              ON visit.id = arrangement.site_visit_uuid
             AND visit.business_line::text = 'real_estate'
            JOIN public.leads AS held_lead
              ON held_lead.id = visit.lead_uuid
             AND held_lead.business_line::text = 'real_estate'
            JOIN public.staff_profiles AS actor
              ON actor.id = held_lead.assigned_telecaller_profile_uuid
             AND actor.id::text = current_setting('app.staff_profile_uuid', true)
             AND actor.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
             AND actor.role::text = 'telecaller'
             AND actor.status::text = 'active'
             AND actor.business_line::text IN ('real_estate', 'both')
            JOIN public.auth_users AS account
              ON account.id = actor.auth_user_uuid
             AND account.status::text NOT IN ('soft_deleted', 'suspended')
            WHERE arrangement.site_visit_uuid = ANY(p_visit_uuids)
              AND current_setting('app.role', true) = 'telecaller'
              AND current_setting('app.business_line', true) = 'real_estate';
        END
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {_PICKUPS_FN} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_PICKUPS_FN} TO api_user")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS {_PICKUPS_FN}")
    op.execute("DROP TRIGGER IF EXISTS trg_property_deal_status_history ON property_deals")
    op.execute(f"DROP TABLE IF EXISTS {TABLE}")
    op.execute(f"DROP FUNCTION IF EXISTS {_RECORD_FN}")
    op.execute(f"DROP FUNCTION IF EXISTS {_GUARD_FN}")
