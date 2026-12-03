"""Team payroll status and Team Manager amount requests (CS-033).

Runs on the owner-session finance connection like the rest of payroll. Every
entry point re-reads the caller's live staff profile and grants: a Team Manager
reaches only the members of their own live teams in departments where they hold
the Team Manager grant, and an Account Manager decides only within departments
where they hold the payroll grant. Requests never move money; accepted amounts
pre-fill the member's named incentives in that month's regular payroll.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import select

from app.core.deps import CurrentUser
from app.models.audit_log import AuditAction
from app.models.notification import NotificationType
from app.models.payment_run import PaymentRun, PaymentRunItem
from app.models.payout import Payout
from app.models.payroll_request import PayrollRequest
from app.models.profile import StaffProfile, SubAdminAccessProfile
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.models.user import User
from app.schemas.payroll_requests import (
    PayrollRequestDecision,
    PayrollRequestInput,
    PayrollRequestRead,
    TeamPayrollMember,
    TeamPayrollStatus,
    TeamPayrollTeam,
)
from app.services.audit_log import record
from app.services.notifications import emit_notification
from app.services.sub_admin_access import read_access

IST = timezone(timedelta(hours=5, minutes=30))
LOCKED_STATES = ("submitted", "approved")
LINE_LABELS = {"loans": "Loans", "real_estate": "Real Estate"}
KIND_LABELS = {
    "performance_bonus": "performance bonus",
    "allowance": "allowance",
    "petrol_allowance": "petrol allowance",
}


def open_months(now: datetime | None = None) -> tuple[date, date]:
    """Requests are taken for the payroll being prepared: last month and this month (IST)."""
    current = (now or datetime.now(IST)).astimezone(IST).date().replace(day=1)
    previous = (current - timedelta(days=1)).replace(day=1)
    return previous, current


def _name(user: User | None) -> str:
    if user is None:
        return "Former account"
    return " ".join(part for part in (user.first_name, user.last_name) if part).strip()


async def _manager(db, actor: CurrentUser, action: str) -> tuple[StaffProfile, frozenset[str]]:
    staff = await db.scalar(
        select(StaffProfile)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.id == actor.staff_profile_uuid,
            StaffProfile.auth_user_uuid == actor.id,
            StaffProfile.role == "sub_admin",
            StaffProfile.scope == "platform",
            StaffProfile.status == "active",
            User.status == "active",
        )
        .with_for_update(read=True, of=StaffProfile)
    )
    access = (
        read_access(await db.get(SubAdminAccessProfile, staff.id, with_for_update={"read": True}))
        if staff
        else None
    )
    lines = access.lines_for("team_manager", action) if access else frozenset()
    if not staff or not lines:
        raise HTTPException(403, "Team payroll needs an active Team Manager grant.")
    return staff, lines


async def _teams(db, staff: StaffProfile, lines: frozenset[str]) -> list[StaffTeam]:
    return list(
        await db.scalars(
            select(StaffTeam)
            .where(
                StaffTeam.manager_staff_profile_uuid == staff.id,
                StaffTeam.archived_at.is_(None),
                StaffTeam.business_line.in_(tuple(lines)),
            )
            .order_by(StaffTeam.business_line, StaffTeam.name)
        )
    )


async def _members(db, teams: list[StaffTeam]):
    """(team, staff, user) for every current member whose role matches the team."""
    if not teams:
        return []
    by_id = {team.id: team for team in teams}
    rows = (
        await db.execute(
            select(StaffTeamMember.team_uuid, StaffProfile, User)
            .join(StaffProfile, StaffProfile.id == StaffTeamMember.staff_profile_uuid)
            .join(User, User.id == StaffProfile.auth_user_uuid)
            .where(StaffTeamMember.team_uuid.in_(list(by_id)))
            .order_by(User.first_name, User.last_name, StaffProfile.staff_code)
        )
    ).all()
    return [
        (by_id[team_id], staff, user)
        for team_id, staff, user in rows
        if str(getattr(staff.role, "value", staff.role)) == by_id[team_id].member_role
    ]


async def _regular_state(db, line: str, month: date) -> str | None:
    return await db.scalar(
        select(PaymentRun.state).where(
            PaymentRun.business_line == line,
            PaymentRun.category == "salary",
            PaymentRun.month == month,
            PaymentRun.supplemental.is_(False),
        )
    )


async def _reads(db, rows: list[PayrollRequest], actor_id: UUID) -> list[PayrollRequestRead]:
    if not rows:
        return []
    staff_ids = {row.staff_profile_uuid for row in rows}
    people = {
        staff.id: (staff, user)
        for staff, user in (
            await db.execute(
                select(StaffProfile, User)
                .join(User, User.id == StaffProfile.auth_user_uuid)
                .where(StaffProfile.id.in_(staff_ids))
            )
        ).all()
    }
    user_ids = {row.requested_by for row in rows} | {r.decided_by for r in rows if r.decided_by}
    users = {user.id: user for user in await db.scalars(select(User).where(User.id.in_(user_ids)))}
    team_ids = {row.team_uuid for row in rows if row.team_uuid}
    teams = {
        team.id: team.name
        for team in await db.scalars(select(StaffTeam).where(StaffTeam.id.in_(team_ids)))
    }
    result = []
    for row in rows:
        staff, user = people.get(row.staff_profile_uuid, (None, None))
        result.append(
            PayrollRequestRead(
                id=row.id,
                staff_profile_id=row.staff_profile_uuid,
                member_name=_name(user),
                staff_code=staff.staff_code if staff else "",
                role=str(getattr(staff.role, "value", staff.role)) if staff else "",
                team_name=teams.get(row.team_uuid, ""),
                business_line=row.business_line,
                month=row.month,
                kind=row.kind,
                amount_paise=row.amount_paise,
                note=row.note,
                requested_by_name=_name(users.get(row.requested_by)),
                mine=row.requested_by == actor_id,
                status=row.status,
                approved_paise=row.approved_paise,
                decided_by_name=_name(users.get(row.decided_by)) if row.decided_by else "",
                decision_note=row.decision_note or "",
                decided_at=row.decided_at,
                created_at=row.created_at,
            )
        )
    return result


async def team_status(db, actor: CurrentUser, month: date) -> TeamPayrollStatus:
    """Read-only payroll status of the caller's team members for one month."""
    if month.day != 1:
        raise HTTPException(422, "Select the first day of a month.")
    staff, lines = await _manager(db, actor, "view")
    access = read_access(await db.get(SubAdminAccessProfile, staff.id))
    edit_lines = access.lines_for("team_manager", "edit") if access else frozenset()
    teams = await _teams(db, staff, lines)
    members = await _members(db, teams)
    runs = {
        run.business_line: run
        for run in await db.scalars(
            select(PaymentRun).where(
                PaymentRun.business_line.in_(tuple(lines)),
                PaymentRun.category == "salary",
                PaymentRun.month == month,
                PaymentRun.supplemental.is_(False),
            )
        )
    }
    user_ids = [user.id for _, _, user in members]
    items = {}
    if runs and user_ids:
        for item, run_line, status in (
            await db.execute(
                select(PaymentRunItem, PaymentRun.business_line, Payout.status)
                .join(PaymentRun, PaymentRun.id == PaymentRunItem.run_id)
                .outerjoin(Payout, Payout.id == PaymentRunItem.payout_id)
                .where(
                    PaymentRunItem.run_id.in_([run.id for run in runs.values()]),
                    PaymentRunItem.user_id.in_(user_ids),
                )
            )
        ).all():
            items[(item.user_id, run_line)] = (item, status)
    requests = defaultdict(list)
    staff_ids = [member.id for _, member, _ in members]
    if staff_ids:
        rows = list(
            await db.scalars(
                select(PayrollRequest)
                .where(
                    PayrollRequest.staff_profile_uuid.in_(staff_ids),
                    PayrollRequest.month == month,
                    PayrollRequest.business_line.in_(tuple(lines)),
                )
                .order_by(PayrollRequest.created_at)
            )
        )
        for read in await _reads(db, rows, actor.id):
            requests[(read.staff_profile_id, read.business_line)].append(read)
    months = open_months()
    result = []
    for team in teams:
        run = runs.get(team.business_line)
        state = run.state if run else "not_started"
        team_members = []
        for member_team, member, user in members:
            if member_team.id != team.id:
                continue
            item, transfer = items.get((user.id, team.business_line), (None, None))
            snap = item.snapshot if item else {}
            gross = snap.get("gross_paise")
            if item and gross is None:
                gross = sum(
                    sum(snap.get(key, {}).values())
                    for key in ("fixed", "earned_awards", "incentives")
                )
            team_members.append(
                TeamPayrollMember(
                    staff_profile_id=member.id,
                    name=_name(user),
                    staff_code=member.staff_code,
                    role=str(getattr(member.role, "value", member.role)),
                    run_state=state,
                    included=item is not None,
                    gross_paise=gross,
                    net_paise=item.amount_paise if item else None,
                    transfer_status=transfer
                    or (("zero_net" if item.amount_paise == 0 else None) if item else None),
                    requests=requests[(member.id, team.business_line)],
                )
            )
        result.append(
            TeamPayrollTeam(
                id=team.id,
                name=team.name,
                business_line=team.business_line,
                member_role=team.member_role,
                can_request=team.business_line in edit_lines
                and month in months
                and state not in LOCKED_STATES,
                members=team_members,
            )
        )
    return TeamPayrollStatus(month=month, teams=result)


