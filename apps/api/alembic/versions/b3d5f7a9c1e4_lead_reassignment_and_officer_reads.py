"""Count lead reassignments and show each lead's Officer on staff lead lists.

Revision ID: b3d5f7a9c1e4
Revises: f218c8e2a6b3

Client feedback round 4, slice 3 (lead list filters): every lead list can
filter on "Reassigned", and the Telecaller, Admin and Team Manager lead lists
show (and filter on) the Officer working the lead.

New ``leads`` columns
---------------------
- ``reassign_count`` (integer, not null, default 0, ``>= 0``): how often the
  lead moved to a Telecaller after a hand-over. Counted moves are exactly the
  audited ones: an Admin release-and-reassign (``lead_assigned`` with
  ``detail.mode = 'manual_reassignment'``), the return of a resubmitted Agent
  lead to its last Telecaller (``mode = 'sticky_resubmit'``) and a Team
  Manager moving the lead to a teammate (``team_lead_reassigned``).
- ``last_reassigned_at`` (timestamptz): when that last happened.

Both are written in the same transaction as the move: the two Python paths in
``services/leads.py`` (Admin request session, platform scope, and the owner
session) set them next to their audit row, and
``team_manager_reassign_lead`` (replaced below, otherwise unchanged) sets
them in its single UPDATE. Existing rows are backfilled from ``audit_log``
(``entity_type = 'lead'``, ``entity_uuid`` = the lead) with the same three
kinds of rows, so the count matches the audit history. ``updated_at`` is not
touched by the backfill, so list order does not change.

``lead_list_officers(uuid[])``
------------------------------
A confined read, like ``agent_lead_assignees`` (7a3e9c1b5d42): the Officer of
a lead is the assignee of its latest non-cancelled task on the lead's line
that has an assignee, returned as display name and staff code only (never a
phone number, email or profile id). It re-checks the caller on every call
and answers only for leads the caller already reads:

- a platform Admin (``app.role = 'admin'`` and ``app.platform_scope``);
- the lead's assigned Telecaller on the request's line, whose active staff
  profile belongs to the calling account;
- a Sub Admin Team Manager who reaches the lead's Telecaller
  (``team_manager_reaches``, the same rule as ``leads_team_manager_select``).

It adds no lead reach: a lead outside those rules yields no row. At most 1000
ids per call. Staff names of soft-deleted accounts are not returned.

Access: ``api_user`` already holds the table-wide SELECT/UPDATE grant on
``leads`` and the existing policies decide which rows a session may read or
update; the detail-ownership trigger still limits non-Admin ``api_user``
sessions to status changes, so only the platform Admin, the owner session and
the SECURITY DEFINER team function can change the new columns. No table,
policy or grant change besides EXECUTE on the new function.

Rollback restores the original ``team_manager_reassign_lead`` body, drops the
new function, the check and both columns (the counts are derived from the
audit log and can be rebuilt).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b3d5f7a9c1e4"
down_revision: str | Sequence[str] | None = "f218c8e2a6b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_leads_reassign_count_non_negative"
_OFFICERS = "lead_list_officers(uuid[])"

_BACKFILL_SQL = """
UPDATE leads AS l
   SET reassign_count = moves.moves,
       last_reassigned_at = moves.last_moved_at
  FROM (
        SELECT a.entity_uuid AS lead_uuid,
               count(*)::integer AS moves,
               max(a.created_at) AS last_moved_at
          FROM audit_log AS a
         WHERE a.entity_type = 'lead'
           AND a.entity_uuid IS NOT NULL
           AND (
                (a.action::text = 'lead_assigned'
                 AND a.detail ->> 'mode' IN ('manual_reassignment', 'sticky_resubmit'))
                OR a.action::text = 'team_lead_reassigned'
           )
         GROUP BY a.entity_uuid
       ) AS moves
 WHERE l.id = moves.lead_uuid
