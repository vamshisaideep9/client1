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
from app.models.attendance import AttendanceDay, AttendanceEmployment
from app.models.profile import StaffProfile
from app.models.user import User
from app.schemas.payroll_components import (
    AttendanceBreakdown,
    AttendanceBreakdownComponent,
    AttendanceBreakdownDay,
)
from app.services.attendance_views import _day_reads
from app.services.finance_access import finance_access
from app.services.payment_candidates import PAYROLL_ROLES, loss_units, prorate, salary_structures
from app.services.payroll_calculation import (
    SPECIAL_ALLOWANCES,
    SUNDAY,
    eligible_working_days,
    structure_for_month,
    working_days,
)

UNAVAILABLE = "Attendance calculation unavailable."


async def _target(
    db, actor: CurrentUser, line: str, user_id: UUID | None
) -> tuple[StaffProfile, User, AttendanceEmployment]:
    own = user_id is None or user_id == actor.id
    if not own:
        try:
            await finance_access(db, actor, line, payroll=True)
        except HTTPException:
            raise HTTPException(404, UNAVAILABLE) from None
    stmt = (
        select(StaffProfile, User, AttendanceEmployment)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .join(AttendanceEmployment, AttendanceEmployment.staff_profile_id == StaffProfile.id)
        .where(
            AttendanceEmployment.business_line == line,
            StaffProfile.role.in_(PAYROLL_ROLES),
        )
    )
    if own:
        stmt = stmt.where(StaffProfile.id == actor.staff_profile_uuid, User.id == actor.id)
    else:
        stmt = stmt.where(User.id == user_id)
    row = (await db.execute(stmt.limit(1))).first()
    if not row:
        raise HTTPException(404, UNAVAILABLE)
    return row[0], row[1], row[2]


async def breakdown(
    db, actor: CurrentUser, line: str, month: date, user_id: UUID | None = None
) -> AttendanceBreakdown:
    if month.day != 1:
        raise HTTPException(422, "Select the first day of a month.")
    staff, user, employment = await _target(db, actor, line, user_id)
    last = month.replace(day=monthrange(month.year, month.month)[1])
    first = max(month, employment.start_day)
    end = min(last, employment.end_day or last)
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
    if first > end:
        result.issue = "Not on payroll in this month."
        return result
    result.employment_start, result.employment_end = first, end
    rates, _standing = await salary_structures(db, line, last, [staff.id])
    losses = (await loss_units(db, month, last, [staff.id]))[staff.id]
    loss = {day: units for day, units in losses.items() if first <= day <= end}
    fixed, result.issue = prorate(month, first, end, rates[staff.id], loss)
    result.payable_days = eligible_working_days(month, first, end)
    result.lop_units = sum(units or 0 for units in loss.values())
    result.lop_days = result.lop_units / 4
    result.paid_days = max(0.0, result.payable_days - result.lop_days)
    current = structure_for_month(rates[staff.id], month, end)
    monthly = current[1] if current else {}
    # The structure in force at month end, plus any component an earlier
    # structure paid this month, so the paid column sums to the payroll item.
    result.components = [
        AttendanceBreakdownComponent(
            key=key,
            label=SPECIAL_ALLOWANCES.get(key, key),
            monthly_paise=monthly.get(key, 0),
            paid_paise=fixed.get(key, 0),
        )
        for key in dict.fromkeys([*monthly, *fixed])
    ]
    rows = (
        await db.scalars(
            select(AttendanceDay).where(
                AttendanceDay.staff_profile_id == staff.id,
                AttendanceDay.day.between(month, last),
            )
        )
    ).all()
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
    return result
