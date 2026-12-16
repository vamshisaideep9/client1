"""Field-work approval chain: Telecaller -> Team Managers -> Officer.

Revision ID: f238a2b3c4e6
Revises: f237a2b3c4e5

Client feedback round 6 (S8): "If a Telecaller requested a field work request
-> Team Manager -> Officers -> field officers. Once the field officer completes
that task it will be displayed to everyone mentioned in the hierarchy."

Locked decision: the Telecaller's Team Manager approves or rejects (with a
reason); the Officers' Team Manager then picks an officer from their team; the
officer works it as today. With no Telecaller Team Manager the approval step
is skipped. With no Officers' Team Manager when the request is approved (or
the approval is skipped), the task joins the existing round-robin pool
(``unassigned``) and is assigned at once or by the scheduler
(``EmployeeAssignmentCursor``). When an Officers' Team Manager exists but
none assigns within 24 hours, or they all go away, the scheduler assigns the
waiting task by the same round-robin.

Enum DDL
--------
``task_status`` gains ``awaiting_manager_approval``,
``awaiting_officer_assignment`` and ``rejected``; ``audit_action`` gains six
``field_work_*`` labels and ``notification_type`` gains
``field_work_requested`` and ``field_work_updated``. ``ALTER TYPE ... ADD
VALUE`` runs in an autocommit block first, like a4c6e8f0b2d4, so the rest of
this migration and the application can use the labels once it commits. Every
predicate below compares ``status::text`` anyway. Run directly against
postgres:5432, not through pgBouncer, and restart the API and scheduler twice
under the rolling procedure (ADR-0004, as f228a2b3c4dc and f232a2b3c4e0
needed) so pooled connections see the new labels.

Columns (all nullable; existing tasks keep their status and get NULLs)
-------------------------------------------------------------------
* ``manager_decision`` (``approved`` | ``rejected`` | ``skipped``),
  ``manager_decided_by_staff_profile_uuid``, ``manager_decided_at`` and
  ``rejection_reason``. ``skipped`` has no decider (no Team Manager).
* ``assignment_due_at``: when the Officers' Team Manager's 24 hours end.
* ``assigned_by_staff_profile_uuid`` and ``assigned_at``: who assigned the
  officer and when. A NULL assigner with a time is the automatic assignment.

CHECKs tie the status to the chain: a task awaiting approval has no decision
and no officer, one awaiting an officer is approved or skipped with a
deadline, a rejected task carries a 3-500 character reason, and only a
rejected task has the ``rejected`` decision.

Database functions (SECURITY DEFINER, ``search_path`` pinned, revoked from
PUBLIC)
-------
Internal (no EXECUTE for ``api_user``; used by the scheduler's owner session
and inside the functions below):

* ``field_work_manager_ok(manager, line)``: an active Sub Admin with a usable
  account whose Sub Admin access, when it has a row, is active and grants
  ``team_manager`` ``edit`` on the line (a legacy Sub Admin has no row).
* ``field_work_approver(raiser, line)``: the manager of the live Telecaller
  team in the line that holds the raiser, when that manager is OK.
* ``field_work_assigning_teams(line, product)``: the live Officer teams in the
  line, with an OK manager and at least one active Officer for the line.
  Loans work with a known product narrows them like ``routing_pools``: teams
  with a specialist in the product, else teams with an unspecialised Officer,
  else every such team.

For ``api_user``:

* ``field_work_assigner_reaches(line, lead)``: the caller manages one of
  ``field_work_assigning_teams`` for the lead's product, with the same
  identity and view-grant checks as ``team_manager_reaches``.
* ``field_work_review(task, approve, reason)`` and
  ``field_work_assign(task, officer)``: the only write paths for a manager.
  They lock the task row, re-check the caller's reach, the task's status and
  (for assignment) that the officer is an active member of the caller's
  eligible team, then write. Errors: ``insufficient_privilege`` (not this
  caller's), ``check_violation`` (wrong status: double decision, assignment
  before approval), ``invalid_parameter_value`` (not an officer of the team).
* ``field_work_people(task_ids)``: lead number, product and the names and
  staff codes of the raiser, decider, assigner and officer, only for tasks the
  caller is in the chain of (the raiser, the officer, a manager reaching
  either, the lead holder's manager, or an eligible assigner of a task
  awaiting an officer).

Row-level security (SELECT only; managers keep no INSERT/UPDATE policy)
------------------
* ``tasks_field_work_raiser_manager_select``: the Telecaller's Team Manager
  reads chain tasks (awaiting approval, or with a decision) raised by a
  Telecaller they manage in the task's line (``team_manager_reaches``), so the
  approval queue and the completed result stay visible after the officer
  takes over. Tasks raised before this migration are not widened.
* ``tasks_field_work_assigner_select``: an eligible Officers' Team Manager
  reads a task while it awaits an officer.

After assignment the Officers' Team Manager reads the task through the
existing ``tasks_team_manager_select`` (they manage the officer). Both helpers
read ``leads`` and team tables as the function owner, so neither policy reads
``leads`` as the caller: the round 5 lesson (``team_manager_reaches_lead_holder``,
f230a2b3c4de) that an inline leads read recurses with
``leads_team_manager_task_select``.

Rollback refuses while any task is in a new status (decide or move them
first). It then drops the policies, functions, index, CHECKs and columns.
Enum labels stay unused: Postgres cannot drop them.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f238a2b3c4e6"
down_revision: str | Sequence[str] | None = "f237a2b3c4e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TASK_STATUSES = ("awaiting_manager_approval", "awaiting_officer_assignment", "rejected")
AUDIT_ACTIONS = (
    "field_work_requested",
    "field_work_approved",
    "field_work_rejected",
    "field_work_approval_skipped",
    "field_work_assigned",
    "field_work_completed",
)
NOTIFICATION_TYPES = ("field_work_requested", "field_work_updated")

_DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp"
_INTERNAL_FUNCTIONS = (
    "field_work_manager_ok(uuid, text)",
    "field_work_approver(uuid, text)",
    "field_work_assigning_teams(text, uuid)",
)
_API_FUNCTIONS = (
    "field_work_assigner_reaches(text, uuid)",
    "field_work_review(uuid, boolean, text)",
    "field_work_assign(uuid, uuid)",
    "field_work_people(uuid[])",
)
_POLICIES = (
    (
        "tasks_field_work_raiser_manager_select",
        "(status::text = 'awaiting_manager_approval' OR manager_decision IS NOT NULL) "
        "AND team_manager_reaches(raised_by_staff_profile_uuid, business_line::text)",
    ),
    (
        "tasks_field_work_assigner_select",
        "status::text = 'awaiting_officer_assignment' "
        "AND field_work_assigner_reaches(business_line::text, lead_uuid)",
    ),
)
_CHECKS = (
    (
        "ck_tasks_manager_decision_shape",
        "(manager_decision IS NULL AND manager_decided_by_staff_profile_uuid IS NULL "
        "AND manager_decided_at IS NULL AND rejection_reason IS NULL) "
        "OR (manager_decision = 'approved' AND manager_decided_by_staff_profile_uuid IS NOT NULL "
        "AND manager_decided_at IS NOT NULL AND rejection_reason IS NULL) "
        "OR (manager_decision = 'rejected' AND manager_decided_by_staff_profile_uuid IS NOT NULL "
        "AND manager_decided_at IS NOT NULL AND rejection_reason IS NOT NULL "
        "AND length(btrim(rejection_reason)) BETWEEN 3 AND 500) "
        "OR (manager_decision = 'skipped' AND manager_decided_by_staff_profile_uuid IS NULL "
        "AND manager_decided_at IS NOT NULL AND rejection_reason IS NULL)",
    ),
    (
        "ck_tasks_field_work_status",
        "CASE status::text "
        "WHEN 'awaiting_manager_approval' THEN manager_decision IS NULL "
        "AND assigned_employee_profile_uuid IS NULL "
        "WHEN 'awaiting_officer_assignment' THEN manager_decision IS NOT NULL "
        "AND manager_decision IN ('approved', 'skipped') "
        "AND assigned_employee_profile_uuid IS NULL AND assignment_due_at IS NOT NULL "
        "WHEN 'rejected' THEN manager_decision IS NOT NULL AND manager_decision = 'rejected' "
        "AND assigned_employee_profile_uuid IS NULL "
        "ELSE manager_decision IS NULL OR manager_decision <> 'rejected' END",
    ),
    (
        "ck_tasks_assigned_by_has_time",
        "assigned_by_staff_profile_uuid IS NULL OR assigned_at IS NOT NULL",
    ),
)

# A manager the chain can wait on: an active Sub Admin whose account can sign
# in and whose access (a legacy Sub Admin has no row) grants team_manager edit
# on the line.
_MANAGER_OK = f"""
CREATE FUNCTION field_work_manager_ok(manager_uuid uuid, target_line text)
RETURNS boolean
LANGUAGE sql
STABLE
{_DEFINER}
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.staff_profiles AS manager
        JOIN public.auth_users AS account ON account.id = manager.auth_user_uuid
        LEFT JOIN public.sub_admin_access AS access
          ON access.staff_profile_uuid = manager.id
        WHERE manager.id = manager_uuid
          AND manager.role::text = 'sub_admin'
          AND manager.status::text = 'active'
          AND account.status::text NOT IN ('suspended', 'soft_deleted')
          AND (
              access.staff_profile_uuid IS NULL
              OR (
                  access.status = 'active'
                  AND EXISTS (
                      SELECT 1
                      FROM jsonb_array_elements(access.grants) AS grant_item
                      WHERE grant_item ->> 'assignment' = 'team_manager'
                        AND (grant_item -> 'actions') ? 'edit'
                        AND grant_item ->> 'business_line' = target_line
                  )
              )
          )
    )