async def _finance_people(db, line: str) -> list[UUID]:
    from app.services.payment_setup import managers

    return [person.id for person in await managers(db, line, True)]


async def create(
    db, actor: CurrentUser, data: PayrollRequestInput, tasks: BackgroundTasks
) -> PayrollRequestRead:
    staff, lines = await _manager(db, actor, "edit")
    if data.business_line not in lines:
        raise HTTPException(403, "You do not manage a team in this department.")
    if data.month not in open_months():
        raise HTTPException(422, "Requests are taken for last month's or this month's payroll.")
    teams = await _teams(db, staff, frozenset({data.business_line}))
    found = next(
        (
            (team, member, user)
            for team, member, user in await _members(db, teams)
            if member.id == data.staff_profile_id
        ),
        None,
    )
    if found is None:
        raise HTTPException(404, "This person is not in your team for that department.")
    team, member, user = found
    if member.status != "active" or user.status != "active":
        raise HTTPException(409, "Requests are only for active team members.")
    if data.kind == "petrol_allowance" and str(getattr(member.role, "value", member.role)) != (
        "employee"
    ):
        raise HTTPException(422, "Petrol allowance applies to Officers only.")
    if (await _regular_state(db, data.business_line, data.month)) in LOCKED_STATES:
        raise HTTPException(409, "This month's payroll is already submitted for approval.")
    if await db.scalar(
        select(PayrollRequest.id).where(
            PayrollRequest.staff_profile_uuid == member.id,
            PayrollRequest.business_line == data.business_line,
            PayrollRequest.month == data.month,
            PayrollRequest.kind == data.kind,
            PayrollRequest.status.in_(("pending", "accepted")),
        )
    ):
        raise HTTPException(409, "An open request of this kind already exists for that month.")
    row = PayrollRequest(
        staff_profile_uuid=member.id,
        business_line=data.business_line,
        month=data.month,
        kind=data.kind,
        amount_paise=data.amount_paise,
        note=data.note,
        team_uuid=team.id,
        requested_by=actor.id,
        status="pending",
    )
    db.add(row)
    await db.flush()
    await db.refresh(row)
    await record(
        db,
        action=AuditAction.PAYROLL_REQUEST_CREATED,
        entity_type="payroll_request",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=data.business_line,
        detail={
            "staff_profile_uuid": str(member.id),
            "month": data.month.isoformat(),
            "kind": data.kind,
            "amount_paise": data.amount_paise,
        },
    )
    for user_id in await _finance_people(db, data.business_line):
        if user_id != actor.id:
            tasks.add_task(
                emit_notification,
                user_uuid=user_id,
                notification_type=NotificationType.PAYROLL_UPDATED,
                title="Team payroll request",
                body=(
                    f"A Team Manager requested a {KIND_LABELS[data.kind]} for "
                    f"{LINE_LABELS[data.business_line]} payroll."
                ),
                href="/dashboard/payment-runs",
            )
    return (await _reads(db, [row], actor.id))[0]


