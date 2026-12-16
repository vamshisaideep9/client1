"""Synthetic payroll months for PostgreSQL-backed payroll tests. Fictional data only."""

from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select

from app.core.deps import CurrentUser
from app.db import session as database
from app.models.attendance import (
    AttendanceDay,
    AttendanceEmployment,
    AttendanceMonthRevision,
    AttendancePolicy,
    AttendanceRolloverState,
)
from app.models.payment_run import PaymentDestination, SalaryStructure
from app.models.profile import StaffRole
from app.schemas.payment_runs import BeneficiaryInput
from app.services import payment_setup
from app.tests.contest_support import seed_staff


def unique_month(base: int = 1000, span: int = 190, month: int = 8) -> date:
    """A historical month no other suite uses, so reruns never collide."""
    return date(base + uuid4().int % span, month, 1)


def last_day(month: date) -> date:
    return month.replace(day=monthrange(month.year, month.month)[1])


async def attendance_policy(month: date, late_penalty_rule: dict | None = None) -> int:
    """A session-clock policy version from ``month`` (any start date), with the
    default late-login rule unless one is given."""
    async with database.AsyncSessionLocal() as db, db.begin():
        version = (await db.scalar(select(func.max(AttendancePolicy.version))) or 0) + 1
        rule = {"late_penalty_rule": late_penalty_rule} if late_penalty_rule else {}
        db.add(
            AttendancePolicy(
                **rule,
                version=version,
                effective_from=month,
                shift_start_minute=570,
                shift_minutes=540,
                grace_minutes=15,
                half_day_minutes=240,
                full_day_minutes=480,
                weekly_off=[6],
                leave_quotas={},
                session_clock=True,
                monthly_leave_rules={},
            )
        )
    return version


async def close_month(month: date) -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            AttendanceMonthRevision(month=month, version=1, totals=[], closed_at=datetime.now(UTC))
        )


def person(user, staff) -> CurrentUser:
    role = getattr(staff.role, "value", staff.role)
    return CurrentUser(
        id=user.id,
        role=role,
        mobile="",
        jti="synthetic",
        exp=0,
        platform_scope="true" if role in ("admin", "sub_admin") else "false",
        staff_profile_uuid=staff.id,
    )


async def enroll(
    role: StaffRole,
    month: date,
    policy: int,
    checker: CurrentUser,
    *,
    entered_by: CurrentUser,
    components: dict[str, int],
    line: str = "loans",
    start: date | None = None,
    loss: dict[date, int] | None = None,
    standing: dict[str, int] | None = None,
    existing: CurrentUser | None = None,
) -> CurrentUser:
    """Employ a fictional staff member for the whole month with a verified UPI destination."""
    if existing is None:
        user, staff = await seed_staff(
            role, business_line=None if role == StaffRole.SUB_ADMIN else line
        )
        who = person(user, staff)
    else:
        who = existing
    first = start or month
    end = last_day(month)
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            AttendanceEmployment(
                staff_profile_id=who.staff_profile_uuid,
                start_day=first,
                # Bounded to the month so other suites can close or seed later months.
                end_day=end,
                business_line=line,
                version=1,
            )
        )
        db.add(AttendanceRolloverState(staff_profile_id=who.staff_profile_uuid, through_day=end))
        day = first
        while day <= end:
            db.add(
                AttendanceDay(
                    staff_profile_id=who.staff_profile_uuid,
                    day=day,
                    policy_version=policy,
                    status="week_off" if day.weekday() == 6 else "present",
                    source="clock",
                    business_line=line,
                    lop_units=(loss or {}).get(day, 0),
                )
            )
            day += timedelta(days=1)
        db.add(
            SalaryStructure(
                staff_id=who.staff_profile_uuid,
                effective_from=first,
                business_line=line,
                components=components,
                entered_by=entered_by.id,
                **(standing or {}),
            )
        )
    data = BeneficiaryInput.model_validate(
        {"method": "vpa", "destination": {"vpa": f"synthetic{who.id.hex[:8]}@demo"}}
    )
    async with database.AsyncSessionLocal() as db, db.begin():
        await payment_setup.save_destination(db, who, line, data)
    async with database.AsyncSessionLocal() as db, db.begin():
        row = await db.get(PaymentDestination, (who.id, line))
        await payment_setup.verify_destination(db, checker, line, who.id, row.version, data)
    return who
