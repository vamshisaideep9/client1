"""Attendance clock and effective-dated policy. Every clock write locks its staff row."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.session as db_session
from app.core.deps import CurrentUser
from app.models.attendance import (
    ATTENDANCE_POLICY_LOCK,
    AttendanceDay,
    AttendanceEmployment,
    AttendanceHoliday,
    AttendanceLineHoliday,
    AttendanceMonthRevision,
    AttendancePolicy,
    AttendanceRecurringHoliday,
    AttendanceRequest,
)
from app.models.audit_log import AuditAction
from app.models.notification import Notification, NotificationType
from app.models.profile import (
    ProfileScope,
    ProfileStatus,
    StaffProfile,
    StaffRole,
    SubAdminAccessProfile,
)
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.models.user import User, UserStatus
from app.schemas.attendance import LOP_LEAVE_TYPE, AttendancePolicyInput, AttendancePolicyState
from app.services.attendance_sessions import (
    DEFAULT_LATE_PENALTY_RULE,
    IST,
    late_login,
    late_penalty_units,
    midnight_after,
    session_coverage,
)
from app.services.audit_log import record
from app.services.sub_admin_access import read_access

STAFF_ROLES = (StaffRole.TELECALLER, StaffRole.EMPLOYEE, StaffRole.SUB_ADMIN)
DAY = timedelta(days=1)


class AttendanceError(Exception):
    status = 409
    field: str | None = None


class AttendanceForbidden(AttendanceError):
    status = 403


class AttendanceNotFound(AttendanceError):
    status = 404


class AttendanceInvalid(AttendanceError):
    """A refused value. ``field`` is the request field it was sent in, when the
    rule belongs to one; the router then answers with a located 422."""

    status = 422

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


def utc_now() -> datetime:
    return datetime.now(UTC)


def require_punch_window(now: datetime) -> None:
    if not time(9, 15) <= now.astimezone(IST).time() < time(18, 45):
        raise AttendanceError(
            "Timeout: attendance login opens at 9:15 am and logout closes at 6:45 pm IST."
        )


def work_date(now: datetime) -> date:
    return now.astimezone(IST).date()


def shift_start(day: date, policy: AttendancePolicy) -> datetime:
    return datetime.combine(day, time.min, IST) + timedelta(minutes=policy.shift_start_minute)


def shift_cutoff(day: date, policy: AttendancePolicy) -> datetime:
    if policy.session_clock:
        return midnight_after(day)
    # Leave room for a late check-out through the next daily shift start.
    return shift_start(day, policy) + DAY


async def policy_for(db: AsyncSession, day: date) -> AttendancePolicy | None:
    return await db.scalar(
        select(AttendancePolicy)
        .where(AttendancePolicy.effective_from <= day)
        .order_by(AttendancePolicy.effective_from.desc(), AttendancePolicy.version.desc())
        .limit(1)
    )


async def policy_periods(db: AsyncSession, start: date, end: date) -> list[AttendancePolicy]:
    """The versions in force on some day from ``start`` to ``end``, in order.
    Each one governs from its ``effective_from`` until the next one starts;
    on a shared start date the higher version wins, as in ``policy_for``."""
    periods = [policy] if (policy := await policy_for(db, start)) else []
    for policy in await db.scalars(
        select(AttendancePolicy)
        .where(AttendancePolicy.effective_from > start, AttendancePolicy.effective_from <= end)
        .order_by(AttendancePolicy.effective_from, AttendancePolicy.version)
    ):
        if periods and periods[-1].effective_from == policy.effective_from:
            periods[-1] = policy
        else:
            periods.append(policy)
    return periods


def policy_in_force(periods: list[AttendancePolicy], day: date) -> AttendancePolicy | None:
    """The version from ``policy_periods`` that governs ``day``."""
    current = None
    for policy in periods:
        if policy.effective_from > day:
            break
        current = policy
    return current


async def require_policy(db: AsyncSession, day: date) -> AttendancePolicy:
    policy = await policy_for(db, day)
    if policy is None:
        raise AttendanceError("An Admin must configure attendance before it opens.")
    return policy


async def closed_months(db: AsyncSession, start: date, end: date) -> set[date]:
    return set(
        await db.scalars(
            select(AttendanceMonthRevision.month).where(
                AttendanceMonthRevision.month.between(start.replace(day=1), end.replace(day=1)),
                AttendanceMonthRevision.reopened_at.is_(None),
            )
        )
    )


async def ensure_period_open(db: AsyncSession, start: date, end: date) -> None:
    if await closed_months(db, start, end):
        raise AttendanceError(
            "An Admin must reopen the closed attendance month before editing these dates."
        )


def allows_personal_attendance(role: str, policy: AttendancePolicy | None) -> bool:
    return policy is not None and (role != StaffRole.SUB_ADMIN or policy.session_clock)


async def policy_state(
    db: AsyncSession, *, can_configure_leave_rules: bool = False
) -> AttendancePolicyState:
    today = work_date(utc_now())
    return AttendancePolicyState(
        can_configure_leave_rules=can_configure_leave_rules,
        active=await policy_for(db, today),
        scheduled=await db.scalar(
            select(AttendancePolicy)
            .where(AttendancePolicy.effective_from > today)
            .order_by(AttendancePolicy.effective_from.desc(), AttendancePolicy.version.desc())
            .limit(1)
        ),
    )


async def lock_actor(db: AsyncSession, actor: CurrentUser) -> StaffProfile:
    """Recheck the identity, role and status before any owner-session write."""
    profile = await db.scalar(
        select(StaffProfile)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.id == actor.staff_profile_uuid,
            StaffProfile.auth_user_uuid == actor.id,
            StaffProfile.role == actor.role,
            StaffProfile.status == ProfileStatus.ACTIVE,
            User.status == UserStatus.ACTIVE,
        )
        .with_for_update(of=(StaffProfile, User))
    )
    if profile is None:
        raise AttendanceForbidden("Your staff assignment is no longer active.")
    if (
        profile.role in (StaffRole.ADMIN, StaffRole.SUB_ADMIN)
        and profile.scope != ProfileScope.PLATFORM
    ):
        raise AttendanceForbidden("This action requires a platform staff account.")
    return profile


async def lock_staff(db: AsyncSession, profile_id: UUID) -> StaffProfile:
    profile = await db.scalar(
        select(StaffProfile)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.id == profile_id,
            StaffProfile.role.in_(STAFF_ROLES),
            StaffProfile.status == ProfileStatus.ACTIVE,
            User.status == UserStatus.ACTIVE,
        )
        .with_for_update(of=(StaffProfile, User))
    )
    if profile is None:
        raise AttendanceNotFound("Staff member not found.")
    return profile


async def managers_for(
    db: AsyncSession,
    target: StaffProfile,
    manager_id: UUID | None = None,
    *,
    business_line: str | None = None,
    include_direct: bool = True,
) -> set[UUID]:
    """Lock matching memberships and teams through the decision commit."""
    criteria = [
        StaffTeamMember.staff_profile_uuid == target.id,
        StaffTeam.member_role == target.role.value,
        StaffTeam.archived_at.is_(None),
    ]
    if manager_id is not None:
        criteria.append(StaffTeam.manager_staff_profile_uuid == manager_id)
    if business_line is not None:
        criteria.append(StaffTeam.business_line == business_line)
    manager_rows = (
        await db.execute(
            select(StaffProfile.auth_user_uuid, StaffTeam.business_line, SubAdminAccessProfile)
            .join(StaffTeamMember, StaffTeamMember.team_uuid == StaffTeam.id)
            .join(StaffProfile, StaffProfile.id == StaffTeam.manager_staff_profile_uuid)
            .join(User, User.id == StaffProfile.auth_user_uuid)
            .outerjoin(
                SubAdminAccessProfile, SubAdminAccessProfile.staff_profile_uuid == StaffProfile.id
            )
            .where(
                *criteria,
                StaffProfile.role == StaffRole.SUB_ADMIN,
                StaffProfile.status == ProfileStatus.ACTIVE,
                User.status == UserStatus.ACTIVE,
            )
            .with_for_update(read=True, of=(StaffTeam, StaffTeamMember))
        )
    ).all()
    managers = {
        auth_user_uuid
        for auth_user_uuid, line, access_row in manager_rows
        if access_row is None or line in read_access(access_row).lines_for("team_manager", "review")
    }
    # A direct assignment grants attendance reach only for records with a recorded line.
    if include_direct and business_line is not None:
        direct = (
            await db.execute(
                select(StaffProfile.auth_user_uuid, SubAdminAccessProfile)
                .join(AttendanceEmployment, AttendanceEmployment.reviewer_id == StaffProfile.id)
                .join(User, User.id == StaffProfile.auth_user_uuid)
                .outerjoin(
                    SubAdminAccessProfile,
                    SubAdminAccessProfile.staff_profile_uuid == StaffProfile.id,
                )
                .where(
                    AttendanceEmployment.staff_profile_id == target.id,
                    AttendanceEmployment.business_line == business_line,
                    StaffProfile.id == manager_id if manager_id else True,
                    StaffProfile.role == StaffRole.SUB_ADMIN,
                    StaffProfile.scope == ProfileScope.PLATFORM,
                    StaffProfile.status == ProfileStatus.ACTIVE,
                    User.status == UserStatus.ACTIVE,
                )
                .with_for_update(read=True, of=AttendanceEmployment)
            )
        ).one_or_none()
        if direct is not None and (
            direct[1] is None
            or business_line in read_access(direct[1]).lines_for("team_manager", "review")
        ):
            managers.add(direct[0])
    return managers


async def audit(
    db: AsyncSession,
    actor: CurrentUser,
    action: str,
    *,
    entity_id: UUID | None = None,
    detail: dict | None = None,
) -> None:
    await record(
        db,
        action=AuditAction.ATTENDANCE_UPDATED,
        entity_type="staff_attendance",
        entity_uuid=entity_id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        detail={"operation": action, **(detail or {})},
    )


async def configure_policy(
    actor: CurrentUser, values: AttendancePolicyInput
) -> AttendancePolicyState:
    async with db_session.AsyncSessionLocal() as db:
        admin = await lock_actor(db, actor)
        await db.execute(select(func.pg_advisory_xact_lock(ATTENDANCE_POLICY_LOCK)))
        latest = await db.scalar(
            select(AttendancePolicy).order_by(AttendancePolicy.version.desc()).limit(1)
        )
        today = work_date(utc_now())
        if latest and latest.session_clock and not values.session_clock:
            raise AttendanceInvalid("The session clock cannot be replaced by the legacy clock.")
        effective_from = today + DAY if latest else today
        if values.session_clock and not (latest and latest.session_clock):
            effective_from = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        if latest:
            effective_from = max(effective_from, latest.effective_from)
        values_dict = values.model_dump()
        previous_rules = latest.monthly_leave_rules if latest else {}
        previous_retention = latest.certificate_retention_days if latest else None
        if "monthly_leave_rules" not in values.model_fields_set:
            values_dict["monthly_leave_rules"] = previous_rules
        if "certificate_retention_days" not in values.model_fields_set:
            values_dict["certificate_retention_days"] = previous_retention
        previous_late_rule = latest.late_penalty_rule if latest else DEFAULT_LATE_PENALTY_RULE
        if "late_penalty_rule" not in values.model_fields_set:
            values_dict["late_penalty_rule"] = previous_late_rule
        rules = values_dict["monthly_leave_rules"]
        retention = values_dict["certificate_retention_days"]
        if (
            any(rule["certificate_after_days"] is not None for rule in rules.values())
            and retention is None
        ):
            raise AttendanceInvalid("Set certificate retention before requiring a certificate.")
        if not rules.keys() <= values.leave_quotas.keys():
            raise AttendanceInvalid("Keep leave types with monthly rules in the policy.")
        if rules != previous_rules or retention != previous_retention:
            if not admin.is_primary_admin:
                raise AttendanceForbidden("Only Main Admin may configure monthly leave rules.")
            revised_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
            effective_from = max(effective_from, revised_month)
            if effective_from.day != 1:
                effective_from = (effective_from.replace(day=28) + timedelta(days=4)).replace(day=1)
            affected_types = {
                kind
                for kind in previous_rules.keys() | rules.keys()
                if previous_rules.get(kind) != rules.get(kind) or retention != previous_retention
            }
            if affected_types and await db.scalar(
                select(AttendanceRequest.id)
                .where(
                    AttendanceRequest.status.in_(("pending", "approved")),
                    AttendanceRequest.leave_type.in_(affected_types),
                    AttendanceRequest.end_day >= effective_from,
                )
                .limit(1)
            ):
                raise AttendanceError(
                    "Resolve existing future leave before changing its monthly rules."
                )
        new = AttendancePolicy(
            version=latest.version + 1 if latest else 1,
            effective_from=effective_from,
            updated_by=actor.id,
            **values_dict,
        )
        if latest is not None and set(new.weekly_off) != set(latest.weekly_off):
            # The new version decides the weekly off for every day from its start.
            async def still_off(row: AttendanceDay) -> str:
                return await day_without_clock(db, row.day, new, row.business_line)

            await require_days_off_kept(db, [AttendanceDay.day >= effective_from], still_off)
        # A changed late-login rule needs no recalculation of recorded loss of
        # pay: a revision starts tomorrow at the earliest, and only a login
        # already made can be late. Closed months end before today, so they
        # never change; later late logins pay by the version in force that day.
        if latest is not None and effective_from <= today:
            raise AttendanceError("A policy revision must start after today.")
        db.add(new)
        detail = {"version": new.version, "effective_from": effective_from.isoformat()}
        if new.late_penalty_rule != previous_late_rule:
            detail["late_penalty_rule"] = {
                "before": previous_late_rule,
                "after": new.late_penalty_rule,
            }
        await audit(db, actor, "configure_policy", detail=detail)
        await db.commit()
        return await policy_state(db, can_configure_leave_rules=admin.is_primary_admin)


async def configure_holiday(
    actor: CurrentUser, day: date, name: str | None, business_line: str | None = None
) -> None:
    async with db_session.AsyncSessionLocal() as db:
        await lock_actor(db, actor)
        await db.execute(select(func.pg_advisory_xact_lock(ATTENDANCE_POLICY_LOCK)))
        today = work_date(utc_now())
        if day < today:
            raise AttendanceInvalid("Holiday changes cannot alter past work dates.")
        await require_policy(db, today)
        holiday = (
            await db.get(AttendanceLineHoliday, (business_line, day))
            if business_line is not None
            else await db.get(AttendanceHoliday, day)
        )
        if name is None and holiday is not None:
            criteria = [AttendanceDay.day == day]
            if business_line is not None:
                criteria.append(AttendanceDay.business_line == business_line)

            async def still_off(row: AttendanceDay) -> str:
                return await day_without_clock(
                    db,
                    row.day,
                    await require_policy(db, row.day),
                    row.business_line,
                    skip_global=business_line is None,
                    skip_line=business_line is not None,
                )

            await require_days_off_kept(db, criteria, still_off)
        recorded = select(AttendanceDay.staff_profile_id).where(AttendanceDay.day == day)
        if business_line is None:
            recorded = recorded.where(AttendanceDay.leave_units > 0)
        else:
            recorded = recorded.where(AttendanceDay.business_line == business_line)
        used = await db.scalar(recorded.limit(1))
        if used is not None:
            raise AttendanceError("This calendar date already has attendance or approved leave.")
        if name is None:
            if holiday is None:
                raise AttendanceNotFound("Holiday not found.")
            await db.delete(holiday)
        elif holiday is None:
            db.add(
                AttendanceLineHoliday(business_line=business_line, day=day, name=name)
                if business_line is not None
                else AttendanceHoliday(day=day, name=name)
            )
        else:
            holiday.name = name
        await audit(
            db,
            actor,
            "remove_holiday" if name is None else "set_holiday",
            detail={"day": day.isoformat(), "business_line": business_line},
        )
        await db.commit()


async def day_without_clock(
    db: AsyncSession,
    day: date,
    policy: AttendancePolicy,
    business_line: str | None = None,
    *,
    skip_global: bool = False,
    skip_line: bool = False,
    skip_series: UUID | None = None,
) -> str:
    """The calendar day for ``business_line``. The ``skip_*`` arguments leave
    out one holiday, to ask what the day becomes once that holiday is removed."""
    if (
        business_line is not None
        and not skip_line
        and await db.get(AttendanceLineHoliday, (business_line, day))
    ):
        return "holiday"
    if not skip_global and await db.get(AttendanceHoliday, day) is not None:
        return "holiday"
    if await recurring_holiday_on(db, day, business_line, skip_series=skip_series) is not None:
        return "holiday"
    return "week_off" if day.weekday() in policy.weekly_off else "absent"


def _recurring_on(day: date, business_line: str | None):
    """Yearly series that fall on ``day`` for every line or for this line."""
    lines = [AttendanceRecurringHoliday.business_line.is_(None)]
    if business_line is not None:
        lines.append(AttendanceRecurringHoliday.business_line == business_line)
    return select(AttendanceRecurringHoliday).where(
        AttendanceRecurringHoliday.month == day.month,
        AttendanceRecurringHoliday.day == day.day,
        AttendanceRecurringHoliday.starts_on <= day,
        or_(
            AttendanceRecurringHoliday.ends_on.is_(None),
            AttendanceRecurringHoliday.ends_on >= day,
        ),
        or_(*lines),
    )


async def recurring_holiday_on(
    db: AsyncSession, day: date, business_line: str | None, *, skip_series: UUID | None = None
) -> AttendanceRecurringHoliday | None:
    query = _recurring_on(day, business_line)
    if skip_series is not None:
        query = query.where(AttendanceRecurringHoliday.id != skip_series)
    return await db.scalar(query.limit(1))


async def require_days_off_kept(
    db: AsyncSession, criteria: list, still_off: Callable[[AttendanceDay], Awaitable[str]]
) -> None:
    """Refuse a calendar change that would turn a day with approved, not yet
    worked work on holiday into a working day (client feedback round 6).

    Work on holiday approved ahead keeps the day off it was approved for, so
    without this check a removed holiday or weekly off would leave a paid day
    off on a working day. ``still_off`` gives the row's calendar day after the
    change. Callers hold the exclusive attendance policy lock, which every
    request submission and decision shares."""
    rows = list(
        await db.scalars(
            select(AttendanceDay)
            .where(
                AttendanceDay.adjustments.has_key("holiday_work"),
                AttendanceDay.check_in.is_(None),
                *criteria,
            )
            .order_by(AttendanceDay.day)
        )
    )
    stranded = sorted({row.day for row in rows if await still_off(row) == "absent"})
    if stranded:
        dates = ", ".join(f"{day:%d %b %Y}" for day in stranded)
        raise AttendanceError(
            f"This change would make {dates} a working day, but work on holiday is"
            " approved there. Cancel those work-on-holiday approvals first."
        )


async def _occurrence_has_attendance(
    db: AsyncSession, month: int, day: int, starts_on: date, business_line: str | None
) -> bool:
    """Attendance or approved leave already recorded on a future occurrence.
    Like a one-off holiday: any leave on an all-line date, any attendance on
    a line date."""
    recorded = select(AttendanceDay.staff_profile_id).where(
        AttendanceDay.day >= starts_on,
        func.extract("month", AttendanceDay.day) == month,
        func.extract("day", AttendanceDay.day) == day,
    )
    if business_line is None:
        recorded = recorded.where(AttendanceDay.leave_units > 0)
    else:
        recorded = recorded.where(AttendanceDay.business_line == business_line)
    return await db.scalar(recorded.limit(1)) is not None


async def start_recurring_holiday(
    actor: CurrentUser, day: date, name: str, business_line: str | None = None
) -> None:
    """Repeat a holiday on ``day``'s month and day every year from ``day``.
    Only today or later, so past and closed months never change."""
    async with db_session.AsyncSessionLocal() as db:
        await lock_actor(db, actor)
        await db.execute(select(func.pg_advisory_xact_lock(ATTENDANCE_POLICY_LOCK)))
        today = work_date(utc_now())
        if day < today:
            raise AttendanceInvalid("Holiday changes cannot alter past work dates.")
        await require_policy(db, today)
        line = (
            AttendanceRecurringHoliday.business_line.is_(None)
            if business_line is None
            else AttendanceRecurringHoliday.business_line == business_line
        )
        existing = await db.scalar(
            select(AttendanceRecurringHoliday.id).where(
                line,
                AttendanceRecurringHoliday.month == day.month,
                AttendanceRecurringHoliday.day == day.day,
                AttendanceRecurringHoliday.ends_on.is_(None),
            )
        )
        if existing is not None:
            raise AttendanceError("This date already repeats every year.")
        if await _occurrence_has_attendance(db, day.month, day.day, day, business_line):
            raise AttendanceError("A future occurrence already has attendance or approved leave.")
        series = AttendanceRecurringHoliday(
            business_line=business_line,
            month=day.month,
            day=day.day,
            name=name,
            starts_on=day,
            created_by=actor.id,
        )
        db.add(series)
        await db.flush()
        await audit(
            db,
            actor,
            "start_yearly_holiday",
            detail={
                "recurring_id": str(series.id),
                "starts_on": day.isoformat(),
                "business_line": business_line,
            },
        )
        await db.commit()


async def stop_recurring_holiday(actor: CurrentUser, holiday_id: UUID) -> None:
    """Stop a yearly holiday after today: occurrences up to today stay as
    they were; a series that has not started yet is removed."""
    async with db_session.AsyncSessionLocal() as db:
        await lock_actor(db, actor)
        await db.execute(select(func.pg_advisory_xact_lock(ATTENDANCE_POLICY_LOCK)))
        series = await db.get(AttendanceRecurringHoliday, holiday_id, with_for_update=True)
        if series is None:
            raise AttendanceNotFound("Holiday not found.")
        today = work_date(utc_now())
        if series.ends_on is not None and series.ends_on <= today:
            raise AttendanceError("This holiday has already stopped repeating.")
        # The occurrences after today that this series still makes holidays.
        criteria = [
            AttendanceDay.day > today,
            AttendanceDay.day >= series.starts_on,
            func.extract("month", AttendanceDay.day) == series.month,
            func.extract("day", AttendanceDay.day) == series.day,
        ]
        if series.ends_on is not None:
            criteria.append(AttendanceDay.day <= series.ends_on)
        if series.business_line is not None:
            criteria.append(AttendanceDay.business_line == series.business_line)

        async def still_off(row: AttendanceDay) -> str:
            return await day_without_clock(
                db,
                row.day,
                await require_policy(db, row.day),
                row.business_line,
                skip_series=series.id,
            )

        await require_days_off_kept(db, criteria, still_off)
        if series.starts_on > today:
            await db.delete(series)
        else:
            series.ends_on = today
        await audit(
            db,
            actor,
            "stop_yearly_holiday",
            detail={
                "recurring_id": str(holiday_id),
                "ends_on": None if series.starts_on > today else today.isoformat(),
                "business_line": series.business_line,
            },
        )
        await db.commit()


def require_employment_days(
    employment: AttendanceEmployment | None,
    start: date,
    end: date,
    *,
    fields: tuple[str, str] | None = None,
) -> None:
    """``fields`` names the request fields the two dates came from, if any."""
    if employment is None:
        return
    before = start < employment.start_day
    if before or (employment.end_day and end > employment.end_day):
        raise AttendanceInvalid(
            "Choose dates within your recorded employment period.",
            field=fields[0 if before else 1] if fields else None,
        )


def late_check_in(row: AttendanceDay, policy: AttendancePolicy) -> bool:
    """Whether the recorded login is late. Approved on-duty work excuses it;
    a missed/wrong punch does not (that needs a late waiver)."""
    if row.check_in is None:
        return False
    if not policy.session_clock:
        return row.check_in > shift_start(row.day, policy) + timedelta(minutes=policy.grace_minutes)
    return (
        late_login(row.day, row.check_in)
        and row.calendar_status == "absent"
        and "morning" not in row.leave_sessions
        and "on_duty" not in row.adjustments
    )


def credited_present(row: AttendanceDay) -> bool:
    """Approved on-duty work or a missed/wrong punch counts the whole day as
    present without changing its recorded punches (client feedback round 5)."""
    return "on_duty" in row.adjustments or "missed_punch" in row.adjustments


def apply_clock_result(row: AttendanceDay, policy: AttendancePolicy) -> None:
    if row.check_out is None:
        row.worked_minutes = 0
        credited = credited_present(row)
        # A login closed without a logout (or no login) has no late mark,
        # unless an approved missed/wrong punch makes it a present day.
        row.late = "missed_punch" in row.adjustments and late_check_in(row, policy)
        calendar = row.calendar_status
        if calendar is None:
            calendar = row.status if row.status in ("holiday", "week_off") else "absent"
        row.status = "present" if credited else "on_leave" if row.leave_units else calendar
        if policy.session_clock:
            row.morning_covered = row.afternoon_covered = row.early_exit = False
            row.uncovered_units = (
                (2 - row.leave_units) * 2 if calendar == "absent" and not credited else 0
            )
        return
    if policy.session_clock:
        coverage = session_coverage(row.day, row.check_in, row.check_out)
        row.worked_minutes = coverage.minutes_worked
        row.morning_covered = coverage.morning
        row.afternoon_covered = coverage.afternoon
        row.late = late_check_in(row, policy)
        # An approved missed/wrong punch says the logout was wrong, so the day
        # shows no early exit (its punches stay as recorded).
        row.early_exit = (
            coverage.early_exit
            and row.calendar_status == "absent"
            and "missed_punch" not in row.adjustments
        )
        covered = int(coverage.morning or "morning" in row.leave_sessions) + int(
            coverage.afternoon
            or "afternoon" in row.leave_sessions
            or (coverage.morning and "early_exit" in row.adjustments)
        )
        if credited_present(row):
            covered = 2
        if not row.leave_sessions:
            covered = min(2, covered + row.leave_units)
        row.uncovered_units = (2 - covered) * 2 if row.calendar_status == "absent" else 0
        row.status = ("short_day", "half_day", "present")[covered]
        if (
            row.early_exit
            and "early_exit" not in row.adjustments
            and "on_duty" not in row.adjustments
        ):
            row.status = "short_day"
        return
    row.worked_minutes = max(0, int((row.check_out - row.check_in).total_seconds() // 60))
    row.late = late_check_in(row, policy)
    full = policy.full_day_minutes if not row.leave_units else policy.half_day_minutes
    if "missed_punch" in row.adjustments or row.worked_minutes >= full:
        row.status = "present"
    elif row.worked_minutes >= policy.half_day_minutes:
        row.status = "half_day"
    else:
        row.status = "short_day"


async def unpaid_leave_units(db: AsyncSession, rows: list[AttendanceDay]) -> dict[date, int]:
    """Half-day units of approved loss-of-pay leave on each row, from the leave
    requests that own its sessions (or the whole day)."""
    owners: dict[date, list[str]] = {}
    for row in rows:
        if row.leave_sessions:
            owners[row.day] = list(row.leave_sessions.values())
        elif row.leave_units and row.leave_request_id is not None:
            owners[row.day] = [str(row.leave_request_id)] * row.leave_units
    ids = {UUID(owner) for values in owners.values() for owner in values}
    if not ids:
        return {}
    unpaid = {
        str(request_id)
        for request_id in await db.scalars(
            select(AttendanceRequest.id).where(
                AttendanceRequest.id.in_(ids),
                AttendanceRequest.kind == "leave",
                AttendanceRequest.leave_type == LOP_LEAVE_TYPE,
            )
        )
    }
    return {day: sum(owner in unpaid for owner in values) for day, values in owners.items()}


def late_rule_on(periods: list[AttendancePolicy], day: date) -> dict:
    """The late-login rule of the policy version in force on ``day`` (round 6)."""
    policy = policy_in_force(periods, day)
    return policy.late_penalty_rule if policy is not None else DEFAULT_LATE_PENALTY_RULE


async def recalculate_late_penalties(db: AsyncSession, staff_id: UUID, day: date) -> None:
    """Call while holding the same staff lock used for punches and approvals.
    Loss of pay is the uncovered and late-penalty quarters outside leave, plus
    every quarter of approved loss-of-pay leave.

    Unwaived late logins are counted across the whole calendar month, and each
    one costs what the late-login rule of the policy version in force on its
    day says for its place in that count (client feedback round 6). A month
    with a new version from the 16th counts every late login from the 1st,
    and a late login from the 16th pays by the new rule. A version never takes
    effect on or before the day it is saved, so an earlier late day keeps the
    rule it was calculated with, closed or reopened."""
    start = day.replace(day=1)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    await db.flush()
    rows = list(
        await db.scalars(
            select(AttendanceDay)
            .join(AttendancePolicy, AttendanceDay.policy_version == AttendancePolicy.version)
            .where(
                AttendanceDay.staff_profile_id == staff_id,
                AttendanceDay.day >= start,
                AttendanceDay.day < end,
                AttendancePolicy.session_clock.is_(True),
            )
            .order_by(AttendanceDay.day)
        )
    )
    unpaid = await unpaid_leave_units(db, rows)
    periods = await policy_periods(db, start, end - DAY)
    ordinal = 0
    for row in rows:
        penalty = 0
        if row.late and "late_waiver" not in row.adjustments:
            ordinal += 1
            penalty = late_penalty_units(ordinal, late_rule_on(periods, row.day))
        if row.uncovered_units is None:
            row.lop_units = None
        else:
            outside_leave = min(4 - 2 * row.leave_units, row.uncovered_units + penalty)
            row.lop_units = min(4, 2 * unpaid.get(row.day, 0) + outside_leave)


async def close_expired_day(db: AsyncSession, row: AttendanceDay, policy: AttendancePolicy) -> None:
    if row.calendar_status is None:
        row.status = await day_without_clock(db, row.day, policy, row.business_line)
    row.system_check_out = midnight_after(row.day)
    apply_clock_result(row, policy)


async def open_day(db: AsyncSession, staff_id: UUID) -> AttendanceDay | None:
    return await db.scalar(
        select(AttendanceDay).where(
            AttendanceDay.staff_profile_id == staff_id,
            AttendanceDay.status == "checked_in",
        )
    )


async def month_losses(db: AsyncSession, staff_id: UUID, first: date, last: date) -> dict:
    """Capture the affected calendar months while the staff row is locked."""
    through = (last.replace(day=28) + timedelta(days=4)).replace(day=1)
    rows = await db.execute(
        select(AttendanceDay.day, AttendanceDay.lop_units).where(
            AttendanceDay.staff_profile_id == staff_id,
            AttendanceDay.day >= first.replace(day=1),
            AttendanceDay.day < through,
        )
    )
    return dict(rows.all())


async def notify_loss_changes(db, profile, first, last, before):
    await db.flush()
    after = await month_losses(db, profile.id, first, last)
    for day in sorted(before.keys() | after.keys()):
        previous, current = before.get(day), after.get(day)
        if (previous or 0) == (current or 0):
            continue
        impact = (
            f"{current / 4:g} days of loss of pay" if current is not None else "calculation pending"
        )
        db.add(
            Notification(
                user_uuid=profile.auth_user_uuid,
                type=NotificationType.ATTENDANCE_REQUEST_UPDATED,
                title="Attendance pay impact changed",
                body=(
                    f"{profile.staff_code} · {day:%d %b %Y} · {impact}. "
                    "Open your attendance calculation for the daily breakdown."
                ),
                href="/dashboard/attendance",
            )
        )


def new_day(
    staff_id: UUID,
    day: date,
    policy: AttendancePolicy,
    status: str,
    source: str,
    *,
    calendar_status: str | None = None,
    business_line: str | None = None,
) -> AttendanceDay:
    return AttendanceDay(
        staff_profile_id=staff_id,
        day=day,
        policy_version=policy.version,
        status=status,
        source=source,
        worked_minutes=0,
        leave_units=0,
        late=False,
        calendar_status=calendar_status if policy.session_clock else None,
        business_line=business_line,
        adjustments={},
        leave_sessions={},
    )


async def check_clock(actor: CurrentUser, *, checking_in: bool) -> AttendanceDay:
    async with db_session.AsyncSessionLocal() as db:
        profile = await lock_actor(db, actor)
        now = utc_now()
        day = work_date(now)
        today_policy = await require_policy(db, day)
        if not allows_personal_attendance(profile.role, today_policy):
            raise AttendanceError("Attendance for Sub Admins opens with the session clock.")
        active = await open_day(db, profile.id)
        if active is not None:
            policy = await db.get(AttendancePolicy, active.policy_version)
            before = await month_losses(db, profile.id, active.day, active.day)
            if now < midnight_after(active.day):
                if checking_in:
                    return active
                require_punch_window(now)
                active.original_check_out = active.check_out = now
                apply_clock_result(active, policy)
                if policy.session_clock:
                    await recalculate_late_penalties(db, profile.id, active.day)
                    await notify_loss_changes(db, profile, active.day, active.day, before)
                await audit(
                    db, actor, "check_out", entity_id=profile.id, detail={"day": str(active.day)}
                )
                await db.commit()
                return active
            await close_expired_day(db, active, policy)
            if policy.session_clock:
                await recalculate_late_penalties(db, profile.id, active.day)
                await notify_loss_changes(db, profile, active.day, active.day, before)
            await db.flush()

        row = await db.get(AttendanceDay, (profile.id, day))
        if not checking_in:
            if row is None or row.check_out is None:
                previous = await db.get(AttendanceDay, (profile.id, day - DAY))
                if previous is not None and previous.system_check_out is not None:
                    await db.commit()
                    return previous
                if previous is not None and previous.original_check_out is not None:
                    policy = await db.get(AttendancePolicy, previous.policy_version)
                    if now < shift_cutoff(previous.day, policy):
                        return previous
                raise AttendanceError(
                    "No open shift is available. Request an Attendance Regularization if needed."
                )
            return row
        employment = await db.get(AttendanceEmployment, profile.id)
        require_employment_days(employment, day, day)
        business_line = (
            employment.business_line
            if employment
            else (actor.business_line if today_policy.session_clock else None)
        )
        await db.execute(select(func.pg_advisory_xact_lock_shared(ATTENDANCE_POLICY_LOCK)))
        if row is not None:
            if row.check_in is not None:
                return row
            if row.leave_units == 2:
                raise AttendanceError("This date has approved full-day leave.")
        else:
            row = new_day(
                profile.id,
                day,
                today_policy,
                "checked_in",
                "clock",
                calendar_status=await day_without_clock(db, day, today_policy, business_line)
                if today_policy.session_clock
                else None,
                business_line=business_line,
            )
            db.add(row)
        policy = await db.get(AttendancePolicy, row.policy_version)
        if policy.session_clock and row.business_line not in (None, business_line):
            raise AttendanceError("This date is recorded in another business line.")
        if policy.session_clock and row.business_line is None:
            row.business_line = business_line
        require_punch_window(now)
        row.original_check_in = row.check_in = now
        row.status, row.source = "checked_in", "clock"
        row.late = (
            late_login(day, now)
            and row.calendar_status == "absent"
            and "morning" not in row.leave_sessions
            and "on_duty" not in row.adjustments
            if policy.session_clock
            else now > shift_start(day, policy) + timedelta(minutes=policy.grace_minutes)
        )
        await audit(db, actor, "check_in", entity_id=profile.id, detail={"day": str(day)})
        await db.commit()
        return row