async def cancel(db, actor: CurrentUser, request_id: UUID) -> PayrollRequestRead:
    staff, lines = await _manager(db, actor, "edit")
    row = await db.get(PayrollRequest, request_id, with_for_update=True)
    if row is None or row.business_line not in lines:
        raise HTTPException(404, "Request unavailable.")
    members = await _members(db, await _teams(db, staff, frozenset({row.business_line})))
    if not any(member.id == row.staff_profile_uuid for _, member, _ in members):
        raise HTTPException(404, "Request unavailable.")
    if row.status != "pending":
        raise HTTPException(409, "Only a pending request can be withdrawn.")
    row.status = "cancelled"
    await record(
        db,
        action=AuditAction.PAYROLL_REQUEST_DECIDED,
        entity_type="payroll_request",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=row.business_line,
        detail={"status": "cancelled"},
    )
    await db.flush()
    return (await _reads(db, [row], actor.id))[0]


async def inbox(
    db, actor: CurrentUser, line: str, month: date, status: str | None
) -> list[PayrollRequestRead]:
    stmt = select(PayrollRequest).where(
        PayrollRequest.business_line == line, PayrollRequest.month == month
    )
    if status:
        stmt = stmt.where(PayrollRequest.status == status)
    rows = list(await db.scalars(stmt.order_by(PayrollRequest.created_at).limit(500)))
    return await _reads(db, rows, actor.id)


