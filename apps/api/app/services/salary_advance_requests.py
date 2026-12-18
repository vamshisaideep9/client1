"""Staff salary advance requests (client feedback round 5, item 1).

Runs on the owner-session finance connection like the rest of payroll
(``salary_advance_requests`` is deny-all for ``api_user``). Every entry point
re-reads the caller's live records: a requester reaches only rows of their own
active staff profile and account; a decider must pass ``finance_access`` with
the department's Account Manager prepare and payroll grants (or be a platform
Admin) and must not be the person who asked.

Rules (decided by the client):

* Ask for an ``amount`` repaid over ``months`` (1-12). The monthly installment
  is ``ceil(amount / months)``; as with every advance, recovery never takes more
  than is outstanding, so the last installment is whatever remains.
* The limit is one month's pay: the gross (sum of ``components``, before PF,
  PT, TDS and ESI) of the salary structure in effect today. That structure's
  department is the request's department. No structure, no advance.
* One open item per person: a pending request, or an advance that is not
  cancelled and still has something outstanding. Re-checked at approval.
* Approval pays the advance with the first month, from the current IST month,
  whose regular payroll for that department is not submitted or approved, and
  recovers it from the month after.

Creation and approval take a per-person transaction-scoped advisory lock, so
two requests (or a request and an approval) for one person never interleave;
the partial unique index on pending requests is the database backstop.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import case, select, text

from app.core.deps import CurrentUser
from app.models.attendance import AttendanceEmployment
from app.models.audit_log import AuditAction
from app.models.notification import NotificationType
from app.models.payment_run import PaymentRun, SalaryStructure
from app.models.profile import StaffProfile
from app.models.salary_advance import SalaryAdvance
from app.models.salary_advance_request import SalaryAdvanceRequest
from app.models.user import User
from app.schemas.field_issues import FieldIssue, field_issues_error
from app.schemas.payroll_components import SalaryAdvanceInput
from app.schemas.salary_advance_requests import (
    AdvanceEligibility,
    AdvanceRequestDecision,
    AdvanceRequestInput,
    AdvanceRequestRead,
)
from app.services import salary_advances
from app.services.admin_notify import notify_admins
from app.services.audit_log import record
from app.services.notification_links import (
    advance_request_queue_href,
    my_advance_requests_href,
)
from app.services.notifications import emit_notification
from app.services.payment_candidates import PAYROLL_ROLES
from app.services.payroll_calculation import installments

IST = timezone(timedelta(hours=5, minutes=30))
LINES = ("loans", "real_estate")
LINE_LABELS = {"loans": "Loans", "real_estate": "Real Estate"}
OPEN_ADVANCE = "unrecovered_advance"
BLOCK_MESSAGES = {
    "not_staff": "Salary advances are for staff on payroll.",
    "no_salary": (
        "Your salary is not set up yet, so you cannot ask for an advance. "
        "Ask your Account Manager to add it."
    ),
    "not_on_payroll": (
        "You are not on your department's payroll yet, so you cannot ask for an advance."
    ),
    "pending_request": "You already have an advance request waiting for a decision.",
    OPEN_ADVANCE: (
        "Your earlier advance is still being repaid. You can ask again once it is recovered."
    ),
}


def now_ist() -> datetime:
    """The current time in IST. Tests replace this to pin a synthetic month."""
    return datetime.now(IST)


def installment_for(amount_paise: int, months: int) -> int:
    """The monthly recovery: ``ceil(amount / months)`` in paise."""
    if amount_paise <= 0 or not 1 <= months <= 12:
        raise ValueError("Enter a positive advance and 1 to 12 months.")
    return -(-amount_paise // months)


def monthly_gross(structure: SalaryStructure) -> int:
    """One month's pay before deductions: the sum of the structure's components."""
    return sum(int(value) for value in (structure.components or {}).values())


def _name(user: User | None) -> str:
    if user is None:
        return "Former account"
    return " ".join(part for part in (user.first_name, user.last_name) if part).strip()


def _month_label(month: date) -> str:
    return month.strftime("%B %Y")


async def person_lock(db, staff_id: UUID) -> None:
    """Serialize advance requests and approvals for one person until commit."""
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"salary-advance-request:{staff_id}"},
    )


async def _own_staff(db, actor: CurrentUser) -> StaffProfile | None:
    """The caller's live, active payroll-role staff profile, or None."""
    if not actor.staff_profile_uuid:
        return None
    return await db.scalar(
        select(StaffProfile)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.id == actor.staff_profile_uuid,
            StaffProfile.auth_user_uuid == actor.id,
            StaffProfile.role.in_(PAYROLL_ROLES),
            StaffProfile.status == "active",
            User.status == "active",
        )
    )


