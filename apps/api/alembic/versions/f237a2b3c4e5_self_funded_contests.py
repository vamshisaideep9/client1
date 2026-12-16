"""Self-funded Team Manager contests.

Revision ID: f237a2b3c4e5
Revises: f236a2b3c4e4

Client feedback round 6: "Contests will be either self (Managers) or company.
For self-registered contests, Team Managers can create contests for their team
with their own winning prizes like team lunch etc. If they opt for a self
contest, the company won't pay anything for that contest. If a Team Manager
creates a self contest it needs Admin approval. [It] shouldn't be considered a
company fund and shouldn't reflect in their salary slips."

``contests`` gains:

- ``funding`` ``company`` | ``self``, NOT NULL, default ``company`` (every
  existing contest is a company contest and behaves exactly as before);
- ``team_ids`` ``uuid[]``: for a self-funded contest only, the 1–20 teams of
  the organising Team Manager that take part (no FK on an array, like
  ``team_banners.team_ids``; scoring re-checks each team's manager, line, member
  role and archive state live).

``ck_contests_funding_shape``: a company contest has no ``team_ids``. A
self-funded contest is a team contest with item prizes only: no cash amount of
any kind, no budget cap, no manager item (the organiser runs the teams and
cannot win their own contest), a member item with no estimated value, and 1–20
team ids. Admin approval is unchanged (pending_approval -> a platform Admin who
is not the maker, ``ck_contests_checker_not_maker``).

Money exclusion backstop: ``trg_contest_results_self_funded_no_money`` refuses
any ``contest_results`` row of a self-funded contest that carries a cash prize,
a payout, a payout ledger row or a payroll item, so a self-funded prize can
never reach Payouts, a payment run or a payslip even if a service query were
wrong. (Item results already cannot carry cash:
``ck_contest_results_item_has_no_cash``.)

RLS (``contests``; grants unchanged, api_user already has table-level SELECT,
INSERT, UPDATE and DELETE):

- ``contests_select``: company contests keep their readers (platform Admin, any
  Sub Admin, participants of the role on their line once approved). A
  self-funded contest is read by the platform Admin, its maker, and through
  ``contest_team_reach(team_ids)`` the current manager or a member (once
  approved, as before) of one of its teams. Other Sub Admins and other teams'
  members no longer see it.
- ``contests_insert`` / ``contests_update``: a self-funded row needs
  ``contest_manages_all_teams(team_ids, line, member role)``: the caller is a
  Sub Admin whose own staff profile manages every listed, unarchived team on
  the contest's line and member role. A maker may still cancel without it.
- Both functions are owner-privileged (they read ``staff_teams`` and
  ``staff_team_members`` regardless of the caller's RLS), take ``search_path``
  pinned, are revoked from PUBLIC with EXECUTE to api_user, and only ever answer
  for the caller's own staff profile.

Rollback refuses while a self-funded contest exists (the older API would treat
it as a company contest), then restores the previous policies and drops the
trigger, functions, CHECK and columns.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f237a2b3c4e5"
down_revision: str | None = "f236a2b3c4e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PLATFORM_ADMIN = (
    "(current_setting('app.platform_scope', true) = 'true' "
    "AND current_setting('app.role', true) = 'admin')"
)
_SUB_ADMIN = "(current_setting('app.role', true) = 'sub_admin')"
_MAKER = (
    "(current_setting('app.role', true) = 'sub_admin' "
    "AND created_by_uuid::text = current_setting('app.auth_user_uuid', true))"
)
_PARTICIPANT_CONTESTS = """
(
    status IN ('approved', 'live', 'ended', 'finalized')
    AND business_line::text = current_setting('app.business_line', true)
    AND (
        (audience = current_setting('app.role', true)
            AND current_setting('app.role', true) IN ('agent', 'telecaller', 'employee'))
        OR (audience = 'team'
            AND team_member_role = current_setting('app.role', true)
            AND current_setting('app.role', true) IN ('telecaller', 'employee'))
    )
)
"""
_MANAGES_ALL = "contest_manages_all_teams(team_ids, business_line::text, team_member_role)"

_FUNDING_SHAPE = (
    "(funding = 'company' AND team_ids IS NULL) "
    "OR (funding = 'self' AND audience = 'team' AND prize_kind = 'item' "
    "AND prize_paise IS NULL AND manager_prize_paise IS NULL AND member_prize_paise IS NULL "
    "AND budget_cap_paise IS NULL AND manager_item_prize IS NULL "
    "AND member_item_prize IS NOT NULL "
    "AND coalesce(jsonb_typeof(member_item_prize -> 'estimated_value_paise'), 'null') = 'null' "
    "AND team_ids IS NOT NULL AND cardinality(team_ids) BETWEEN 1 AND 20 "
    "AND array_position(team_ids, NULL) IS NULL)"
)

_OLD_SELECT = f"{_PLATFORM_ADMIN} OR {_SUB_ADMIN} OR {_PARTICIPANT_CONTESTS}"
_NEW_SELECT = f"""
{_PLATFORM_ADMIN}
OR (funding = 'company' AND ({_SUB_ADMIN} OR {_PARTICIPANT_CONTESTS}))
OR (funding = 'self' AND (
    {_MAKER}
    OR ({_SUB_ADMIN} AND contest_team_reach(team_ids))
    OR ({_PARTICIPANT_CONTESTS} AND contest_team_reach(team_ids))
))
"""


def _policies(select_using: str, *, self_funding: bool) -> None:
    managed = f" AND (funding = 'company' OR {_MANAGES_ALL})" if self_funding else ""
    managed_unless_cancel = (
        f" AND (funding = 'company' OR status = 'cancelled' OR {_MANAGES_ALL})"
        if self_funding
        else ""
    )
    op.execute(f"CREATE POLICY contests_select ON contests FOR SELECT USING ({select_using})")
    op.execute(
        f"""
        CREATE POLICY contests_insert ON contests
        FOR INSERT
        WITH CHECK ({_MAKER} AND status = 'draft' AND checker_uuid IS NULL{managed})
        """
    )
    op.execute(
        f"""
        CREATE POLICY contests_update ON contests
        FOR UPDATE
        USING ({_MAKER} AND status IN ('draft', 'pending_approval', 'rejected'))
        WITH CHECK (
            {_MAKER}
            AND status IN ('draft', 'pending_approval', 'cancelled')
            AND checker_uuid IS NULL{managed_unless_cancel}
        )
        """
    )


def _drop_policies() -> None:
    for policy in ("contests_update", "contests_insert", "contests_select"):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON contests")


def upgrade() -> None:
    op.add_column(
        "contests",
        sa.Column("funding", sa.String(length=8), server_default="company", nullable=False),
    )
    op.add_column(
        "contests", sa.Column("team_ids", postgresql.ARRAY(postgresql.UUID()), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_contests_funding"), "contests", "funding IN ('company', 'self')"
    )
    op.create_check_constraint(op.f("ck_contests_funding_shape"), "contests", _FUNDING_SHAPE)
    # The approval queue and the money paths filter on funding.
    op.create_index(
        "ix_contests_self_funded",
        "contests",
        ["created_by_uuid"],
        postgresql_where=sa.text("funding = 'self'"),
    )

    op.execute(
        """
        CREATE FUNCTION contest_team_reach(wanted_ids uuid[])
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
            SELECT coalesce(current_setting('app.staff_profile_uuid', true), '') <> ''
               AND wanted_ids IS NOT NULL
               AND EXISTS (
                   SELECT 1
                   FROM public.staff_teams AS t
                   WHERE t.id = ANY (wanted_ids)
                     AND t.archived_at IS NULL
                     AND (
                         (current_setting('app.role', true) = 'sub_admin'
                          AND t.manager_staff_profile_uuid::text
                              = current_setting('app.staff_profile_uuid', true))
                         OR (current_setting('app.role', true) IN ('telecaller', 'employee')
                             AND EXISTS (
                                 SELECT 1
                                 FROM public.staff_team_members AS m
                                 WHERE m.team_uuid = t.id
                                   AND m.staff_profile_uuid::text
                                       = current_setting('app.staff_profile_uuid', true)
                             ))
                     )
               )
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION contest_team_reach(uuid[]) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION contest_team_reach(uuid[]) TO api_user")

    op.execute(
        """
        CREATE FUNCTION contest_manages_all_teams(
            wanted_ids uuid[], wanted_line text, wanted_role text
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
            SELECT current_setting('app.role', true) = 'sub_admin'
               AND coalesce(current_setting('app.staff_profile_uuid', true), '') <> ''
               AND wanted_ids IS NOT NULL
               AND cardinality(wanted_ids) > 0
               AND NOT EXISTS (
                   SELECT 1
                   FROM unnest(wanted_ids) AS wanted(id)
                   WHERE NOT EXISTS (
                       SELECT 1
                       FROM public.staff_teams AS t
                       JOIN public.staff_profiles AS manager
                         ON manager.id = t.manager_staff_profile_uuid
                       WHERE t.id = wanted.id
                         AND t.archived_at IS NULL
                         AND t.business_line::text = wanted_line
                         AND t.member_role = wanted_role
                         AND t.manager_staff_profile_uuid::text
                             = current_setting('app.staff_profile_uuid', true)
                         AND manager.auth_user_uuid::text
                             = current_setting('app.auth_user_uuid', true)
                         AND manager.role::text = 'sub_admin'
                         AND manager.status::text = 'active'
                   )
               )
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION contest_manages_all_teams(uuid[], text, text) FROM PUBLIC")
    op.execute(
        "GRANT EXECUTE ON FUNCTION contest_manages_all_teams(uuid[], text, text) TO api_user"
    )

    _drop_policies()
    _policies(_NEW_SELECT, self_funding=True)

    op.execute(
        """
        CREATE FUNCTION contest_results_self_funded_no_money()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        BEGIN
            IF (NEW.prize_paise <> 0 OR NEW.payout_uuid IS NOT NULL
                OR NEW.payout_txn_uuid IS NOT NULL OR NEW.payroll_item_id IS NOT NULL)
               AND EXISTS (
                   SELECT 1 FROM public.contests AS c
                   WHERE c.id = NEW.contest_uuid AND c.funding = 'self'
               )
            THEN
                RAISE EXCEPTION 'A self-funded contest prize is never paid by the company'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_contest_results_self_funded_no_money "
        "BEFORE INSERT OR UPDATE ON contest_results "
        "FOR EACH ROW EXECUTE FUNCTION contest_results_self_funded_no_money()"
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM contests WHERE funding = 'self') THEN
                RAISE EXCEPTION 'Cannot downgrade while self-funded contests exist';
            END IF;
        END $$;
        """
    )
    op.execute("DROP TRIGGER IF EXISTS trg_contest_results_self_funded_no_money ON contest_results")
    op.execute("DROP FUNCTION IF EXISTS contest_results_self_funded_no_money()")
    _drop_policies()
    _policies(_OLD_SELECT, self_funding=False)
    op.execute("DROP FUNCTION IF EXISTS contest_manages_all_teams(uuid[], text, text)")
    op.execute("DROP FUNCTION IF EXISTS contest_team_reach(uuid[])")
    op.drop_index("ix_contests_self_funded", table_name="contests")
    op.drop_constraint(op.f("ck_contests_funding_shape"), "contests", type_="check")
    op.drop_constraint(op.f("ck_contests_funding"), "contests", type_="check")
    op.drop_column("contests", "team_ids")
    op.drop_column("contests", "funding")