$$
"""

_APPROVER = f"""
CREATE FUNCTION field_work_approver(raiser_uuid uuid, target_line text)
RETURNS uuid
LANGUAGE sql
STABLE
{_DEFINER}
AS $$
    SELECT team.manager_staff_profile_uuid
    FROM public.staff_team_members AS membership
    JOIN public.staff_teams AS team ON team.id = membership.team_uuid
    JOIN public.staff_profiles AS member ON member.id = membership.staff_profile_uuid
    WHERE membership.staff_profile_uuid = raiser_uuid
      AND team.business_line::text = target_line
      AND team.member_role = 'telecaller'
      AND team.archived_at IS NULL
      AND member.role::text = 'telecaller'
      AND public.field_work_manager_ok(team.manager_staff_profile_uuid, target_line)
    LIMIT 1
$$
"""

_ASSIGNING_TEAMS = f"""
CREATE FUNCTION field_work_assigning_teams(target_line text, target_product uuid)
RETURNS SETOF uuid
LANGUAGE sql
STABLE
{_DEFINER}
AS $$
    WITH live AS (
        SELECT team.id AS team_id, member.loan_specialty_id AS specialty
        FROM public.staff_teams AS team
        JOIN public.staff_team_members AS membership ON membership.team_uuid = team.id
        JOIN public.staff_profiles AS member ON member.id = membership.staff_profile_uuid
        WHERE team.business_line::text = target_line
          AND team.member_role = 'employee'
          AND team.archived_at IS NULL
          AND member.role::text = 'employee'
          AND member.status::text = 'active'
          AND member.business_line::text IN (target_line, 'both')
          AND public.field_work_manager_ok(team.manager_staff_profile_uuid, target_line)
    ),
    pool AS (
        SELECT CASE
            WHEN target_line = 'loans' AND target_product IS NOT NULL
                 AND EXISTS (SELECT 1 FROM live WHERE specialty = target_product)
                THEN 'product'
            WHEN target_line = 'loans' AND target_product IS NOT NULL
                 AND EXISTS (SELECT 1 FROM live WHERE specialty IS NULL)
                THEN 'unspecialised'
            ELSE 'all'
        END AS kind
    )
    SELECT DISTINCT live.team_id
    FROM live CROSS JOIN pool
    WHERE pool.kind = 'all'
       OR (pool.kind = 'product' AND live.specialty = target_product)
       OR (pool.kind = 'unspecialised' AND live.specialty IS NULL)