"""


def _reassign_function(update_columns: str) -> str:
    """``team_manager_reassign_lead`` as created by e4f6a8c0b2d5, with the
    UPDATE's SET list as the only difference."""
    return f"""
        CREATE OR REPLACE FUNCTION team_manager_reassign_lead(
            target_lead_uuid uuid, new_assignee uuid
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            lead_row public.leads%ROWTYPE;
        BEGIN
            SELECT * INTO lead_row FROM public.leads WHERE id = target_lead_uuid FOR UPDATE;
            IF NOT FOUND OR NOT team_manager_reaches(
                lead_row.assigned_telecaller_profile_uuid, lead_row.business_line::text
            ) THEN
                RAISE EXCEPTION 'lead is not in the caller''s team'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF lead_row.status::text NOT IN ('assigned', 'working') THEN
                RAISE EXCEPTION 'only open leads can be reassigned'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF new_assignee IS NULL
               OR new_assignee = lead_row.assigned_telecaller_profile_uuid
               OR NOT team_manager_reaches(new_assignee, lead_row.business_line::text)
               OR NOT EXISTS (
                   SELECT 1 FROM public.staff_profiles AS target
                   WHERE target.id = new_assignee
                     AND target.role::text = 'telecaller'
                     AND target.status::text = 'active'
               ) THEN
                RAISE EXCEPTION 'target is not another active member of the caller''s team'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            UPDATE public.leads
               SET {update_columns}
             WHERE id = target_lead_uuid;
            RETURN lead_row.assigned_telecaller_profile_uuid;
        END;
        $$
    """


_ORIGINAL_SET = """assigned_telecaller_profile_uuid = new_assignee,
                   status = 'assigned',
                   updated_at = now()"""
_COUNTING_SET = """assigned_telecaller_profile_uuid = new_assignee,
                   status = 'assigned',
                   reassign_count = reassign_count + 1,
                   last_reassigned_at = now(),
                   updated_at = now()"""

_OFFICERS_SQL = """
CREATE FUNCTION lead_list_officers(target_lead_uuids uuid[])
RETURNS TABLE (lead_uuid uuid, officer_name text, officer_staff_code text)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
    SELECT l.id, o.name, o.staff_code
    FROM public.leads AS l
    CROSS JOIN LATERAL (
        SELECT
            CASE WHEN ou.status::text <> 'soft_deleted'
                 THEN nullif(btrim(concat_ws(' ', ou.first_name, ou.last_name)), '') END AS name,
            CASE WHEN ou.status::text <> 'soft_deleted'
                 THEN osp.staff_code::text END AS staff_code
        FROM public.tasks AS t
        JOIN public.staff_profiles AS osp
          ON osp.id = t.assigned_employee_profile_uuid
         AND osp.role::text = 'employee'
        JOIN public.auth_users AS ou ON ou.id = osp.auth_user_uuid
        WHERE t.lead_uuid = l.id
          AND t.business_line = l.business_line
          AND t.status::text <> 'cancelled'
        ORDER BY t.created_at DESC, t.id DESC
        LIMIT 1
    ) AS o
    WHERE cardinality(target_lead_uuids) <= 1000
      AND l.id = ANY (target_lead_uuids)
      AND o.staff_code IS NOT NULL
      AND (
          -- Platform Admin.
          (
              coalesce(current_setting('app.role', true), '') = 'admin'
              AND coalesce(current_setting('app.platform_scope', true), '') = 'true'
          )
          -- The lead's assigned Telecaller, on the request's line.
          OR (
              coalesce(current_setting('app.role', true), '') = 'telecaller'
              AND coalesce(current_setting('app.business_line', true), '') <> ''
              AND l.business_line::text = current_setting('app.business_line', true)
              AND l.assigned_telecaller_profile_uuid::text
                  = current_setting('app.staff_profile_uuid', true)
              AND EXISTS (
                  SELECT 1
                  FROM public.staff_profiles AS actor
                  WHERE actor.id = l.assigned_telecaller_profile_uuid
                    AND actor.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
                    AND actor.role::text = 'telecaller'
                    AND actor.status::text = 'active'
              )
          )
          -- A Team Manager reaching the lead's Telecaller.
          OR team_manager_reaches(l.assigned_telecaller_profile_uuid, l.business_line::text)
      )
$$
"""


def upgrade() -> None:
    op.add_column(
        "leads",
        sa.Column("reassign_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "leads",
        sa.Column("last_reassigned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(op.f(_CHECK), "leads", "reassign_count >= 0")
    op.execute(_BACKFILL_SQL)
    op.execute(_reassign_function(_COUNTING_SET))

    op.execute(_OFFICERS_SQL)
    op.execute(f"REVOKE ALL ON FUNCTION {_OFFICERS} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_OFFICERS} TO api_user")


def downgrade() -> None:
    op.execute(f"REVOKE EXECUTE ON FUNCTION {_OFFICERS} FROM api_user")
    op.execute(f"DROP FUNCTION IF EXISTS {_OFFICERS}")
    op.execute(_reassign_function(_ORIGINAL_SET))
    op.drop_constraint(op.f(_CHECK), "leads", type_="check")
    op.drop_column("leads", "last_reassigned_at")
    op.drop_column("leads", "reassign_count")