async def structure_today(db, staff_id: UUID, today: date) -> SalaryStructure | None:
    """The salary structure in effect on ``today`` (latest ``effective_from``)."""
    return await db.scalar(
        select(SalaryStructure)
        .where(SalaryStructure.staff_id == staff_id, SalaryStructure.effective_from <= today)
        .order_by(SalaryStructure.effective_from.desc())
        .limit(1)
    )


async def _on_payroll(db, staff_id: UUID, line: str, today: date) -> bool:
    employment = await db.get(AttendanceEmployment, staff_id)
    return bool(
        employment
        and employment.business_line == line
        and (employment.end_day is None or employment.end_day >= today)
    )


async def _open_item(db, staff_id: UUID, *, ignore: UUID | None = None) -> str | None:
    """Why ``staff_id`` already has an advance in progress, or None."""
    pending = select(SalaryAdvanceRequest.id).where(
        SalaryAdvanceRequest.staff_profile_uuid == staff_id,
        SalaryAdvanceRequest.status == "pending",
    )
    if ignore is not None:
        pending = pending.where(SalaryAdvanceRequest.id != ignore)
    if await db.scalar(pending.limit(1)):
        return "pending_request"
    if await db.scalar(
        select(SalaryAdvance.id)
        .where(
            SalaryAdvance.staff_profile_uuid == staff_id,
            SalaryAdvance.status != "cancelled",
            SalaryAdvance.outstanding_paise > 0,
        )
        .limit(1)
    ):
        return OPEN_ADVANCE
    return None


async def next_open_month(db, line: str, now: datetime) -> date | None:
    """The first month from the current IST month whose regular payroll for
    ``line`` is not submitted or approved, within the advance window."""
    month = now.astimezone(IST).date().replace(day=1)
    _, last = salary_advances.open_months(now)
    locked = set(
        await db.scalars(
            select(PaymentRun.month).where(
                PaymentRun.business_line == line,
                PaymentRun.category == "salary",
                PaymentRun.supplemental.is_(False),
                PaymentRun.month.between(month, last),
                PaymentRun.state.in_(salary_advances.LOCKED_STATES),
            )
        )
    )
    while month <= last:
        if month not in locked:
            return month
        month = salary_advances.add_months(month, 1)
    return None


@dataclass
class Assessment:
    staff: StaffProfile | None
    line: str | None = None
    limit_paise: int = 0
    blocked: str | None = None


async def _assess(db, staff: StaffProfile | None, today: date) -> Assessment:
    if staff is None:
        return Assessment(None, blocked="not_staff")
    structure = await structure_today(db, staff.id, today)
    if structure is None or structure.business_line not in LINES:
        return Assessment(staff, blocked="no_salary")
    limit = monthly_gross(structure)
    result = Assessment(staff, structure.business_line, limit)
    if limit <= 0:
        result.blocked = "no_salary"
    elif not await _on_payroll(db, staff.id, structure.business_line, today):
        result.blocked = "not_on_payroll"
    else:
        result.blocked = await _open_item(db, staff.id)
    return result


async def eligibility(db, actor: CurrentUser) -> AdvanceEligibility:
    now = now_ist()
    found = await _assess(db, await _own_staff(db, actor), now.date())
    paid = await next_open_month(db, found.line, now) if found.line else None
    return AdvanceEligibility(
        eligible=found.blocked is None,
        blocked_reason=found.blocked,
        message=BLOCK_MESSAGES.get(found.blocked or "", ""),
        business_line=found.line,
        limit_paise=found.limit_paise,
        paid_month=paid,
        recovery_start_month=salary_advances.add_months(paid, 1) if paid else None,
    )


async def _finance_people(db, line: str) -> list[UUID]:
    from app.services.payment_setup import managers

    return [person.id for person in await managers(db, line, True)]


