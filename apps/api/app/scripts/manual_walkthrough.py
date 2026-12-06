"""Prepare November attendance for the manually registered walkthrough staff."""

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, or_, select, text, tuple_
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.db import session as database
from app.models.attendance import (
    ATTENDANCE_POLICY_LOCK,
    AttendanceDay,
    AttendanceEmployment,
    AttendanceMonthRevision,
    AttendancePolicy,
    AttendanceRequest,
    AttendanceRolloverState,
)
from app.models.payment_run import PaymentRun
from app.models.profile import StaffProfile
from app.models.user import User
from app.schemas.attendance import LOP_LEAVE_TYPE
from app.services import attendance as clock
from app.services.attendance_codes import leave_badge, status_code
from app.services.payment_runs import transaction_lock

MONTH = date(2026, 11, 1)
DAYS = tuple(MONTH + timedelta(days=n) for n in range(30))
LAST = DAYS[-1]
DATABASE = "app_manual_walkthrough"
HOSTED_DATABASE = "app"
HOSTED_ORIGIN = "https://dev.dhanadhara.com"
LOOPBACK = {"localhost", "127.0.0.1", "::1"}


class PreparationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Actor:
    number: int
    role: str
    line: str
    example: str = ""

    @property
    def mobile(self):
        return f"+919400000{self.number}"


ROSTER = (
    Actor(115, "telecaller", "loans", "leave"),
    Actor(116, "telecaller", "loans", "absence"),
    Actor(117, "telecaller", "real_estate", "leave"),
    Actor(118, "telecaller", "real_estate", "absence"),
    Actor(119, "employee", "loans"),
    Actor(120, "employee", "loans", "half"),
    Actor(121, "employee", "real_estate"),
    Actor(122, "employee", "real_estate", "half"),
    *(Actor(n, "sub_admin", "loans") for n in (123, 124, 125, 129)),
    *(Actor(n, "sub_admin", "real_estate") for n in (126, 127, 128)),
)


def check_environment(hosted_dev=False):
    url = make_url(settings.DATABASE_URL)
    if hosted_dev:
        target_matches = (
            settings.PUBLIC_WEB_ORIGIN == HOSTED_ORIGIN
            and url.drivername == "postgresql+asyncpg"
            and url.host == "pgbouncer"
            and url.port in (None, 5432)
            and url.database == HOSTED_DATABASE
        )
    else:
        target_matches = (
            url.database == DATABASE
            and url.host in LOOPBACK | {"postgres", "pgbouncer", "db"}
            and urlsplit(settings.PUBLIC_WEB_ORIGIN).hostname in LOOPBACK
        )
    if (
        settings.ENV != "development"
        or not target_matches
        or url.query
        or settings.RAZORPAY_KEY_ID
        or settings.RAZORPAY_KEY_SECRET
        or settings.FINANCE_RUNS_LIVE_RELEASE
    ):
        raise PreparationError(
            "Check the selected development origin, database target, and mock payment settings."
        )
    if clock.work_date(clock.utc_now()) <= LAST:
        raise PreparationError("November 2026 must be complete.")


async def profiles(db, *, lock):
    people = {}
    query = (
        select(User.mobile, User.email, User.status, StaffProfile)
        .join(StaffProfile, StaffProfile.auth_user_uuid == User.id)
        .where(User.mobile.in_([actor.mobile for actor in ROSTER]))
        .order_by(StaffProfile.id)
    )
    rows = await db.execute(query.with_for_update(of=(StaffProfile, User)) if lock else query)
    for mobile, email, status, staff in rows:
        if mobile in people:
            raise PreparationError("A demo staff login has more than one staff profile.")
        people[mobile] = (email, status, staff)
    for actor in ROSTER:
        record = people.get(actor.mobile)
        if record is None:
            raise PreparationError(f"Create the manual staff login ending in {actor.number}.")
        email, status, staff = record
        platform = actor.role == "sub_admin"
        if (
            email != f"manual.{actor.number}@example.com"
            or status != "active"
            or staff.status != "active"
            or staff.role != actor.role
            or staff.business_line != (None if platform else actor.line)
            or staff.scope != ("platform" if platform else "line")
        ):
            raise PreparationError(
                f"Check the identity, department and active role of login {actor.number}."
            )
    return {actor: people[actor.mobile][2] for actor in ROSTER}


