"""Salary advances (client feedback round 4, slice 8).

Runs on the owner-session finance connection like the rest of payroll; every
entry point re-checks the caller's live Account Manager payroll grant for the
department (or platform Admin) through ``finance_access`` in the route.

Lifecycle
---------
``scheduled``  recorded; paid as an "Advance" earning in ``paid_month``'s regular
               payroll. Cancellable until that payroll is submitted.
``recovering`` the paying payroll was approved for release; from
               ``recovery_start_month`` each regular payroll deducts
               ``min(installment, outstanding)`` as "Advance recovery".
``recovered``  nothing is outstanding.
``cancelled``  withdrawn before it was paid.

The schedule is a fixed monthly installment rather than a number of months: it
is exact in integer paise (the last installment is whatever remains), a month
the person is not paid simply moves the remaining installments on, and the cap
"never more than outstanding" is a plain ``min``. The candidate service derives
the earning and the recovery from these rows, so a regenerated or re-saved draft
always shows the current amounts; the outstanding balance changes only in
``settle_item`` when the payroll is approved, under the advance row lock, and
``salary_advance_recoveries`` (primary key advance + month) records each
recovery once.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import exists, select

from app.core.deps import CurrentUser
from app.models.audit_log import AuditAction
from app.models.payment_run import PaymentRun
from app.models.profile import StaffProfile
from app.models.salary_advance import SalaryAdvance, SalaryAdvanceRecovery
from app.models.user import User
from app.schemas.payroll_components import (
    SalaryAdvanceInput,
    SalaryAdvanceRead,
    SalaryAdvanceRecoveryRead,
)
from app.services.audit_log import record
from app.services.payroll_calculation import installments, recovery_due

IST = timezone(timedelta(hours=5, minutes=30))
LOCKED_STATES = ("submitted", "approved")
# Advances are recorded for the payroll being prepared (last month) up to a year ahead.
MONTHS_AHEAD = 12


def add_months(month: date, count: int) -> date:
    years, index = divmod(month.month - 1 + count, 12)
    return date(month.year + years, index + 1, 1)


def open_months(now: datetime | None = None) -> tuple[date, date]:
    """The paid months that can be chosen: last month through a year ahead (IST)."""
    current = (now or datetime.now(IST)).astimezone(IST).date().replace(day=1)
    return add_months(current, -1), add_months(current, MONTHS_AHEAD)


def conflict(message: str) -> HTTPException:
    return HTTPException(409, message)


def _name(user: User | None) -> str:
    if user is None:
        return "Former account"
    return " ".join(part for part in (user.first_name, user.last_name) if part).strip()


async def regular_state(db, line: str, month: date) -> str | None:
    return await db.scalar(
        select(PaymentRun.state).where(
            PaymentRun.business_line == line,
            PaymentRun.category == "salary",
            PaymentRun.month == month,
            PaymentRun.supplemental.is_(False),
        )
    )


async def _member(db, line: str, staff_id: UUID) -> tuple[StaffProfile, User]:
    from app.services.payment_setup import roster

    row = (await db.execute(roster(line).where(StaffProfile.id == staff_id).limit(1))).first()
    if not row:
        raise HTTPException(404, "Employee unavailable in this department.")
    return row[0], row[1]


async def _reads(db, rows: list[SalaryAdvance]) -> list[SalaryAdvanceRead]:
    if not rows:
        return []
    staff = {
        profile.id: (profile, user)
        for profile, user in (
            await db.execute(
                select(StaffProfile, User)
                .join(User, User.id == StaffProfile.auth_user_uuid)
                .where(StaffProfile.id.in_({row.staff_profile_uuid for row in rows}))
            )
        ).all()
    }
    makers = {
        user.id: user
        for user in await db.scalars(
            select(User).where(User.id.in_({row.created_by for row in rows}))
        )
    }
    recoveries: dict[UUID, list[SalaryAdvanceRecovery]] = defaultdict(list)
    for item in await db.scalars(
        select(SalaryAdvanceRecovery)
        .where(SalaryAdvanceRecovery.advance_id.in_([row.id for row in rows]))
        .order_by(SalaryAdvanceRecovery.month)
    ):
        recoveries[item.advance_id].append(item)
    result = []
    for row in rows:
        profile, user = staff.get(row.staff_profile_uuid, (None, None))
        result.append(
            SalaryAdvanceRead(
                id=row.id,
                staff_id=row.staff_profile_uuid,
                name=_name(user),
                staff_code=profile.staff_code if profile else "",
                business_line=row.business_line,
                amount_paise=row.amount_paise,
                paid_month=row.paid_month,
                recovery_start_month=row.recovery_start_month,
                installment_paise=row.installment_paise,
                installments=installments(row.amount_paise, row.installment_paise),
                outstanding_paise=row.outstanding_paise,
                recovered_paise=sum(item.amount_paise for item in recoveries[row.id]),
                status=row.status,
                note=row.note,
                created_by_name=_name(makers.get(row.created_by)),
                created_at=row.created_at,
                cancel_note=row.cancel_note,
                cancelled_at=row.cancelled_at,
                recoveries=[
                    SalaryAdvanceRecoveryRead(
                        month=item.month,
                        amount_paise=item.amount_paise,
                        recorded_at=item.created_at,
                    )
                    for item in recoveries[row.id]
                ],
            )
        )
    return result


async def list_for_line(
    db, line: str, staff_id: UUID | None = None, status: str | None = None
) -> list[SalaryAdvanceRead]:
    stmt = select(SalaryAdvance).where(SalaryAdvance.business_line == line)
    if staff_id:
        stmt = stmt.where(SalaryAdvance.staff_profile_uuid == staff_id)
    if status:
        stmt = stmt.where(SalaryAdvance.status == status)
    rows = (await db.scalars(stmt.order_by(SalaryAdvance.created_at.desc()).limit(500))).all()
    return await _reads(db, list(rows))


async def list_own(db, actor: CurrentUser) -> list[SalaryAdvanceRead]:
    if not actor.staff_profile_uuid:
        return []
    rows = (
        await db.scalars(
            select(SalaryAdvance)
            .join(StaffProfile, StaffProfile.id == SalaryAdvance.staff_profile_uuid)
            .where(
                SalaryAdvance.staff_profile_uuid == actor.staff_profile_uuid,
                StaffProfile.auth_user_uuid == actor.id,
            )
            .order_by(SalaryAdvance.created_at.desc())
        )
    ).all()
    return await _reads(db, list(rows))


async def create(db, actor: CurrentUser, line: str, data: SalaryAdvanceInput) -> SalaryAdvanceRead:
    staff, user = await _member(db, line, data.staff_id)
    if user.id == actor.id:
        raise HTTPException(403, "Someone else must record your salary advance.")
    first, last = open_months()
    if not first <= data.paid_month <= last:
        raise HTTPException(422, "Choose a paid month from last month's payroll to a year ahead.")
    row = await _record(db, actor, line, staff, data)
    await db.refresh(row)
    return (await _reads(db, [row]))[0]


async def _record(
    db,
    actor: CurrentUser,
    line: str,
    staff: StaffProfile,
    data: SalaryAdvanceInput,
    *,
    request_id: UUID | None = None,
) -> SalaryAdvance:
    """Insert and audit one scheduled advance for a payroll member of ``line``.

    Shared by an Account Manager recording an advance (``create``) and by an
    approved staff request (``salary_advance_requests.decide``). Each caller
    checks who may act and which months it may choose; this re-checks that the
    paying month's payroll is still open.
    """
    if (await regular_state(db, line, data.paid_month)) in LOCKED_STATES:
        raise conflict("That month's payroll is already submitted. Choose a later month.")
    row = SalaryAdvance(
        staff_profile_uuid=staff.id,
        business_line=line,
        amount_paise=data.amount_paise,
        paid_month=data.paid_month,
        recovery_start_month=data.recovery_start_month,
        installment_paise=data.installment_paise,
        outstanding_paise=data.amount_paise,
        status="scheduled",
        note=data.note,
        created_by=actor.id,
    )
    db.add(row)
    await db.flush()
    detail = {
        "staff_profile_id": str(staff.id),
        "amount_paise": row.amount_paise,
        "paid_month": row.paid_month.isoformat(),
        "recovery_start_month": row.recovery_start_month.isoformat(),
        "installment_paise": row.installment_paise,
    }
    if request_id is not None:
        detail["request_id"] = str(request_id)
    await record(
        db,
        action=AuditAction.SALARY_ADVANCE_CREATED,
        entity_type="salary_advance",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=line,
        detail=detail,
    )
    return row


async def locked_advance(db, advance_id: UUID) -> SalaryAdvance:
    row = await db.get(SalaryAdvance, advance_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise HTTPException(404, "Salary advance unavailable.")
    return row


async def cancel(db, actor: CurrentUser, row: SalaryAdvance, note: str) -> SalaryAdvanceRead:
    staff = await db.get(StaffProfile, row.staff_profile_uuid)
    if staff is None or staff.auth_user_uuid == actor.id:
        raise HTTPException(403, "Someone else must change your salary advance.")
    if row.status != "scheduled":
        raise conflict("Only an advance that has not been paid can be cancelled.")
    # A submitted run may carry this advance in its snapshot. An approved run did
    # not pay it (the status would have moved on), so cancelling it then is safe.
    if (await regular_state(db, row.business_line, row.paid_month)) == "submitted":
        raise conflict("Return that month's payroll to draft before cancelling its advance.")
    now = datetime.now(UTC)
    row.status = "cancelled"
    row.cancelled_by = actor.id
    row.cancelled_at = now
    row.cancel_note = note
    row.updated_at = now
    await db.flush()
    await record(
        db,
        action=AuditAction.SALARY_ADVANCE_CANCELLED,
        entity_type="salary_advance",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=row.business_line,
        detail={
            "staff_profile_id": str(staff.id),
            "amount_paise": row.amount_paise,
            "status": row.status,
            "reason": note,
        },
    )
    return (await _reads(db, [row]))[0]


async def scheduled_for_month(
    db, line: str, month: date, staff_ids: list[UUID]
) -> tuple[dict[UUID, dict[str, int]], dict[UUID, dict[str, int]]]:
    """Advances paid and recoveries due in one regular payroll, by staff profile.

    Advances: still ``scheduled`` with ``paid_month`` = ``month``. Recoveries:
    ``recovering`` advances whose schedule has started, not yet recovered for
    ``month``, each ``min(installment, outstanding)``.
    """
    paid: dict[UUID, dict[str, int]] = defaultdict(dict)
    due: dict[UUID, dict[str, int]] = defaultdict(dict)
    if not staff_ids:
        return paid, due
    rows = await db.scalars(
        select(SalaryAdvance).where(
            SalaryAdvance.business_line == line,
            SalaryAdvance.staff_profile_uuid.in_(staff_ids),
            ((SalaryAdvance.status == "scheduled") & (SalaryAdvance.paid_month == month))
            | (
                (SalaryAdvance.status == "recovering")
                & (SalaryAdvance.recovery_start_month <= month)
                & ~exists().where(
                    SalaryAdvanceRecovery.advance_id == SalaryAdvance.id,
                    SalaryAdvanceRecovery.month == month,
                )
            ),
        )
    )
    for row in rows:
        if row.status == "scheduled":
            paid[row.staff_profile_uuid][str(row.id)] = row.amount_paise
        elif amount := recovery_due(row.installment_paise, row.outstanding_paise):
            due[row.staff_profile_uuid][str(row.id)] = amount
    return paid, due


async def settle_item(db, run: PaymentRun, item, actor: CurrentUser) -> None:
    """At payroll release: mark the item's advances paid and apply its recoveries.

    Runs inside the approval transaction after the run's items were re-validated
    against freshly derived candidates. Each advance is re-checked under its row
    lock, so a concurrent approval or a stale snapshot fails instead of paying or
    recovering twice.
    """
    snap = item.snapshot
    now = datetime.now(UTC)
    for advance_id, amount in sorted((snap.get("advances") or {}).items()):
        row = await locked_advance(db, UUID(advance_id))
        if (
            row.status != "scheduled"
            or row.amount_paise != amount
            or row.paid_month != run.month
            or row.business_line != run.business_line
        ):
            raise conflict("A salary advance changed. Return the run to draft and refresh it.")
        row.status = "recovering"
        row.paid_item_id = item.id
        row.updated_at = now
        await _settled(db, run, row, actor, "paid", amount)
    for advance_id, amount in sorted((snap.get("recoveries") or {}).items()):
        row = await locked_advance(db, UUID(advance_id))
        if (
            row.status != "recovering"
            or row.business_line != run.business_line
            or row.recovery_start_month > run.month
            or amount != recovery_due(row.installment_paise, row.outstanding_paise)
            or await db.get(SalaryAdvanceRecovery, (row.id, run.month))
        ):
            raise conflict("An advance recovery changed. Return the run to draft and refresh it.")
        db.add(
            SalaryAdvanceRecovery(
                advance_id=row.id,
                month=run.month,
                payment_run_item_id=item.id,
                amount_paise=amount,
            )
        )
        row.outstanding_paise -= amount
        row.status = "recovered" if row.outstanding_paise == 0 else "recovering"
        row.updated_at = now
        await _settled(db, run, row, actor, "recovered", amount)
    await db.flush()


async def _settled(db, run, row: SalaryAdvance, actor, event: str, amount: int) -> None:
    await record(
        db,
        action=AuditAction.SALARY_ADVANCE_SETTLED,
        entity_type="salary_advance",
        entity_uuid=row.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=row.business_line,
        detail={
            "event": event,
            "run_id": str(run.id),
            "month": run.month.isoformat(),
            "amount_paise": amount,
            "outstanding_paise": row.outstanding_paise,
            "status": row.status,
        },
    )
