"""How a month's attendance produced the prorated salary (client feedback round 4).

Owner-session finance read. A staff member may read their own month; an Account
Manager with the department's payroll grant, or a platform Admin, may read a
member of that department's payroll roster. Anyone else gets a 404, so the
endpoint never confirms another person's payroll.

The figures use the same inputs and functions as the payroll candidate service
(``salary_structures``, ``loss_units`` and ``prorate``), so the components match
the payroll item for the same closed month.
"""

from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.core.deps import CurrentUser
from app.models.attendance import (
    AttendanceDay,
    AttendanceEmployment,
    AttendancePolicy,
    AttendanceRequest,
)
from app.models.payment_run import PaymentRun, PaymentRunItem
from app.models.profile import StaffProfile
from app.models.user import User
from app.schemas.payroll_components import (
    AttendanceBreakdown,
    AttendanceBreakdownComponent,
    AttendanceBreakdownDay,
)
from app.services import attendance, attendance_requests
from app.services.attendance_summary import monthly_summary, rate_periods
from app.services.attendance_views import _day_reads
from app.services.finance_access import finance_access
from app.services.payment_candidates import PAYROLL_ROLES, prorate, salary_structures
from app.services.payroll_calculation import (
    SPECIAL_ALLOWANCES,
    SUNDAY,
    eligible_working_days,
    structure_for_month,
    working_days,
)

UNAVAILABLE = "Attendance calculation unavailable."


async def _target(
    db, actor: CurrentUser, line: str | None, user_id: UUID | None
) -> tuple[StaffProfile, User, AttendanceEmployment | None]:
    own = user_id is None or user_id == actor.id
    if not own:
        if line is None:
            raise HTTPException(404, UNAVAILABLE)
        try:
            await finance_access(db, actor, line, payroll=True)
        except HTTPException:
            raise HTTPException(404, UNAVAILABLE) from None
    stmt = (
        select(StaffProfile, User, AttendanceEmployment)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .outerjoin(AttendanceEmployment, AttendanceEmployment.staff_profile_id == StaffProfile.id)
        .where(StaffProfile.role.in_(PAYROLL_ROLES))
    )
    if line is not None:
        stmt = stmt.where(AttendanceEmployment.business_line == line)
    if own:
        stmt = stmt.where(StaffProfile.id == actor.staff_profile_uuid, User.id == actor.id)
    else:
        stmt = stmt.where(User.id == user_id)
    row = (await db.execute(stmt.limit(1))).first()
    if not row:
        raise HTTPException(404, UNAVAILABLE)
    return row[0], row[1], row[2]


async def breakdown(
    db, actor: CurrentUser, line: str | None, month: date, user_id: UUID | None = None
) -> AttendanceBreakdown:
    if month.day != 1:
        raise HTTPException(422, "Select the first day of a month.")
    staff, user, employment = await _target(db, actor, line, user_id)
    last = month.replace(day=monthrange(month.year, month.month)[1])
    line = employment.business_line if employment else None
    first = max(
        month, employment.start_day if employment else attendance.work_date(staff.created_at)
    )
    end = min(last, employment.end_day or last) if employment else last
    result = AttendanceBreakdown(
        month=month,
        business_line=line,
        name=" ".join(part for part in (user.first_name, user.last_name) if part),
        staff_code=staff.staff_code,
        working_days=working_days(month),
        payable_days=0,
        lop_units=0,
        lop_days=0,
        paid_days=0,
    )
    result.closed = bool(await attendance.closed_months(db, month, month))
    balances = await attendance_requests.balances(db, staff.id, last)
    periods = await attendance.policy_periods(db, month, last)
    rule_periods = [(p.effective_from, p.late_penalty_rule) for p in periods if p.session_clock]
    if first > end:
        result.summary = monthly_summary(
            result, {}, {}, balances, [], set(), rule_periods=rule_periods
        )
        result.issue = "Not on payroll in this month."
        return result
    result.employment_start, result.employment_end = first, end
    rates, _standing = (
        await salary_structures(db, line, last, [staff.id]) if line else ({staff.id: {}}, {})
    )
    entries = (
        await db.execute(
            select(AttendanceDay, AttendancePolicy.session_clock)
            .join(AttendancePolicy, AttendancePolicy.version == AttendanceDay.policy_version)
            .where(
                AttendanceDay.staff_profile_id == staff.id,
                AttendanceDay.day.between(month, last),
            )
        )
    ).all()
    rows = [row for row, _ in entries]
    session_days = {row.day for row, session_clock in entries if session_clock}
    # The late-login rule of the version in force on each day (round 6), the
    # same rule that set the day's recorded loss of pay.
    late_rules = {day: attendance.late_rule_on(periods, day) for day in session_days}
    losses = {row.day: row.lop_units for row in rows}
    loss = {day: units for day, units in losses.items() if first <= day <= end}
    fixed, result.issue = prorate(month, first, end, rates[staff.id], loss)
    if not employment:
        result.issue = "Payroll enrolment is pending."
    result.payable_days = eligible_working_days(month, first, end)
    result.lop_units = sum(units or 0 for units in loss.values())
    result.lop_days = result.lop_units / 4
    result.paid_days = max(0.0, result.payable_days - result.lop_days)
    current = structure_for_month(rates[staff.id], month, end)
    monthly = current[1] if current else {}
    periods = rate_periods(month, first, end, rates[staff.id], loss) if not result.issue else {}
    # The structure in force at month end, plus any component an earlier
    # structure paid this month, so the paid column sums to the payroll item.
    result.components = [
        AttendanceBreakdownComponent(
            key=key,
            label=SPECIAL_ALLOWANCES.get(key, key),
            monthly_paise=monthly.get(key, 0),
            paid_paise=fixed.get(key, 0),
            periods=periods.get(key, []),
        )
        for key in dict.fromkeys([*monthly, *fixed])
    ]
    reads = await _day_reads(db, list(rows))
    day = month
    while day <= last:
        read = reads.get((staff.id, day))
        result.days.append(
            AttendanceBreakdownDay(
                day=day,
                code=read.code if read else None,
                codes=list(read.codes) if read else [],
                status=read.status if read else "",
                lop_units=losses.get(day),
                sunday=day.weekday() == SUNDAY,
                employed=first <= day <= end,
            )
        )
        day += timedelta(days=1)
    requests = list(
        await db.scalars(
            select(AttendanceRequest)
            .where(
                AttendanceRequest.staff_profile_id == staff.id,
                AttendanceRequest.start_day <= last,
                AttendanceRequest.end_day >= month,
            )
            .order_by(AttendanceRequest.created_at, AttendanceRequest.id)
        )
    )
    if actor.id != user.id and any(
        row.business_line not in (line, None) for row in (*rows, *requests)
    ):
        raise HTTPException(404, UNAVAILABLE)
    result.summary = monthly_summary(
        result,
        {row.day: row for row in rows},
        reads,
        balances,
        requests,
        session_days,
        late_rules,
        rule_periods,
    )
    return result