async def calendars(db, *, allow_bootstrap):
    if allow_bootstrap and not await db.scalar(select(func.count()).select_from(AttendancePolicy)):
        db.add(
            AttendancePolicy(
                version=1,
                effective_from=MONTH,
                shift_start_minute=570,
                shift_minutes=540,
                grace_minutes=15,
                half_day_minutes=240,
                full_day_minutes=480,
                weekly_off=[6],
                session_clock=True,
                leave_quotas={"casual": 24},
                monthly_leave_rules={},
            )
        )
        await db.flush()
    result = {"loans": {}, "real_estate": {}}
    for day in DAYS:
        policy = await clock.policy_for(db, day)
        if not policy or not policy.session_clock:
            raise PreparationError("A session-clock policy must cover all of November 2026.")
        for line, entries in result.items():
            entries[day] = (policy, await clock.day_without_clock(db, day, policy, line))
    return result


def paid_leave_kind(policy):
    for key, quota in sorted(policy.leave_quotas.items()):
        if (
            key != LOP_LEAVE_TYPE
            and quota >= 2
            and policy.monthly_leave_rules.get(key, {}).get("accrual_units", 2) >= 2
        ):
            return key
    raise PreparationError("The attendance policy needs a paid leave type allowing a full day.")


def example_day(actor, calendar):
    if not actor.example:
        return None
    first = 12 if actor.example == "half" else 10
    for day, (policy, status) in calendar.items():
        if day.day >= first and status == "absent":
            if actor.example == "leave":
                paid_leave_kind(policy)
            return day
    raise PreparationError(f"No eligible work date for login {actor.number}.")


def expected_day(actor, staff, day, calendar, special_day):
    policy, status = calendar
    row = clock.new_day(
        staff.id, day, policy, status, "rollover", calendar_status=status, business_line=actor.line
    )
    request = None
    example = actor.example if day == special_day else ""
    if example == "leave":
        kind = paid_leave_kind(policy)
        request_id = uuid5(NAMESPACE_URL, f"dhanadhara/manual-walkthrough/{staff.id}/{day}")
        units = {day.isoformat(): 2}
        request = AttendanceRequest(
            id=request_id,
            staff_profile_id=staff.id,
            requester_id=staff.auth_user_uuid,
            kind="leave",
            status="approved",
            start_day=day,
            end_day=day,
            leave_type=kind,
            reason="Manual walkthrough attendance fixture",
            approved_units=units,
            monthly_charges=units if kind in policy.monthly_leave_rules else {},
            two_stage=True,
            half_day=False,
            decisions=[],
            business_line=actor.line,
            created_at=datetime.combine(day, time.min, clock.IST),
        )
        row.source = "leave"
        row.leave_request_id = request_id
        row.leave_units = 2
        row.leave_sessions = dict.fromkeys(("morning", "afternoon"), str(request_id))
    elif status == "absent" and example != "absence":
        # The session clock defines fixed IST sessions, independent of the
        # legacy shift thresholds. Its coverage calculation assigns HD at 13:30.
        row.source = "clock"
        row.check_in = row.original_check_in = datetime.combine(day, time(9, 30), clock.IST)
        end = time(13, 30) if example == "half" else time(18, 30)
        row.check_out = row.original_check_out = datetime.combine(day, end, clock.IST)
    clock.apply_clock_result(row, policy)
    # All demo punches are on time and the only leave is paid.
    row.lop_units = row.uncovered_units
    return row, request


def matches(stored, expected):
    return all(
        getattr(stored, col.key) == getattr(expected, col.key) for col in expected.__table__.columns
    )