async def request(
    db, actor: CurrentUser, data: AdvanceRequestInput, tasks: BackgroundTasks
) -> AdvanceRequestRead:
    now = now_ist()
    staff = await _own_staff(db, actor)
    if staff is None:
        raise HTTPException(403, BLOCK_MESSAGES["not_staff"])
    await person_lock(db, staff.id)
    found = await _assess(db, staff, now.date())
    if found.blocked:
        raise HTTPException(409, BLOCK_MESSAGES[found.blocked])
    if data.amount_paise > found.limit_paise:
        raise field_issues_error(
            [
                FieldIssue(
                    ("amount_paise",),
                    f"You can ask for at most one month's pay (₹{found.limit_paise / 100:,.2f}).",
                )
            ]
        )
    row = SalaryAdvanceRequest(
        staff_profile_uuid=staff.id,
        business_line=found.line,
        amount_paise=data.amount_paise,
        months=data.months,
        limit_paise=found.limit_paise,
        reason=data.reason,
        status="pending",
        requested_by=actor.id,
    )
    db.add(row)
    await db.flush()
    await db.refresh(row)
    await record(
        db,
        action=AuditAction.SALARY_ADVANCE_REQUESTED,
        entity_type="salary_advance_request",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=row.business_line,
        detail={
            "staff_profile_id": str(staff.id),
            "amount_paise": row.amount_paise,
            "months": row.months,
            "limit_paise": row.limit_paise,
        },
    )
    title = "Salary advance request"
    body = f"A staff member asked for a salary advance in {LINE_LABELS[row.business_line]}."
    href = advance_request_queue_href(row.business_line)
    people = [
        user_id for user_id in await _finance_people(db, row.business_line) if user_id != actor.id
    ]
    if people:
        for user_id in people:
            tasks.add_task(
                emit_notification,
                user_uuid=user_id,
                notification_type=NotificationType.PAYROLL_UPDATED,
                title=title,
                body=body,
                href=href,
            )
    else:
        # No Account Manager holds this department's payroll grant: Admins decide.
        tasks.add_task(
            notify_admins,
            notification_type=NotificationType.PAYROLL_UPDATED,
            title=title,
            body=body,
            href=href,
            exclude_user_uuid=actor.id,
        )
    return (await _reads(db, [row], actor.id))[0]


async def _requested_row(db, request_id: UUID) -> SalaryAdvanceRequest:
    row = await db.get(SalaryAdvanceRequest, request_id)
    if row is None:
        raise HTTPException(404, "Advance request unavailable.")
    return row


async def _relock(db, row: SalaryAdvanceRequest) -> SalaryAdvanceRequest:
    """Take the person's lock, then the row lock (always in this order)."""
    await person_lock(db, row.staff_profile_uuid)
    return await db.get(SalaryAdvanceRequest, row.id, with_for_update=True, populate_existing=True)


async def cancel(db, actor: CurrentUser, request_id: UUID) -> AdvanceRequestRead:
    row = await db.get(SalaryAdvanceRequest, request_id)
    owner = (
        await db.scalar(
            select(StaffProfile.auth_user_uuid).where(StaffProfile.id == row.staff_profile_uuid)
        )
        if row
        else None
    )
    if (
        row is None
        or row.staff_profile_uuid != actor.staff_profile_uuid
        or row.requested_by != actor.id
        or owner != actor.id
    ):
        raise HTTPException(404, "Advance request unavailable.")
    row = await _relock(db, row)
    if row.status != "pending":
        raise HTTPException(409, "Only a request waiting for a decision can be withdrawn.")
    row.status = "cancelled"
    row.cancelled_at = datetime.now(UTC)
    await db.flush()
    await record(
        db,
        action=AuditAction.SALARY_ADVANCE_REQUEST_CANCELLED,
        entity_type="salary_advance_request",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=row.business_line,
        detail={"staff_profile_id": str(row.staff_profile_uuid), "status": row.status},
    )
    return (await _reads(db, [row], actor.id))[0]


