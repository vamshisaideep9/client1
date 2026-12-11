"""A Team Manager reads the transactions and field tasks of a team lead.

Revision ID: f230a2b3c4de
Revises: f229a2b3c4dd

Client feedback round 5, item 13: My team -> Work -> lead details shows every
loan application with its transaction history and the lead's field tasks, as
the lead's Telecaller sees them. The manager reads on their own request
session, so these two SELECT-only policies are the boundary:

- ``loan_txn_history_team_manager_select``: a transaction is readable when its
  loan application's lead is held by a Telecaller the caller manages in that
  lead's line (``team_manager_reaches``), the same rule as
  ``loan_applications_team_manager_select`` (e4f6a8c0b2d5). The application
  and lead must be in the transaction's line. A manager who reaches the lead
  only through an Employee's task on it gets nothing, matching the
  ``team_lead_signals`` rule ("transactions only through the lead's own
  Telecaller, never through a task", f1b3d5a7c9e2).
- ``tasks_team_manager_lead_select``: a field task is readable when its lead,
  in the task's line, is held by a Telecaller the caller manages: the same
  lead-holder reach (``_REACH_LEAD``) as every other manager lead policy in
  e4f6a8c0b2d5. It follows the lead, not who raised the task, so a lead moved
  to another team takes its tasks out of the first manager's view. Policies
  that key on a task (``task_documents``, ``task_feedback_media``,
  ``contact_share_links``, ``team_work_notes``) name their reader explicitly,
  so documents, visit media and share links stay closed to the manager.

The task rule cannot read ``leads`` inline: ``leads_team_manager_task_select``
already reads ``tasks``, and PostgreSQL rejects the pair as infinite policy
recursion on every lead and task query. So the lead lookup runs in
``team_manager_reaches_lead_holder(lead, line)``, a SECURITY DEFINER helper
like ``team_manager_reaches`` and ``team_manager_reaches_lead`` (b2d4f6a8c0e1):
fixed ``search_path``, not executable by PUBLIC, EXECUTE for ``api_user``
only. It answers true only when the lead is in the given line and its holder
is reached by the caller's own teams, which that caller can already see
through ``leads_team_manager_select``, so it reveals nothing new. Unlike
``team_manager_reaches_lead`` it has no Employee-task branch.

``team_manager_reaches`` answers only for the caller's own active Sub Admin
profile, a live team, a member of the team's role and the given line. Existing
policies (``loan_txn_history_rls``, ``tasks_rls``, ``tasks_team_manager_select``
and the restrictive ``delegated_admin_line``) are unchanged, and no table grant
is added: managers keep no INSERT, UPDATE or DELETE path.

Rollback drops both policies, then the helper.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f230a2b3c4de"
down_revision: str | Sequence[str] | None = "f229a2b3c4dd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp"
_HOLDER_FN = "team_manager_reaches_lead_holder(uuid, text)"

_POLICIES: tuple[tuple[str, str, str], ...] = (
    (
        "loan_txn_history_team_manager_select",
        "loan_txn_history",
        "EXISTS ("
        "SELECT 1 FROM public.loan_applications AS application "
        "JOIN public.leads AS reached ON reached.id = application.lead_uuid "
        "WHERE application.id = loan_txn_history.loan_application_uuid "
        "AND application.business_line = loan_txn_history.business_line "
        "AND reached.business_line = loan_txn_history.business_line "
        "AND team_manager_reaches(reached.assigned_telecaller_profile_uuid, "
        "reached.business_line::text))",
    ),
    (
        "tasks_team_manager_lead_select",
        "tasks",
        "lead_uuid IS NOT NULL "
        "AND team_manager_reaches_lead_holder(lead_uuid, business_line::text)",
    ),
)


def upgrade() -> None:
    op.execute(
        f"""
        CREATE FUNCTION team_manager_reaches_lead_holder(
            target_lead_uuid uuid, target_line text
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        {_DEFINER}
        AS $$
            SELECT EXISTS (
                SELECT 1
                FROM public.leads AS reached
                WHERE reached.id = target_lead_uuid
                  AND reached.business_line::text = target_line
                  AND team_manager_reaches(
                      reached.assigned_telecaller_profile_uuid,
                      reached.business_line::text
                  )
            )
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {_HOLDER_FN} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_HOLDER_FN} TO api_user")
    for name, table, predicate in _POLICIES:
        op.execute(f"CREATE POLICY {name} ON {table} FOR SELECT USING ({predicate})")


def downgrade() -> None:
    for name, table, _predicate in reversed(_POLICIES):
        op.execute(f"DROP POLICY IF EXISTS {name} ON {table}")
    op.execute(f"DROP FUNCTION IF EXISTS {_HOLDER_FN}")