async def prepare_staff(db, actor, staff, calendar, check, *, hosted_dev=False):
    employment = await db.get(AttendanceEmployment, staff.id)
    # A new login may already have a default enrollment dated on registration.
    # Preserve explicit dates, reviewers and edited assignments.
    default_enrollment = (
        employment is not None
        and employment.start_day == clock.work_date(staff.created_at)
        and employment.start_day > LAST
        and employment.version == 1
        and employment.end_day is None
        and employment.reviewer_id is None
        and employment.business_line == actor.line
    )
    extending = employment is None or default_enrollment
    if (
        hosted_dev
        and extending
        and clock.work_date(staff.created_at) > LAST
        and await clock.closed_months(db, MONTH, clock.work_date(staff.created_at))
    ):
        raise PreparationError("Backdating this enrollment would change a closed period.")
    if employment is None and not check:
        db.add(
            AttendanceEmployment(
                staff_profile_id=staff.id, start_day=MONTH, business_line=actor.line
            )
        )
    elif hosted_dev and default_enrollment and not check:
        employment.start_day = MONTH
        employment.version += 1
    elif (
        employment is None
        or employment.start_day > MONTH
        or employment.business_line != actor.line
        or (employment.end_day is not None and employment.end_day < LAST)
    ):
        raise PreparationError(f"Check November employment for login {actor.number}.")

    query = select(AttendanceDay).where(
        AttendanceDay.staff_profile_id == staff.id, AttendanceDay.day.between(MONTH, LAST)
    )
    stored = {row.day: row for row in await db.scalars(query)}
    requests = {
        r.id: r
        for r in await db.scalars(
            select(AttendanceRequest).where(
                AttendanceRequest.staff_profile_id == staff.id,
                AttendanceRequest.start_day <= LAST,
                AttendanceRequest.end_day >= MONTH,
            )
        )
    }
    special_day = example_day(actor, calendar)
    badges = {}
    for day in DAYS:
        expected, request = expected_day(actor, staff, day, calendar[day], special_day)
        if request:
            existing = requests.pop(request.id, None)
            if existing is None and not check:
                db.add(request)
                await db.flush()
            elif existing is None or not matches(existing, request):
                raise PreparationError(
                    f"Missing or conflicting paid leave for login {actor.number}."
                )
            badges[day] = leave_badge(request.leave_type).code
        if day not in stored and not check:
            db.add(expected)
        elif day not in stored or not matches(stored[day], expected):
            raise PreparationError(
                f"Missing or conflicting attendance for login {actor.number} on {day}."
            )
    if requests:
        raise PreparationError(
            f"Existing attendance requests overlap November for login {actor.number}."
        )
    cursor = await db.get(AttendanceRolloverState, staff.id)
    if check and (cursor is None or cursor.through_day < LAST):
        raise PreparationError(f"November rollover is incomplete for login {actor.number}.")
    if (
        employment
        and employment.start_day < MONTH
        and (cursor is None or cursor.through_day < MONTH - clock.DAY)
    ):
        raise PreparationError("Complete earlier attendance rollover before preparing November.")
    if cursor is None:
        db.add(AttendanceRolloverState(staff_profile_id=staff.id, through_day=LAST))
    elif cursor.through_day < LAST:
        cursor.through_day = LAST
    elif hosted_dev and extending and cursor.through_day > LAST and not check:
        # A cursor set from the later registration date may have skipped the
        # intervening December dates. Let the normal scheduler process them.
        cursor.through_day = LAST
    await db.flush()
    observed = list(await db.scalars(query))
    counts = Counter(badges.get(row.day) or status_code(row) for row in observed)
    loss_days = sum(row.lop_units for row in observed) / 4
    return (
        f"{actor.number},{actor.line},{len(observed)},"
        + " ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        + f",{loss_days:g}"
    )