async def freeze_breakdown(db, actor, run, item):
    """Capture the regular salary calculation under the release's attendance lock."""
    if item.snapshot.get("corrects_payslip") or item.user_id is None:
        return
    try:
        saved = await breakdown(db, actor, run.business_line, run.month, item.user_id)
    except HTTPException as exc:
        if exc.status_code == 404:
            # No accessible, single-department day history to attach to this item.
            return
        raise
    snap = item.snapshot
    if (
        saved.issue
        or not saved.closed
        or saved.lop_units != snap["loss_units"]
        or saved.payable_days != snap.get("payable_days")
        or saved.working_days != snap.get("working_days")
        or {c.key: c.paid_paise for c in saved.components} != snap["fixed"]
        or any(c.monthly_paise != snap.get("actual", {}).get(c.key, 0) for c in saved.components)
    ):
        return
    saved.payslip_id = item.id
    saved.name = snap["name"]
    saved.staff_code = snap.get("staff_code", "")
    item.snapshot = {**snap, "attendance_breakdown": saved.model_dump(mode="json")}


async def issued_breakdown(db, actor, line, month, user_id, payslip_id):
    """Read exactly one approved item in its original department and salary period."""
    if line is None:
        raise HTTPException(404, UNAVAILABLE)
    recipient = user_id or actor.id
    if recipient != actor.id:
        await _target(db, actor, line, recipient)
    item = await db.scalar(
        select(PaymentRunItem)
        .join(PaymentRun, PaymentRun.id == PaymentRunItem.run_id)
        .where(
            PaymentRunItem.id == payslip_id,
            PaymentRunItem.user_id == recipient,
            PaymentRun.month == month,
            PaymentRun.business_line == line,
            PaymentRun.category == "salary",
            PaymentRun.state == "approved",
        )
    )
    if item is None:
        raise HTTPException(404, UNAVAILABLE)
    snap = item.snapshot
    if saved := snap.get("attendance_breakdown"):
        return AttendanceBreakdown.model_validate(saved)
    # Older payslips contain monthly totals. Supplemental corrections contain
    # only the approved adjustment; their original salary belongs to another item.
    loss = snap.get("loss_units", 0)
    eligible = snap.get("payable_days", 0)
    amounts = snap.get("fixed", {})
    monthly = snap.get("actual", {})
    issue = (
        f"Supplemental correction to PAY-{snap['corrects_payslip']}. "
        "The adjustment is itemised on this payslip. No new attendance-based salary was issued."
        if snap.get("corrects_payslip")
        else "Only the totals saved with this payslip are available. "
        "Daily attendance and effective rates were not captured."
    )
    return AttendanceBreakdown(
        month=month,
        business_line=line,
        payslip_id=item.id,
        name=snap["name"],
        staff_code=snap.get("staff_code", ""),
        closed=True,
        working_days=snap.get("working_days", 0),
        payable_days=eligible,
        lop_units=loss,
        lop_days=loss / 4,
        paid_days=max(0, eligible - loss / 4),
        components=[
            AttendanceBreakdownComponent(
                key=key,
                label=SPECIAL_ALLOWANCES.get(key, key),
                paid_paise=amount,
                monthly_paise=monthly.get(key, 0),
            )
            for key, amount in amounts.items()
        ],
        issue=issue,
    )