$$
"""

_ASSIGNER_REACHES = f"""
CREATE FUNCTION field_work_assigner_reaches(target_line text, target_lead uuid)
RETURNS boolean
LANGUAGE sql
STABLE
{_DEFINER}
AS $$
    SELECT current_setting('app.role', true) = 'sub_admin'
       AND coalesce(current_setting('app.staff_profile_uuid', true), '') <> ''
       AND target_line IN ('loans', 'real_estate')
       AND public.sub_admin_has_line(
           'team_manager',
           CASE WHEN current_setting('app.team_review', true) = 'true'
                THEN 'review' ELSE 'view' END,
           target_line
       )
       AND EXISTS (
           SELECT 1
           FROM public.staff_teams AS team
           JOIN public.staff_profiles AS manager ON manager.id = team.manager_staff_profile_uuid
           WHERE team.manager_staff_profile_uuid::text
                 = current_setting('app.staff_profile_uuid', true)
             AND manager.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
             AND team.id IN (
                 SELECT public.field_work_assigning_teams(
                     target_line,
                     (SELECT lead.product_id FROM public.leads AS lead WHERE lead.id = target_lead)
                 )
             )
       )
$$
"""

_REVIEW = f"""
CREATE FUNCTION field_work_review(target_task uuid, approve boolean, reason text)
RETURNS text
LANGUAGE plpgsql
{_DEFINER}
AS $$
DECLARE
    task_row public.tasks%ROWTYPE;
    caller uuid := nullif(current_setting('app.staff_profile_uuid', true), '')::uuid;
    product uuid;
    next_status text;
    clean_reason text := nullif(btrim(coalesce(reason, '')), '');