async def hosted_period(db, *, lock):
    if lock:
        for line in ("loans", "real_estate"):
            await transaction_lock(db, f"finance:{line}:salary:{MONTH}")
    # A reopened month still has historical payroll inputs recorded in its revision.
    if await db.scalar(
        select(AttendanceMonthRevision.version)
        .where(AttendanceMonthRevision.month == MONTH)
        .limit(1)
    ):
        raise PreparationError("November has a prior close revision on this server.")
    if await db.scalar(
        select(PaymentRun.id)
        .where(PaymentRun.category == "salary", PaymentRun.month == MONTH)
        .limit(1)
    ):
        raise PreparationError("A November salary run already exists on this server.")


async def readiness_report(db):
    await hosted_period(db, lock=False)
    calendar = await calendars(db, allow_bootstrap=False)
    for actor in ROSTER:
        example_day(actor, calendar[actor.line])
    contacts = [(f"+919400000{n}", f"manual.{n}@example.com") for n in range(101, 131)]
    mobiles, emails = zip(*contacts, strict=True)
    found, paired = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(tuple_(User.mobile, User.email).in_(contacts)),
            ).where(or_(User.mobile.in_(mobiles), func.lower(User.email).in_(emails)))
        )
    ).one()
    if found != paired:
        raise PreparationError(
            "A reserved registration identifier is already in use by a different account."
        )
    return (
        f"November is open with a supported policy and no salary run. "
        f"{found}/30 roster identity pairs already registered. "
        "Staff roles and attendance are checked during preparation."
    )


async def prepare(db, *, check, hosted_dev=False):
    people = await profiles(db, lock=not check)
    if not check:
        await db.execute(select(func.pg_advisory_xact_lock(ATTENDANCE_POLICY_LOCK)))
    if hosted_dev:
        await hosted_period(db, lock=not check)
    if await clock.closed_months(db, MONTH, LAST):
        raise PreparationError("November attendance is already closed.")
    calendar = await calendars(db, allow_bootstrap=not (check or hosted_dev))
    return [
        await prepare_staff(db, actor, staff, calendar[actor.line], check, hosted_dev=hosted_dev)
        for actor, staff in people.items()
    ]


async def run(check=False, *, hosted_dev=False, readiness=False):
    if readiness and (not hosted_dev or check):
        raise PreparationError("Use --readiness with --hosted-dev before the walkthrough.")
    check_environment(hosted_dev)
    async with database.AsyncSessionLocal.begin() as db:
        if check or readiness:
            await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        if await db.scalar(select(func.current_database())) != (
            HOSTED_DATABASE if hosted_dev else DATABASE
        ):
            raise PreparationError("Database connection does not target the selected rehearsal.")
        if hosted_dev:
            # The service uses the existing owner connection. A restricted session
            # could hide previous payroll or collisions and report false readiness.
            hidden = await db.scalar(
                text(
                    """SELECT EXISTS (
                        SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                        WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
                        AND pg_catalog.row_security_active(c.oid)
                        AND (c.relname LIKE 'attendance_%'
                             OR c.relname IN ('staff_profiles', 'auth_users', 'payment_runs'))
                    )"""
                )
            )
            if hidden:
                raise PreparationError(
                    "The API service connection cannot verify all rehearsal prerequisites."
                )
        if readiness:
            return await readiness_report(db)
        report = await prepare(db, check=check, hosted_dev=hosted_dev)
    return "login_suffix,department,days,attendance_codes,loss_of_pay_days\n" + "\n".join(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hosted-dev",
        action="store_true",
        help="Target the designated dev server from its API container.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--readiness",
        action="store_true",
        help="Read-only hosted prerequisites check before registering accounts.",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="Verify existing November attendance without writing it.",
    )
    try:
        args = parser.parse_args()
        print(asyncio.run(run(args.check, hosted_dev=args.hosted_dev, readiness=args.readiness)))
    except PreparationError as exc:
        parser.exit(1, f"{exc}\n")
    except (SQLAlchemyError, OSError) as exc:
        parser.exit(1, f"Database unavailable or rejected the rehearsal ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()
