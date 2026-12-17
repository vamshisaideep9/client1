"""Contests (CS-027): authoring, maker-checker review and lifecycle commands.

Authoring runs on the caller's request session under RLS: only a Sub Admin
inserts, and only the maker edits, submits, withdraws, cancels or deletes
their own contest while it is a draft, awaiting review or rejected (the
``contests_*`` policies enforce the same). Admin commands (approve, reject)
run on the bypass session with a row lock, like ``services/banners.py``:
the reviewer is never the maker (checked here and by
``ck_contests_checker_not_maker``).

Dates are inclusive India Standard Time calendar days. A contest may not be
submitted or approved once its start date has passed, so its window never
predates its approval.

Round 6, self-funded contests: a Team Manager (a Sub Admin holding the Team
Manager assignment for the department, or on legacy unrestricted access) may
author a contest for some of the teams they manage, with item prizes they give
themselves. Who may do so, and that they manage every chosen team, is decided
here from live records (the request's live access record and ``staff_teams``),
re-checked at submission and approval, and enforced again by the
``contests_insert`` / ``contests_update`` policies. It goes through the same
Admin approval. The company pays nothing for it: the money paths exclude it at
their source queries and ``trg_contest_results_self_funded_no_money`` refuses
any cash, payout or payroll link on its results.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.session as db_session
from app.core.deps import CurrentUser
from app.models.audit_log import AuditAction
from app.models.contest import Contest, ContestFunding, ContestStatus
from app.models.loan import Bank, LoanType
from app.models.notification import Notification, NotificationType
from app.models.profile import ProfileStatus, StaffProfile, StaffRole, SubAdminAccessProfile
from app.models.staff_team import StaffTeam
from app.models.user import User, UserStatus
from app.schemas.contests import (
    ContestAdminUpdate,
    ContestAuthoringOptions,
    ContestAuthoringTeam,
    ContestCriteria,
    ContestDefinition,
    ContestRead,
    ContestTeamRead,
    checked_criteria,
    definition_issues,
)
from app.schemas.field_issues import FieldIssue
from app.services.admin_notify import notify_admins
from app.services.audit_log import record as record_audit
from app.services.notifications import emit_notification

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")

_EDITABLE = (ContestStatus.DRAFT.value, ContestStatus.REJECTED.value)
_MAKER_CANCELLABLE = (
    ContestStatus.DRAFT.value,
    ContestStatus.PENDING_APPROVAL.value,
    ContestStatus.REJECTED.value,
)
_ADMIN_EDITABLE = (
    ContestStatus.PENDING_APPROVAL.value,
    ContestStatus.APPROVED.value,
    ContestStatus.LIVE.value,
)
_ITEM_PRIZES = ("item_prize", "manager_item_prize", "member_item_prize")
_LIVE_TEXT = {"title", "description", "terms", "ends_on", "end_time"}


class ContestError(Exception):
    """Base for contest service errors; the router maps subclasses to HTTP.

    ``issues`` places the error at request fields; the router then answers
    with a 422 whose ``detail`` lists each issue at its ``body`` location.
    """

    def __init__(self, message: str = "", *, issues: Sequence[FieldIssue] = ()) -> None:
        super().__init__(message or (issues[0].message if issues else ""))
        self.issues: tuple[FieldIssue, ...] = tuple(issues)


class ContestNotFound(ContestError):
    pass


class ContestNotOwned(ContestError):
    """Only the Sub Admin who created the contest may change it."""


class ContestStateError(ContestError):
    """The command does not apply to the contest's current status."""


class ContestMakerChecker(ContestError):
    """The reviewer is the maker."""


class ContestInvalid(ContestError):
    """The definition refers to something that does not exist or is out of date."""


class ContestForbidden(ContestError):
    """The caller may not author this kind of contest (a self-funded contest
    by someone who is not a Team Manager)."""


LINES = ("loans", "real_estate")
_SELF = ContestFunding.SELF.value
_NOT_TEAM_MANAGER = "Only a Team Manager can create a self-funded contest for their teams."
_TEAMS_CHANGED = (
    "You no longer manage every team in this contest. Edit it and choose your current teams."
)
_SELF_ONLY = "Your access lets you create self-funded contests for your own teams only."
_SELF_AUDIENCE_LOCKED = "Only the organiser can change who takes part in a self-funded contest."