BEGIN
    SELECT * INTO task_row FROM public.tasks WHERE id = target_task FOR UPDATE;
    IF NOT FOUND
       OR caller IS NULL
       OR task_row.raised_by_staff_profile_uuid = caller
       OR NOT team_manager_reaches(
           task_row.raised_by_staff_profile_uuid, task_row.business_line::text
       )
       OR NOT public.sub_admin_has_line('team_manager', 'edit', task_row.business_line::text)
    THEN
        RAISE EXCEPTION 'field work is not in the caller''s approval queue'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF task_row.status::text <> 'awaiting_manager_approval' THEN
        RAISE EXCEPTION 'field work is not awaiting approval'
            USING ERRCODE = 'check_violation';
    END IF;
    IF approve THEN
        SELECT lead.product_id INTO product FROM public.leads AS lead
         WHERE lead.id = task_row.lead_uuid;
        IF EXISTS (
            SELECT 1 FROM public.field_work_assigning_teams(task_row.business_line::text, product)
        ) THEN
            next_status := 'awaiting_officer_assignment';
        ELSE
            next_status := 'unassigned';
        END IF;
        UPDATE public.tasks
           SET status = next_status::public.task_status,
               manager_decision = 'approved',
               manager_decided_by_staff_profile_uuid = caller,
               manager_decided_at = now(),
               assignment_due_at = CASE WHEN next_status = 'awaiting_officer_assignment'
                                        THEN now() + interval '24 hours' END,
               updated_at = now()
         WHERE id = target_task;
        RETURN next_status;
    END IF;
    IF clean_reason IS NULL OR length(clean_reason) NOT BETWEEN 3 AND 500 THEN
        RAISE EXCEPTION 'a rejection needs a reason of 3 to 500 characters'
            USING ERRCODE = 'invalid_parameter_value';
    END IF;
    UPDATE public.tasks
       SET status = 'rejected'::public.task_status,
           manager_decision = 'rejected',
           manager_decided_by_staff_profile_uuid = caller,
           manager_decided_at = now(),
           rejection_reason = clean_reason,
           updated_at = now()
     WHERE id = target_task;
    RETURN 'rejected';
END;
$$
"""

_ASSIGN = f"""
CREATE FUNCTION field_work_assign(target_task uuid, officer uuid)
RETURNS void
LANGUAGE plpgsql
{_DEFINER}
AS $$
DECLARE
    task_row public.tasks%ROWTYPE;
    caller uuid := nullif(current_setting('app.staff_profile_uuid', true), '')::uuid;
    product uuid;
    caller_team uuid;
