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
- ``tasks_team_manager_raised_select``: a field task is readable when a
  Telecaller the caller manages raised it, in the task's line. This mirrors
  the Telecaller's own branch of ``tasks_rls`` (tasks they raised), as
  ``lead_activities_team_manager_select`` mirrors their own calls. Policies
  that key on a task (``task_documents``, ``task_feedback_media``,
  ``contact_share_links``, ``team_work_notes``) name their reader explicitly,
  so documents, visit media and share links stay closed to the manager.

``team_manager_reaches`` answers only for the caller's own active Sub Admin
profile, a live team, a member of the team's role and the given line. Existing
policies (``loan_txn_history_rls``, ``tasks_rls``, ``tasks_team_manager_select``
and the restrictive ``delegated_admin_line``) are unchanged, and no grant is
added: managers keep no INSERT, UPDATE or DELETE path.

Rollback drops both policies.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f230a2b3c4de"
down_revision: str | Sequence[str] | None = "f229a2b3c4dd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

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
        "tasks_team_manager_raised_select",
        "tasks",
        "team_manager_reaches(raised_by_staff_profile_uuid, business_line::text)",
    ),
)


def upgrade() -> None:
    for name, table, predicate in _POLICIES:
        op.execute(f"CREATE POLICY {name} ON {table} FOR SELECT USING ({predicate})")


def downgrade() -> None:
    for name, table, _predicate in reversed(_POLICIES):
        op.execute(f"DROP POLICY IF EXISTS {name} ON {table}")