def today_ist(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(IST).date()


def parse_criteria(contest: Contest) -> ContestCriteria:
    """The stored grammar, re-parsed and re-checked (fail closed on anything
    unexpected)."""
    return checked_criteria(contest.criteria)


def _definition_values(definition: ContestDefinition) -> dict:
    return {
        "title": definition.title,
        "description": definition.description or None,
        "terms": definition.terms or None,
        "business_line": definition.business_line,
        "audience": definition.audience.value,
        "team_member_role": (
            definition.team_member_role.value if definition.team_member_role else None
        ),
        "metric": definition.metric.value,
        "criteria": definition.criteria.model_dump(mode="json"),
        "criteria_version": definition.criteria.version,
        "win_mode": definition.win_mode.value,
        "top_n": definition.top_n,
        "prize_paise": definition.prize_paise,
        "manager_prize_paise": definition.manager_prize_paise,
        "member_prize_paise": definition.member_prize_paise,
        "member_min_contribution": definition.member_min_contribution,
        "budget_cap_paise": definition.budget_cap_paise,
        "starts_on": definition.starts_on,
        "ends_on": definition.ends_on,
        "start_time": definition.start_time,
        "end_time": definition.end_time,
        "prize_kind": definition.prize_kind.value,
        **{
            field: getattr(definition, field).model_dump() if getattr(definition, field) else None
            for field in _ITEM_PRIZES
        },
        "funding": definition.funding.value,
        "team_ids": list(definition.team_ids) if definition.team_ids is not None else None,
    }


def _stored_definition(contest: Contest) -> ContestDefinition:
    return ContestDefinition.model_validate(contest, from_attributes=True)


async def _reference_issues(db: AsyncSession, criteria: ContestCriteria) -> list[FieldIssue]:
    """Loan types and banks named in the criteria must exist."""
    if criteria.loans is None:
        return []
    issues: list[FieldIssue] = []
    if criteria.loans.loan_type_ids:
        found = set(
            await db.scalars(
                select(LoanType.id).where(LoanType.id.in_(criteria.loans.loan_type_ids))
            )
        )
        if found != set(criteria.loans.loan_type_ids):
            issues.append(
                FieldIssue(
                    ("criteria", "loans", "loan_type_ids"), "A chosen loan product does not exist."
                )
            )
    if criteria.loans.bank_ids:
        found = set(await db.scalars(select(Bank.id).where(Bank.id.in_(criteria.loans.bank_ids))))
        if found != set(criteria.loans.bank_ids):
            issues.append(
                FieldIssue(("criteria", "loans", "bank_ids"), "A chosen bank does not exist.")
            )
    return issues


def team_manager_lines(actor: CurrentUser) -> frozenset[str]:
    """Departments in which the caller acts as a Team Manager, from the live
    access record ``get_current_user`` loads on every request: a Sub Admin on
    legacy unrestricted access holds both (as the My team routes allow); a
    scoped Sub Admin needs an active Team Manager assignment for the line."""
    if actor.role != "sub_admin" or actor.staff_profile_uuid is None:
        return frozenset()
    if actor.sub_admin_access is None:
        return frozenset(LINES)
    return actor.sub_admin_access.lines_for("team_manager", "view")


async def _managed_teams(
    db: AsyncSession, staff_profile_uuid: uuid.UUID, lines: frozenset[str]
) -> list[StaffTeam]:
    """The caller's own unarchived teams on ``lines`` (``staff_teams_select``
    lets a Sub Admin read exactly the teams they manage)."""
    if not lines:
        return []
    return list(
        await db.scalars(
            select(StaffTeam)
            .where(
                StaffTeam.manager_staff_profile_uuid == staff_profile_uuid,
                StaffTeam.archived_at.is_(None),
                StaffTeam.business_line.in_(sorted(lines)),
            )
            .order_by(StaffTeam.name, StaffTeam.id)
        )
    )


async def authoring_options(db: AsyncSession, actor: CurrentUser) -> ContestAuthoringOptions:
    lines = team_manager_lines(actor)
    teams = (
        await _managed_teams(db, actor.staff_profile_uuid, lines)
        if actor.staff_profile_uuid
        else []
    )
    return ContestAuthoringOptions(
        company_funding=not is_scoped_author(actor),
        self_funding=bool(teams),
        teams=[
            ContestAuthoringTeam(
                id=team.id,
                name=team.name,
                business_line=team.business_line,
                member_role=team.member_role,
            )
            for team in teams
        ],
    )


async def _self_funding_issues(
    db: AsyncSession, actor: CurrentUser, definition: ContestDefinition
) -> list[FieldIssue]:
    """Server-side authority for a self-funded definition. Never trusts the
    request's team list: every id must be a live team the caller manages on
    the contest's line for its member role. Raises for a caller who is not a
    Team Manager at all."""
    lines = team_manager_lines(actor)
    if not lines:
        raise ContestForbidden(_NOT_TEAM_MANAGER)
    if definition.business_line not in lines:
        return [FieldIssue(("business_line",), "You are not a Team Manager in this department.")]
    if not definition.team_ids or definition.team_member_role is None:
        return []
    teams = await _managed_teams(
        db, actor.staff_profile_uuid, frozenset({definition.business_line})
    )
    allowed = {team.id for team in teams if team.member_role == definition.team_member_role.value}
    if not set(definition.team_ids) <= allowed:
        return [
            FieldIssue(
                ("team_ids",), "Choose teams you manage in this department for these members."
            )
        ]
    return []


async def _authoring_issues(
    db: AsyncSession, actor: CurrentUser, definition: ContestDefinition
) -> list[FieldIssue]:
    if definition.funding == ContestFunding.COMPANY and is_scoped_author(actor):
        raise ContestForbidden(_SELF_ONLY)
    authority = (
        await _self_funding_issues(db, actor, definition)
        if definition.funding == ContestFunding.SELF
        else []
    )
    return (
        definition_issues(definition) + authority + await _reference_issues(db, definition.criteria)
    )


async def _still_runs_teams(db: AsyncSession, actor: CurrentUser, contest: Contest) -> bool:
    """The maker of a self-funded contest still manages every team in it."""
    if contest.business_line not in team_manager_lines(actor) or not contest.team_ids:
        return False
    teams = await _managed_teams(db, actor.staff_profile_uuid, frozenset({contest.business_line}))
    allowed = {team.id for team in teams if team.member_role == contest.team_member_role}
    return set(contest.team_ids) <= allowed


async def _maker_still_runs_teams(session: AsyncSession, contest: Contest) -> bool:
    """Approval re-check on the bypass session, from the maker's live records:
    an active Sub Admin account and profile, the Team Manager assignment for
    the line (or legacy unrestricted access), and every team still theirs."""
    maker = await session.scalar(
        select(StaffProfile)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.auth_user_uuid == contest.created_by_uuid,
            StaffProfile.role == StaffRole.SUB_ADMIN,
            StaffProfile.status == ProfileStatus.ACTIVE,
            User.status.notin_((UserStatus.SUSPENDED, UserStatus.SOFT_DELETED)),
        )
    )
    if maker is None or not contest.team_ids:
        return False
    access = await session.get(SubAdminAccessProfile, maker.id, populate_existing=True)
    if access is not None:
        held = access.status == "active" and any(
            grant.get("assignment") == "team_manager"
            and grant.get("business_line") == contest.business_line
            and "view" in (grant.get("actions") or ())
            for grant in access.grants or []
        )
        if not held:
            return False
    found = await session.scalar(
        select(func.count())
        .select_from(StaffTeam)
        .where(
            StaffTeam.id.in_(contest.team_ids),
            StaffTeam.manager_staff_profile_uuid == maker.id,
            StaffTeam.archived_at.is_(None),
            StaffTeam.business_line == contest.business_line,
            StaffTeam.member_role == contest.team_member_role,
        )
    )
    return found == len(set(contest.team_ids))