BEGIN
    SELECT * INTO task_row FROM public.tasks WHERE id = target_task FOR UPDATE;
    IF NOT FOUND OR caller IS NULL OR current_setting('app.role', true) <> 'sub_admin' THEN
        RAISE EXCEPTION 'field work is not in the caller''s assignment queue'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    SELECT lead.product_id INTO product FROM public.leads AS lead
     WHERE lead.id = task_row.lead_uuid;
    SELECT team.id INTO caller_team
      FROM public.staff_teams AS team
      JOIN public.staff_profiles AS manager ON manager.id = team.manager_staff_profile_uuid
     WHERE team.manager_staff_profile_uuid = caller
       AND manager.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
       AND team.id IN (
           SELECT public.field_work_assigning_teams(task_row.business_line::text, product)
       )
     LIMIT 1;
    IF caller_team IS NULL
       OR NOT public.sub_admin_has_line('team_manager', 'edit', task_row.business_line::text)
    THEN
        -- A task already assigned or decided leaves every assigner's queue.
        IF task_row.status::text <> 'awaiting_officer_assignment'
           AND team_manager_reaches(
               task_row.assigned_employee_profile_uuid, task_row.business_line::text
           ) THEN
            RAISE EXCEPTION 'field work is not awaiting an officer'
                USING ERRCODE = 'check_violation';
        END IF;
        RAISE EXCEPTION 'field work is not in the caller''s assignment queue'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF task_row.status::text <> 'awaiting_officer_assignment' THEN
        RAISE EXCEPTION 'field work is not awaiting an officer'
            USING ERRCODE = 'check_violation';
    END IF;
    IF officer IS NULL OR NOT EXISTS (
        SELECT 1
        FROM public.staff_team_members AS membership
        JOIN public.staff_profiles AS member ON member.id = membership.staff_profile_uuid
        WHERE membership.team_uuid = caller_team
          AND membership.staff_profile_uuid = officer
          AND member.role::text = 'employee'
          AND member.status::text = 'active'
          AND member.business_line::text IN (task_row.business_line::text, 'both')
    ) THEN
        RAISE EXCEPTION 'choose an active officer from the caller''s team'
            USING ERRCODE = 'invalid_parameter_value';
    END IF;
    UPDATE public.tasks
       SET assigned_employee_profile_uuid = officer,
           status = 'assigned'::public.task_status,
           assigned_by_staff_profile_uuid = caller,
           assigned_at = now(),
           updated_at = now()
     WHERE id = target_task;
END;
$$
"""

_PEOPLE = f"""
CREATE FUNCTION field_work_people(task_ids uuid[])
RETURNS TABLE(
    task_uuid uuid,
    lead_number bigint,
    product_id uuid,
    requested_by_name text,
    requested_by_code text,
    decided_by_name text,
    decided_by_code text,
    assigned_by_name text,
    assigned_by_code text,
    assigned_to_name text,
    assigned_to_code text
)
LANGUAGE sql
STABLE
{_DEFINER}
AS $$
    WITH actor AS (
        SELECT profile.id, profile.role::text AS role
        FROM public.staff_profiles AS profile
        JOIN public.auth_users AS account ON account.id = profile.auth_user_uuid
        WHERE profile.id::text = current_setting('app.staff_profile_uuid', true)
          AND profile.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
          AND profile.role::text = current_setting('app.role', true)
          AND profile.status::text = 'active'
          AND account.status::text NOT IN ('suspended', 'soft_deleted')
    )
    SELECT t.id,
           lead.lead_number,
           lead.product_id,
           CASE WHEN ru.status::text <> 'soft_deleted'
                THEN nullif(btrim(ru.first_name || ' ' || ru.last_name), '') END,
           CASE WHEN ru.status::text <> 'soft_deleted' THEN raiser.staff_code::text END,
           CASE WHEN du.status::text <> 'soft_deleted'
                THEN nullif(btrim(du.first_name || ' ' || du.last_name), '') END,
           CASE WHEN du.status::text <> 'soft_deleted' THEN decider.staff_code::text END,
           CASE WHEN au.status::text <> 'soft_deleted'
                THEN nullif(btrim(au.first_name || ' ' || au.last_name), '') END,
           CASE WHEN au.status::text <> 'soft_deleted' THEN assigner.staff_code::text END,
           CASE WHEN eu.status::text <> 'soft_deleted'
                THEN nullif(btrim(eu.first_name || ' ' || eu.last_name), '') END,
           CASE WHEN eu.status::text <> 'soft_deleted' THEN officer.staff_code::text END
    FROM public.tasks AS t
    CROSS JOIN actor
    JOIN public.leads AS lead ON lead.id = t.lead_uuid
    LEFT JOIN public.staff_profiles AS raiser ON raiser.id = t.raised_by_staff_profile_uuid
    LEFT JOIN public.auth_users AS ru ON ru.id = raiser.auth_user_uuid
    LEFT JOIN public.staff_profiles AS decider
      ON decider.id = t.manager_decided_by_staff_profile_uuid
    LEFT JOIN public.auth_users AS du ON du.id = decider.auth_user_uuid
    LEFT JOIN public.staff_profiles AS assigner ON assigner.id = t.assigned_by_staff_profile_uuid
    LEFT JOIN public.auth_users AS au ON au.id = assigner.auth_user_uuid
    LEFT JOIN public.staff_profiles AS officer ON officer.id = t.assigned_employee_profile_uuid
    LEFT JOIN public.auth_users AS eu ON eu.id = officer.auth_user_uuid
    WHERE t.id = ANY(task_ids)
      AND (
          (actor.role = 'telecaller'
           AND t.raised_by_staff_profile_uuid = actor.id
           AND t.business_line::text = current_setting('app.business_line', true))
          OR (actor.role = 'employee'
              AND t.assigned_employee_profile_uuid = actor.id
              AND t.business_line::text = current_setting('app.business_line', true))
          OR (actor.role = 'sub_admin' AND (
              ((t.status::text = 'awaiting_manager_approval' OR t.manager_decision IS NOT NULL)
               AND team_manager_reaches(t.raised_by_staff_profile_uuid, t.business_line::text))
              OR team_manager_reaches(t.assigned_employee_profile_uuid, t.business_line::text)
              OR team_manager_reaches_lead_holder(t.lead_uuid, t.business_line::text)
              OR (t.status::text = 'awaiting_officer_assignment'
                  AND field_work_assigner_reaches(t.business_line::text, t.lead_uuid))
          ))
      )