async def decide(
    db,
    actor: CurrentUser,
    request_id: UUID,
    data: PayrollRequestDecision,
    tasks: BackgroundTasks,
) -> PayrollRequestRead:
    from app.services.finance_access import finance_access

    row = await db.get(PayrollRequest, request_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Request unavailable.")
    await finance_access(db, actor, row.business_line, prepare=True, payroll=True)
    if row.status != "pending":
        raise HTTPException(409, "This request was already decided or withdrawn.")
    member_user = await db.scalar(
        select(StaffProfile.auth_user_uuid).where(StaffProfile.id == row.staff_profile_uuid)
    )
    if actor.id in (row.requested_by, member_user):
        raise HTTPException(403, "Another Account Manager must decide this request.")
    if (await _regular_state(db, row.business_line, row.month)) in LOCKED_STATES:
        raise HTTPException(409, "This month's payroll is already submitted for approval.")
    if data.decision == "accept":
        amount = data.amount_paise or row.amount_paise
        if amount != row.amount_paise and not data.note:
            raise HTTPException(422, "Give a reason for changing the requested amount.")
        row.status, row.approved_paise = "accepted", amount
    else:
        if not data.note:
            raise HTTPException(422, "Give a reason for rejecting the request.")
        row.status = "rejected"
    row.decided_by = actor.id
    row.decision_note = data.note or None
    row.decided_at = datetime.now(UTC)
    await record(
        db,
        action=AuditAction.PAYROLL_REQUEST_DECIDED,
        entity_type="payroll_request",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=row.business_line,
        detail={"status": row.status, "approved_paise": row.approved_paise},
    )
    await db.flush()
    tasks.add_task(
        emit_notification,
        user_uuid=row.requested_by,
        notification_type=NotificationType.PAYROLL_UPDATED,
        title=f"Payroll request {row.status}",
        body=(
            f"Your {KIND_LABELS[row.kind]} request for {LINE_LABELS[row.business_line]} "
            f"payroll was {row.status}."
        ),
        href="/dashboard/team",
    )
    return (await _reads(db, [row], actor.id))[0]


async def accepted_incentives(
    db, line: str, month: date, staff_ids: list[UUID]
) -> dict[UUID, dict[str, int]]:
    """Accepted request amounts by member and incentive kind for one regular payroll."""
    result: dict[UUID, dict[str, int]] = defaultdict(dict)
    if not staff_ids:
        return result
    for staff_id, kind, amount in (
        await db.execute(
            select(
                PayrollRequest.staff_profile_uuid,
                PayrollRequest.kind,
                PayrollRequest.approved_paise,
            ).where(
                PayrollRequest.business_line == line,
                PayrollRequest.month == month,
                PayrollRequest.status == "accepted",
                PayrollRequest.staff_profile_uuid.in_(staff_ids),
            )
        )
    ).all():
        result[staff_id][kind] = result[staff_id].get(kind, 0) + amount
    return result


async def team_names(db, line: str, staff_ids: list[UUID]) -> dict[UUID, str]:
    if not staff_ids:
        return {}
    return dict(
        (
            await db.execute(
                select(StaffTeamMember.staff_profile_uuid, StaffTeam.name)
                .join(StaffTeam, StaffTeam.id == StaffTeamMember.team_uuid)
                .where(
                    StaffTeamMember.staff_profile_uuid.in_(staff_ids),
                    StaffTeamMember.business_line == line,
                    StaffTeam.archived_at.is_(None),
                )
            )
        ).all()
    )