async def decide(
    db,
    actor: CurrentUser,
    request_id: UUID,
    data: AdvanceRequestDecision,
    tasks: BackgroundTasks,
) -> AdvanceRequestRead:
    from app.services.finance_access import finance_access

    now = now_ist()
    row = await _requested_row(db, request_id)
    await finance_access(db, actor, row.business_line, prepare=True, payroll=True)
    staff = await db.get(StaffProfile, row.staff_profile_uuid)
    if actor.id in (row.requested_by, staff.auth_user_uuid if staff else None):
        raise HTTPException(
            403, "Another Account Manager or an Admin must decide your own advance request."
        )
    if not data.approve and not data.note:
        raise field_issues_error([FieldIssue(("note",), "Give a reason for rejecting.")])
    row = await _relock(db, row)
    if row.status != "pending":
        raise HTTPException(409, "This request was already decided or withdrawn.")
    detail: dict = {
        "staff_profile_id": str(row.staff_profile_uuid),
        "amount_paise": row.amount_paise,
        "months": row.months,
    }
    if data.approve:
        advance = await _approve(db, actor, row, staff, now)
        row.status = "approved"
        row.advance_id = advance.id
        detail |= {
            "advance_id": str(advance.id),
            "paid_month": advance.paid_month.isoformat(),
            "recovery_start_month": advance.recovery_start_month.isoformat(),
            "installment_paise": advance.installment_paise,
        }
        action = AuditAction.SALARY_ADVANCE_REQUEST_APPROVED
        message = (
            f"Your salary advance was approved. It is paid with the "
            f"{_month_label(advance.paid_month)} payroll and recovered from "
            f"{_month_label(advance.recovery_start_month)}."
        )
    else:
        row.status = "rejected"
        action = AuditAction.SALARY_ADVANCE_REQUEST_REJECTED
        message = "Your salary advance request was not approved. See the note on your Payroll page."
    row.decided_by = actor.id
    row.decided_at = datetime.now(UTC)
    row.decision_note = data.note or None
    await db.flush()
    await record(
        db,
        action=action,
        entity_type="salary_advance_request",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=row.business_line,
        detail=detail,
    )
    tasks.add_task(
        emit_notification,
        user_uuid=row.requested_by,
        notification_type=NotificationType.PAYROLL_UPDATED,
        title=f"Salary advance {row.status}",
        body=message,
        href=my_advance_requests_href(),
    )
    return (await _reads(db, [row], actor.id))[0]


async def _approve(
    db, actor: CurrentUser, row: SalaryAdvanceRequest, staff: StaffProfile | None, now: datetime
) -> SalaryAdvance:
    """Re-check the rules under the person's lock and schedule the advance."""
    owner = await db.get(User, staff.auth_user_uuid) if staff else None
    if (
        staff is None
        or owner is None
        or staff.status != "active"
        or owner.status != "active"
        or str(getattr(staff.role, "value", staff.role)) not in PAYROLL_ROLES
    ):
        raise HTTPException(409, "This person is no longer active staff. Reject the request.")
    structure = await structure_today(db, staff.id, now.date())
    if structure is None or structure.business_line != row.business_line:
        raise HTTPException(
            409, "This person's salary is no longer set up in this department. Reject the request."
        )
    if row.amount_paise > monthly_gross(structure):
        raise HTTPException(409, "The amount is now more than one month's pay. Reject the request.")
    if not await _on_payroll(db, staff.id, row.business_line, now.date()):
        raise HTTPException(409, "This person is no longer on this department's payroll.")
    if (blocked := await _open_item(db, staff.id, ignore=row.id)) is not None:
        raise HTTPException(
            409,
            "This person already has an advance being repaid."
            if blocked == OPEN_ADVANCE
            else "This person already has another advance request waiting.",
        )
    paid = await next_open_month(db, row.business_line, now)
    if paid is None:
        raise HTTPException(409, "No payroll in the next year is open to pay this advance.")
    data = SalaryAdvanceInput(
        staff_id=staff.id,
        amount_paise=row.amount_paise,
        paid_month=paid,
        recovery_start_month=salary_advances.add_months(paid, 1),
        installment_paise=installment_for(row.amount_paise, row.months),
        note=row.reason,
    )
    return await salary_advances._record(
        db, actor, row.business_line, staff, data, request_id=row.id
    )