$$
"""


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for value in TASK_STATUSES:
            op.execute(f"ALTER TYPE task_status ADD VALUE IF NOT EXISTS '{value}'")
        for value in AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{value}'")
        for value in NOTIFICATION_TYPES:
            op.execute(f"ALTER TYPE notification_type ADD VALUE IF NOT EXISTS '{value}'")

    op.add_column("tasks", sa.Column("manager_decision", sa.String(12), nullable=True))
    op.add_column(
        "tasks",
        sa.Column(
            "manager_decided_by_staff_profile_uuid",
            sa.UUID(),
            sa.ForeignKey("staff_profiles.id", name="fk_tasks_manager_decided_by"),
            nullable=True,
        ),
    )
    op.add_column(
        "tasks", sa.Column("manager_decided_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("tasks", sa.Column("rejection_reason", sa.String(500), nullable=True))
    op.add_column(
        "tasks", sa.Column("assignment_due_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "tasks",
        sa.Column(
            "assigned_by_staff_profile_uuid",
            sa.UUID(),
            sa.ForeignKey("staff_profiles.id", name="fk_tasks_assigned_by"),
            nullable=True,
        ),
    )
    op.add_column("tasks", sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_tasks_manager_decision",
        "tasks",
        "manager_decision IS NULL OR manager_decision IN ('approved', 'rejected', 'skipped')",
    )
    for name, predicate in _CHECKS:
        op.create_check_constraint(name, "tasks", predicate)
    op.execute(
        "CREATE INDEX ix_tasks_field_work_pending ON tasks (status, assignment_due_at) "
        "WHERE status IN ('awaiting_manager_approval'::task_status, "
        "'awaiting_officer_assignment'::task_status)"
    )

    for sql in (_MANAGER_OK, _APPROVER, _ASSIGNING_TEAMS, _ASSIGNER_REACHES):
        op.execute(sql)
    for sql in (_REVIEW, _ASSIGN, _PEOPLE):
        op.execute(sql)
    for function in (*_INTERNAL_FUNCTIONS, *_API_FUNCTIONS):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")
    for function in _API_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO api_user")

    for name, predicate in _POLICIES:
        op.execute(f"CREATE POLICY {name} ON tasks FOR SELECT USING ({predicate})")


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM tasks
                WHERE status::text IN (
                    'awaiting_manager_approval', 'awaiting_officer_assignment', 'rejected'
                )
            ) THEN
                RAISE EXCEPTION
                    'field-work tasks are awaiting approval, awaiting an officer or rejected; '
                    'decide, assign or cancel them before downgrading f238a2b3c4e6';
            END IF;
        END
        $$
        """
    )
    for name, _predicate in reversed(_POLICIES):
        op.execute(f"DROP POLICY IF EXISTS {name} ON tasks")
    for function in reversed((*_INTERNAL_FUNCTIONS, *_API_FUNCTIONS)):
        op.execute(f"DROP FUNCTION IF EXISTS {function}")
    op.execute("DROP INDEX IF EXISTS ix_tasks_field_work_pending")
    for name, _predicate in reversed(_CHECKS):
        op.drop_constraint(name, "tasks", type_="check")
    op.drop_constraint("ck_tasks_manager_decision", "tasks", type_="check")
    for column in (
        "assigned_at",
        "assigned_by_staff_profile_uuid",
        "assignment_due_at",
        "rejection_reason",
        "manager_decided_at",
        "manager_decided_by_staff_profile_uuid",
        "manager_decision",
    ):
        op.drop_column("tasks", column)