def _require_valid(issues: list[FieldIssue]) -> None:
    """The authoring backstop: nothing with an issue is stored, and every
    issue goes back at the field it belongs to."""
    if issues:
        raise ContestInvalid(issues=issues)


def revalidate(contest: Contest) -> ContestCriteria:
    """Re-check a stored contest before it moves forward."""
    try:
        definition = _stored_definition(contest)
    except ValueError as exc:
        raise ContestInvalid("The contest rules are no longer valid. Edit and resubmit.") from exc
    if definition_issues(definition):
        raise ContestInvalid("The contest rules are no longer valid. Edit and resubmit.")
    return definition.criteria


def _require_future_start(contest: Contest) -> None:
    from app.services.contest_scoring import ContestWindow

    now = datetime.now(UTC)
    window = ContestWindow.of(contest)
    # Older all-day contests historically allowed same-day submission and approval.
    custom_window = contest.start_time != time.min or contest.end_time != time(23, 59)
    if contest.starts_on < today_ist(now):
        raise ContestStateError("The start date has passed. Choose new dates and resubmit.")
    if now >= window.end or (now > window.start and custom_window):
        raise ContestStateError("The start time has passed. Choose a new start and resubmit.")


def _past_start_issue(definition: ContestDefinition, now: datetime) -> FieldIssue:
    """A proposed start that has passed, at the date or, on today, the time."""
    if definition.starts_on < today_ist(now):
        return FieldIssue(("starts_on",), "The start date has passed. Choose today or later.")
    return FieldIssue(("start_time",), "Choose a start time that has not passed.")