async def _reads(
    db,
    rows: list[SalaryAdvanceRequest],
    actor_id: UUID,
    *,
    limits_now: dict[UUID, int | None] | None = None,
) -> list[AdvanceRequestRead]:
    if not rows:
        return []
    people = {
        staff.id: (staff, user)
        for staff, user in (
            await db.execute(
                select(StaffProfile, User)
                .join(User, User.id == StaffProfile.auth_user_uuid)
                .where(StaffProfile.id.in_({row.staff_profile_uuid for row in rows}))
            )
        ).all()
    }
    decider_ids = {row.decided_by for row in rows if row.decided_by}
    deciders = (
        {user.id: user for user in await db.scalars(select(User).where(User.id.in_(decider_ids)))}
        if decider_ids
        else {}
    )
    advance_ids = {row.advance_id for row in rows if row.advance_id}
    advances = (
        {
            advance.id: advance
            for advance in await db.scalars(
                select(SalaryAdvance).where(SalaryAdvance.id.in_(advance_ids))
            )
        }
        if advance_ids
        else {}
    )
    result = []
    for row in rows:
        staff, user = people.get(row.staff_profile_uuid, (None, None))
        advance = advances.get(row.advance_id) if row.advance_id else None
        installment = installment_for(row.amount_paise, row.months)
        result.append(
            AdvanceRequestRead(
                id=row.id,
                staff_id=row.staff_profile_uuid,
                name=_name(user),
                staff_code=staff.staff_code if staff else "",
                business_line=row.business_line,
                amount_paise=row.amount_paise,
                months=row.months,
                installment_paise=installment,
                installments=installments(row.amount_paise, installment),
                limit_paise=row.limit_paise,
                limit_now_paise=(limits_now or {}).get(row.id),
                reason=row.reason,
                status=row.status,
                created_at=row.created_at,
                mine=row.requested_by == actor_id,
                decided_by_name=_name(deciders.get(row.decided_by)) if row.decided_by else "",
                decision_note=row.decision_note or "",
                decided_at=row.decided_at,
                cancelled_at=row.cancelled_at,
                advance_id=row.advance_id,
                paid_month=advance.paid_month if advance else None,
                recovery_start_month=advance.recovery_start_month if advance else None,
            )
        )
    return result


async def list_own(db, actor: CurrentUser) -> list[AdvanceRequestRead]:
    if not actor.staff_profile_uuid:
        return []
    rows = (
        await db.scalars(
            select(SalaryAdvanceRequest)
            .join(StaffProfile, StaffProfile.id == SalaryAdvanceRequest.staff_profile_uuid)
            .where(
                SalaryAdvanceRequest.staff_profile_uuid == actor.staff_profile_uuid,
                StaffProfile.auth_user_uuid == actor.id,
            )
            .order_by(SalaryAdvanceRequest.created_at.desc())
            .limit(100)
        )
    ).all()
    return await _reads(db, list(rows), actor.id)


async def queue(
    db, actor: CurrentUser, line: str, status: str | None = None
) -> list[AdvanceRequestRead]:
    """A department's requests, pending first, then newest first."""
    stmt = select(SalaryAdvanceRequest).where(SalaryAdvanceRequest.business_line == line)
    if status:
        stmt = stmt.where(SalaryAdvanceRequest.status == status)
    rows = list(
        await db.scalars(
            stmt.order_by(
                case((SalaryAdvanceRequest.status == "pending", 0), else_=1),
                SalaryAdvanceRequest.created_at.desc(),
            ).limit(500)
        )
    )
    today = now_ist().date()
    current: dict[UUID, SalaryStructure] = {}
    pending = {row.staff_profile_uuid for row in rows if row.status == "pending"}
    if pending:
        for structure in await db.scalars(
            select(SalaryStructure)
            .where(
                SalaryStructure.staff_id.in_(pending),
                SalaryStructure.effective_from <= today,
            )
            .order_by(SalaryStructure.staff_id, SalaryStructure.effective_from.desc())
        ):
            current.setdefault(structure.staff_id, structure)
    limits_now: dict[UUID, int | None] = {}
    for row in rows:
        structure = current.get(row.staff_profile_uuid)
        if row.status == "pending":
            limits_now[row.id] = (
                monthly_gross(structure)
                if structure and structure.business_line == row.business_line
                else None
            )
    return await _reads(db, rows, actor.id, limits_now=limits_now)