async def _audit(
    db: AsyncSession,
    contest: Contest,
    action: AuditAction,
    *,
    actor_uuid: uuid.UUID | None,
    actor_role: str | None,
    detail: dict | None = None,
) -> None:
    await record_audit(
        db,
        action=action,
        entity_type="contest",
        entity_uuid=contest.id,
        actor_uuid=actor_uuid,
        actor_role=actor_role,
        business_line=contest.business_line,
        detail={
            "status": contest.status,
            "audience": contest.audience,
            "funding": contest.funding,
            **({"team_count": len(contest.team_ids or [])} if contest.funding == _SELF else {}),
            **(detail or {}),
        },
    )


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------


async def display_names(user_ids: set[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    """First name and last name of staff actors, read on the bypass session.

    A Sub Admin cannot read another account's row under ``auth_users`` RLS,
    yet the maker and checker names belong on a contest. Only the two name
    columns are selected.
    """
    ids = {value for value in user_ids if value is not None}
    if not ids:
        return {}
    async with db_session.AsyncSessionLocal() as session:
        rows = await session.execute(
            select(User.id, User.first_name, User.last_name).where(User.id.in_(ids))
        )
        return {
            row.id: " ".join(part for part in (row.first_name, row.last_name) if part).strip()
            for row in rows
        }


async def team_names(team_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Names of a self-funded contest's teams, read on the bypass session (an
    Admin or a participant cannot read ``staff_teams`` under RLS). Names only."""
    if not team_ids:
        return {}
    async with db_session.AsyncSessionLocal() as session:
        rows = await session.execute(
            select(StaffTeam.id, StaffTeam.name).where(StaffTeam.id.in_(team_ids))
        )
        return {row.id: row.name for row in rows}


def funded_by(contest: Contest, names: dict[uuid.UUID, str]) -> str | None:
    """Who pays: the organising Team Manager of a self-funded contest."""
    if contest.funding != _SELF:
        return None
    return names.get(contest.created_by_uuid) or "their Team Manager"


def to_read(
    contest: Contest,
    names: dict[uuid.UUID, str],
    viewer_uuid: uuid.UUID,
    teams: dict[uuid.UUID, str] | None = None,
) -> ContestRead:
    teams = teams or {}
    return ContestRead(
        funding=contest.funding,
        team_ids=contest.team_ids,
        teams=[
            ContestTeamRead(id=team_id, name=teams[team_id])
            for team_id in contest.team_ids or []
            if team_id in teams
        ],
        funded_by_name=funded_by(contest, names),
        id=contest.id,
        title=contest.title,
        description=contest.description,
        terms=contest.terms,
        business_line=contest.business_line,
        audience=contest.audience,
        team_member_role=contest.team_member_role,
        metric=contest.metric,
        criteria=parse_criteria(contest),
        win_mode=contest.win_mode,
        top_n=contest.top_n,
        prize_paise=contest.prize_paise,
        manager_prize_paise=contest.manager_prize_paise,
        member_prize_paise=contest.member_prize_paise,
        member_min_contribution=contest.member_min_contribution,
        budget_cap_paise=contest.budget_cap_paise,
        starts_on=contest.starts_on,
        ends_on=contest.ends_on,
        **schedule_and_prize(contest),
        status=contest.status,
        created_by_uuid=contest.created_by_uuid,
        created_by_name=names.get(contest.created_by_uuid) or None,
        is_mine=contest.created_by_uuid == viewer_uuid,
        submitted_at=contest.submitted_at,
        checker_name=names.get(contest.checker_uuid) if contest.checker_uuid else None,
        reviewed_at=contest.reviewed_at,
        review_note=contest.review_note,
        live_at=contest.live_at,
        ended_at=contest.ended_at,
        finalized_at=contest.finalized_at,
        cancelled_at=contest.cancelled_at,
        cancel_reason=contest.cancel_reason,
        version=contest.version,
        created_at=contest.created_at,
        updated_at=contest.updated_at,
    )


def schedule_and_prize(contest: Contest) -> dict:
    return {
        "start_time": contest.start_time,
        "end_time": contest.end_time,
        "prize_kind": contest.prize_kind,
        **{field: getattr(contest, field) for field in _ITEM_PRIZES},
    }


async def reads_for(contests: list[Contest], viewer_uuid: uuid.UUID) -> list[ContestRead]:
    names = await display_names(
        {c.created_by_uuid for c in contests} | {c.checker_uuid for c in contests}
    )
    teams = await team_names({team_id for c in contests for team_id in c.team_ids or []})
    return [to_read(contest, names, viewer_uuid, teams) for contest in contests]


async def list_contests(
    db: AsyncSession,
    *,
    statuses: list[str] | None = None,
    audience: str | None = None,
    business_line: str | None = None,
    search: str | None = None,
    mine_only_for: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Contest], int]:
    """Management list (Sub Admin, platform Admin) on the caller's RLS session."""
    filters = []
    if statuses:
        filters.append(Contest.status.in_(statuses))
    if audience:
        filters.append(Contest.audience == audience)
    if business_line:
        filters.append(Contest.business_line == business_line)
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Contest.title.ilike(pattern), Contest.description.ilike(pattern)))
    if mine_only_for is not None:
        filters.append(Contest.created_by_uuid == mine_only_for)
    total = await db.scalar(select(func.count()).select_from(Contest).where(*filters)) or 0
    rows = await db.scalars(
        select(Contest)
        .where(*filters)
        .order_by(Contest.updated_at.desc(), Contest.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total


def is_scoped_author(actor: CurrentUser) -> bool:
    """A scoped Sub Admin (reviewed access record) authors contests only as a
    Team Manager: self-funded, for their own teams, and sees only the
    contests they created. A Sub Admin on legacy unrestricted access keeps
    company contest authoring and the full management list (round 6)."""
    return actor.role == "sub_admin" and actor.sub_admin_access is not None


def may_author(actor: CurrentUser) -> bool:
    return actor.role == "sub_admin" and (
        actor.sub_admin_access is None or bool(team_manager_lines(actor))
    )


async def get_contest(
    db: AsyncSession, contest_id: uuid.UUID, *, viewer: CurrentUser | None = None
) -> Contest:
    contest = await db.get(Contest, contest_id)
    if contest is None or (
        viewer is not None and is_scoped_author(viewer) and contest.created_by_uuid != viewer.id
    ):
        raise ContestNotFound("Contest not found.")
    return contest


# ---------------------------------------------------------------------------
# Maker commands (request session, RLS)
# ---------------------------------------------------------------------------


async def create_contest(
    db: AsyncSession, definition: ContestDefinition, *, actor: CurrentUser
) -> Contest:
    _require_valid(await _authoring_issues(db, actor, definition))
    contest = Contest(
        **_definition_values(definition),
        status=ContestStatus.DRAFT.value,
        created_by_uuid=actor.id,
    )
    db.add(contest)
    await db.flush()
    await _audit(
        db, contest, AuditAction.CONTEST_CREATED, actor_uuid=actor.id, actor_role=actor.role
    )
    await db.commit()
    await db.refresh(contest)
    return contest


async def _owned_for_update(
    db: AsyncSession, contest_id: uuid.UUID, actor_uuid: uuid.UUID, allowed: tuple[str, ...]
) -> Contest:
    """Read, check ownership and status, then lock and re-check.

    The UPDATE policy also applies to SELECT ... FOR UPDATE, so the first
    read (plain SELECT policy) lets a non-owner or a wrong status get a 403 or
    409 rather than a misleading 404.
    """
    contest = await db.get(Contest, contest_id)
    if contest is None:
        raise ContestNotFound("Contest not found.")
    if contest.created_by_uuid != actor_uuid:
        raise ContestNotOwned("Only the Sub Admin who created this contest can change it.")
    if contest.status not in allowed:
        raise ContestStateError("This contest cannot be changed in its current status.")
    locked = await db.scalar(
        select(Contest)
        .where(Contest.id == contest_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None or locked.status not in allowed:
        raise ContestStateError("This contest cannot be changed in its current status.")
    return locked


async def update_contest(
    db: AsyncSession,
    contest_id: uuid.UUID,
    definition: ContestDefinition,
    *,
    actor: CurrentUser,
) -> Contest:
    """Replace a draft's or a rejected contest's definition; a rejected
    contest returns to draft (its review note stays until resubmission)."""
    contest = await _owned_for_update(db, contest_id, actor.id, _EDITABLE)
    _require_valid(await _authoring_issues(db, actor, definition))
    for field, value in _definition_values(definition).items():
        setattr(contest, field, value)
    contest.status = ContestStatus.DRAFT.value
    contest.checker_uuid = None
    contest.reviewed_at = None
    contest.version += 1
    await db.flush()
    await _audit(
        db, contest, AuditAction.CONTEST_UPDATED, actor_uuid=actor.id, actor_role=actor.role
    )
    await db.commit()
    await db.refresh(contest)
    return contest


async def submit_contest(db: AsyncSession, contest_id: uuid.UUID, *, actor: CurrentUser) -> Contest:
    contest = await _owned_for_update(db, contest_id, actor.id, _EDITABLE)
    criteria = revalidate(contest)
    # A submit carries no body, so a missing reference stays a plain message.
    if missing := await _reference_issues(db, criteria):
        raise ContestInvalid(missing[0].message)
    self_funded = contest.funding == _SELF
    if not self_funded and is_scoped_author(actor):
        raise ContestForbidden(_SELF_ONLY)
    if self_funded and not team_manager_lines(actor):
        raise ContestForbidden(_NOT_TEAM_MANAGER)
    if self_funded and not await _still_runs_teams(db, actor, contest):
        raise ContestInvalid(_TEAMS_CHANGED)
    _require_future_start(contest)
    contest.status = ContestStatus.PENDING_APPROVAL.value
    contest.submitted_at = datetime.now(UTC)
    contest.checker_uuid = None
    contest.reviewed_at = None
    contest.review_note = None
    contest.version += 1
    await db.flush()
    await _audit(
        db, contest, AuditAction.CONTEST_SUBMITTED, actor_uuid=actor.id, actor_role=actor.role
    )
    await db.commit()
    await db.refresh(contest)
    await notify_admins(
        notification_type=NotificationType.CONTEST_SUBMITTED,
        title="Contest awaiting approval",
        body=f"“{contest.title}” was submitted for approval."
        + (" Its Team Manager funds the prizes." if self_funded else ""),
        href="/dashboard/contest-approvals",
        exclude_user_uuid=actor.id,
    )
    return contest


async def withdraw_contest(
    db: AsyncSession, contest_id: uuid.UUID, *, actor: CurrentUser
) -> Contest:
    """The maker takes a contest back from review to edit it."""
    contest = await _owned_for_update(
        db, contest_id, actor.id, (ContestStatus.PENDING_APPROVAL.value,)
    )
    if contest.funding == _SELF and not await _still_runs_teams(db, actor, contest):
        # contests_update would refuse the draft; cancelling stays possible.
        raise ContestStateError(
            "You no longer manage every team in this contest. Cancel it instead."
        )
    contest.status = ContestStatus.DRAFT.value
    contest.submitted_at = None
    contest.version += 1
    await db.flush()
    await _audit(
        db,
        contest,
        AuditAction.CONTEST_UPDATED,
        actor_uuid=actor.id,
        actor_role=actor.role,
        detail={"withdrawn": True},
    )
    await db.commit()
    await db.refresh(contest)
    return contest


async def cancel_by_maker(
    db: AsyncSession,
    contest_id: uuid.UUID,
    *,
    reason: str,
    actor_uuid: uuid.UUID,
    actor_role: str,
) -> Contest:
    contest = await _owned_for_update(db, contest_id, actor_uuid, _MAKER_CANCELLABLE)
    awaiting_review = contest.status == ContestStatus.PENDING_APPROVAL.value
    contest.status = ContestStatus.CANCELLED.value
    contest.checker_uuid = None
    contest.cancelled_by_uuid = actor_uuid
    contest.cancelled_at = datetime.now(UTC)
    contest.cancel_reason = reason
    contest.version += 1
    await db.flush()
    await _audit(
        db, contest, AuditAction.CONTEST_CANCELLED, actor_uuid=actor_uuid, actor_role=actor_role
    )
    await db.commit()
    await db.refresh(contest)
    if awaiting_review:
        await notify_admins(
            notification_type=NotificationType.CONTEST_UPDATED,
            title="Contest review cancelled",
            body=f"{contest.title} was cancelled by its organiser. Review is no longer required.",
            href="/dashboard/contest-approvals",
            exclude_user_uuid=actor_uuid,
        )
    return contest


async def delete_contest(
    db: AsyncSession, contest_id: uuid.UUID, *, actor_uuid: uuid.UUID, actor_role: str
) -> None:
    contest = await _owned_for_update(db, contest_id, actor_uuid, (ContestStatus.DRAFT.value,))
    await _audit(
        db, contest, AuditAction.CONTEST_DELETED, actor_uuid=actor_uuid, actor_role=actor_role
    )
    await db.delete(contest)
    await db.commit()


# ---------------------------------------------------------------------------
# Checker commands (bypass session, row lock)
# ---------------------------------------------------------------------------


async def _locked(session: AsyncSession, contest_id: uuid.UUID) -> Contest:
    contest = await session.scalar(
        select(Contest).where(Contest.id == contest_id).with_for_update()
    )
    if contest is None:
        raise ContestNotFound("Contest not found.")
    return contest


async def admin_update_contest(
    contest_id: uuid.UUID, definition: ContestAdminUpdate, *, actor_uuid: uuid.UUID, actor_role: str
) -> Contest:
    from app.services.contest_lifecycle import contest_recipients
    from app.services.contest_scoring import ContestWindow

    async with db_session.AsyncSessionLocal() as session:
        contest = await _locked(session, contest_id)
        if contest.status not in _ADMIN_EDITABLE:
            raise ContestStateError("This contest cannot be edited in its current status.")
        if contest.created_by_uuid == actor_uuid:
            raise ContestMakerChecker("You cannot use Admin editing on a contest you created.")
        if contest.version != definition.expected_version:
            raise ContestStateError("The contest changed. Reload it before editing again.")
        now = datetime.now(UTC)
        window = ContestWindow.of(contest)
        proposed = ContestWindow(
            definition.starts_on, definition.ends_on, definition.start_time, definition.end_time
        )
        if now >= window.end:
            raise ContestStateError("The contest has ended.")
        has_started = contest.status == ContestStatus.LIVE.value or now >= window.start
        issues = definition_issues(definition)
        # Who pays, and for which teams, is the organiser's decision only.
        if definition.funding.value != contest.funding:
            issues.insert(
                0, FieldIssue(("funding",), "Only the organiser can change who funds a contest.")
            )
        elif set(definition.team_ids or ()) != set(contest.team_ids or ()):
            issues.insert(
                0,
                FieldIssue(
                    ("team_ids",), "Only the organiser can change the teams of this contest."
                ),
            )
        elif contest.funding == _SELF:
            # The chosen teams belong to one department and member role.
            for field, old, new in (
                ("business_line", contest.business_line, definition.business_line),
                (
                    "team_member_role",
                    contest.team_member_role,
                    definition.team_member_role.value if definition.team_member_role else None,
                ),
            ):
                if old != new:
                    issues.insert(0, FieldIssue((field,), _SELF_AUDIENCE_LOCKED))
        if not has_started:
            if proposed.start < now:
                issues.append(_past_start_issue(definition, now))
            issues += await _reference_issues(session, definition.criteria)
        _require_valid(issues)
        previous = _stored_definition(contest)
        before = _definition_values(previous)
        after = {**_definition_values(definition), "team_ids": before["team_ids"]}
        changed = {key for key in after if before[key] != after[key]}
        if has_started:
            for field in changed.intersection(_ITEM_PRIZES):
                old, new = before[field], after[field]
                if (
                    not old
                    or not new
                    or old["estimated_value_paise"] != new["estimated_value_paise"]
                ):
                    raise ContestStateError("Only item prize text can change after the start.")
            if changed.difference(_LIVE_TEXT, _ITEM_PRIZES) or proposed.end < window.end:
                raise ContestStateError("After the start, edit only text or extend the end.")
        elif datetime.now(UTC) >= min(window.start, proposed.start):
            raise ContestStateError("A start time has arrived. Reload before editing again.")
        if not changed:
            return contest

        for field in changed:
            setattr(contest, field, after[field])
        contest.version += 1
        await session.flush()
        recipients = (
            await contest_recipients(session, contest, now)
            if has_started and contest.status != ContestStatus.PENDING_APPROVAL.value
            else set()
        )
        session.add_all(
            Notification(
                user_uuid=user_uuid,
                type=NotificationType.CONTEST_UPDATED,
                title="Contest updated",
                body=f"“{contest.title}” has updated details. Open the contest to review them.",
                href=f"/dashboard/contests?contest={contest.id}",
            )
            for user_uuid in recipients
        )
        audit_before = previous.model_dump(mode="json")
        audit_after = definition.model_dump(mode="json", exclude={"expected_version"})
        await _audit(
            session,
            contest,
            AuditAction.CONTEST_UPDATED,
            actor_uuid=actor_uuid,
            actor_role=actor_role,
            detail={"before": audit_before, "after": audit_after, "notified": len(recipients)},
        )
        await session.commit()
        await session.refresh(contest)
        return contest


async def approve_contest(
    contest_id: uuid.UUID, *, reviewer_uuid: uuid.UUID, reviewer_role: str
) -> Contest:
    """pending_approval -> approved by a platform Admin who is not the maker,
    and live at once when the start date is today."""
    async with db_session.AsyncSessionLocal() as session:
        contest = await _locked(session, contest_id)
        if contest.status != ContestStatus.PENDING_APPROVAL.value:
            raise ContestStateError("This contest is not awaiting approval.")
        if contest.created_by_uuid == reviewer_uuid:
            raise ContestMakerChecker("You cannot approve a contest you created.")
        revalidate(contest)
        if contest.funding == _SELF and not await _maker_still_runs_teams(session, contest):
            raise ContestInvalid(
                "Its Team Manager no longer manages every team in this contest. "
                "Request changes instead."
            )
        _require_future_start(contest)
        now = datetime.now(UTC)
        contest.status = ContestStatus.APPROVED.value
        contest.checker_uuid = reviewer_uuid
        contest.reviewed_at = now
        contest.review_note = None
        contest.version += 1
        await session.flush()
        await _audit(
            session,
            contest,
            AuditAction.CONTEST_APPROVED,
            actor_uuid=reviewer_uuid,
            actor_role=reviewer_role,
        )
        # A contest approved on its start date goes live now (same rules and
        # transaction as the lifecycle job); a later start waits for the job.
        from app.services.contest_lifecycle import activate_if_due

        await activate_if_due(session, contest, now)
        await session.commit()
        await session.refresh(contest)
    await emit_notification(
        user_uuid=contest.created_by_uuid,
        notification_type=NotificationType.CONTEST_REVIEWED,
        title="Contest approved",
        body=f"“{contest.title}” was approved.",
        href=f"/dashboard/contests?contest={contest.id}",
    )
    return contest


async def reject_contest(
    contest_id: uuid.UUID, *, reviewer_uuid: uuid.UUID, reviewer_role: str, note: str
) -> Contest:
    async with db_session.AsyncSessionLocal() as session:
        contest = await _locked(session, contest_id)
        if contest.status != ContestStatus.PENDING_APPROVAL.value:
            raise ContestStateError("This contest is not awaiting approval.")
        if contest.created_by_uuid == reviewer_uuid:
            raise ContestMakerChecker("You cannot review a contest you created.")
        contest.status = ContestStatus.REJECTED.value
        contest.checker_uuid = reviewer_uuid
        contest.reviewed_at = datetime.now(UTC)
        contest.review_note = note
        contest.version += 1
        await session.flush()
        await _audit(
            session,
            contest,
            AuditAction.CONTEST_REJECTED,
            actor_uuid=reviewer_uuid,
            actor_role=reviewer_role,
        )
        await session.commit()
        await session.refresh(contest)
    await emit_notification(
        user_uuid=contest.created_by_uuid,
        notification_type=NotificationType.CONTEST_REVIEWED,
        title="Changes requested for contest",
        body=f"Admin left feedback on “{contest.title}”.",
        href=f"/dashboard/contests?contest={contest.id}",
    )
    return contest
