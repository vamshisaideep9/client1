"""Fictional payment actors and an isolated historical attendance period."""

from datetime import UTC, date, datetime, timedelta
from secrets import token_urlsafe
from urllib.parse import urlsplit

from sqlalchemy import select

from app.core.config import settings
from app.core.deps import CurrentUser
from app.core.security import hash_password
from app.models.attendance import (
    AttendanceDay,
    AttendanceEmployment,
    AttendanceMonthRevision,
    AttendancePolicy,
    AttendanceRequest,
)
from app.models.payment_run import PaymentDestination, SalaryStructure
from app.models.profile import StaffProfile, SubAdminAccessProfile
from app.models.user import User
from app.schemas.payment_runs import BeneficiaryInput
from app.scripts.demo_catalog import DEMO_PASSWORD, demo_uuid
from app.services import payment_setup

MONTH = date(2024, 4, 1)
LAST = MONTH.replace(day=30)
LINES = ("loans", "real_estate")
# Stable numbers in the project's synthetic mobile range. No OTP or message is sent.
ROSTER = (
    ("maker", "Account Manager One", "sub_admin", None),
    ("backup", "Account Manager Two", "sub_admin", None),
    ("settled", "Officer Settled", "employee", "loans"),
    ("failed", "Telecaller Failed", "telecaller", "loans"),
    ("zero", "Officer Zero Net", "employee", "loans"),
    ("blocked", "Officer Unverified", "employee", "loans"),
    ("reversed", "Officer Reversed", "employee", "real_estate"),
    ("retried", "Telecaller Retried", "telecaller", "real_estate"),
    ("cheque", "Officer Cheque", "employee", "real_estate"),
    ("queued", "Telecaller Queued", "telecaller", "real_estate"),
)


DESIGNATIONS = {
    "sub_admin": "Account Manager",
    "employee": "Field Officer",
    "telecaller": "Telecaller",
}
# Standing monthly deductions (CS-031): PF and Professional Tax in paise, TDS in bps.
STANDING = {
    "employee": {"provident_fund_paise": 180000, "professional_tax_paise": 20000, "tds_bps": 100},
    "telecaller": {"professional_tax_paise": 20000},
}


def fixture_id(key):
    return demo_uuid("payment-training-v1:" + key)


def as_staff(user, staff):
    return CurrentUser(
        id=user.id,
        role=staff.role,
        mobile="",
        jti="dev-training",
        exp=0,
        staff_profile_uuid=staff.id,
        platform_scope="true" if staff.scope == "platform" else "false",
    )


def local_logins():
    return urlsplit(settings.PUBLIC_WEB_ORIGIN).hostname in {"localhost", "127.0.0.1", "::1"}


async def directory(db):
    now = datetime.now(UTC)
    people = {}
    local_hash = await hash_password(DEMO_PASSWORD) if local_logins() else None
    for index, (key, name, role, line) in enumerate(ROSTER, start=1):
        user = User(
            id=fixture_id("user:" + key),
            first_name="Demo",
            last_name=name,
            mobile=f"+9190000085{index:02}",
            email=f"payments.{key}@example.com",
            gender="prefer_not_to_say",
            occupation="Payment training",
            location="Demo",
            password_hash=local_hash or await hash_password(token_urlsafe(32)),
            status="active",
            phone_verified_at=now,
            email_verified_at=now,
        )
        db.add(user)
        await db.flush()
        staff = StaffProfile(
            id=fixture_id("staff:" + key),
            auth_user_uuid=user.id,
            role=role,
            scope="line" if line else "platform",
            business_line=line,
            staff_code=f"PAY-DEMO{index:02}",
            status="active",
            designation=DESIGNATIONS[role],
        )
        db.add(staff)
        await db.flush()
        if not line:
            db.add(
                SubAdminAccessProfile(
                    staff_profile_uuid=staff.id,
                    status="active",
                    version=1,
                    grants=[
                        {
                            "assignment": "account_manager",
                            "business_line": dept,
                            "actions": ["view", "prepare", "payroll"],
                        }
                        for dept in LINES
                    ],
                )
            )
        people[key] = as_staff(user, staff)
    await db.flush()
    return people


async def restrict_hosted_accounts(db):
    if local_logins():
        return
    for key, _name, _role, line in ROSTER:
        staff = await db.get(StaffProfile, fixture_id("staff:" + key))
        staff.status = "inactive"
        if not line:
            access = await db.get(SubAdminAccessProfile, staff.id)
            access.status, access.grants = "pending", []
            user = await db.get(User, staff.auth_user_uuid)
            user.status = "suspended"


async def destination(db, person, admin, line, *, method="vpa", verify=True):
    if await db.get(PaymentDestination, (person.id, line)):
        return
    data = BeneficiaryInput.model_validate(
        {
            "method": method,
            "destination": {"vpa": f"training{person.id.hex[:8]}@demo"} if method == "vpa" else {},
        }
    )
    await payment_setup.save_destination(db, person, line, data)
    if verify:
        row = await db.get(PaymentDestination, (person.id, line))
        await payment_setup.verify_destination(db, admin, line, person.id, row.version, data)


async def attendance(db, people, checker):
    # Never close a shared operational month or change an existing close.
    if (
        await db.scalar(
            select(AttendanceMonthRevision.version).where(AttendanceMonthRevision.month == MONTH)
        )
        or await db.scalar(
            select(AttendanceEmployment.staff_profile_id)
            .where(
                AttendanceEmployment.start_day <= LAST,
                (AttendanceEmployment.end_day.is_(None)) | (AttendanceEmployment.end_day >= MONTH),
            )
            .limit(1)
        )
        or await db.scalar(
            select(AttendanceDay.staff_profile_id)
            .where(AttendanceDay.day.between(MONTH, LAST))
            .limit(1)
        )
    ):
        raise RuntimeError(
            "The historical training month already has attendance. No fixtures written."
        )
    # Reuse the installed policy as day provenance without changing attendance settings.
    policy = await db.scalar(
        select(AttendancePolicy.version).order_by(AttendancePolicy.effective_from).limit(1)
    )
    if policy is None:
        # An empty development database has no policy until the first configuration.
        baseline = AttendancePolicy(
            version=1,
            effective_from=MONTH,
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
        db.add(baseline)
        await db.flush()
        policy = baseline.version
    from app.services.attendance_month_close import _totals

    for key, _name, role, line in ROSTER:
        if not line:
            continue
        person = people[key]
        start = MONTH.replace(day=15) if key == "retried" else MONTH
        db.add(
            AttendanceEmployment(
                staff_profile_id=person.staff_profile_uuid,
                start_day=start,
                end_day=LAST,
                business_line=line,
                version=1,
            )
        )
        db.add(
            SalaryStructure(
                staff_id=person.staff_profile_uuid,
                effective_from=start,
                business_line=line,
                entered_by=people["maker"].id,
                components={
                    "Basic": 1800000 if role == "employee" else 1500000,
                    "House rent allowance": 400000,
                    "Travel allowance": 100000,
                },
                **STANDING[role],
            )
        )
        await db.flush()
        leave_day = start + timedelta(days=2)
        leave = AttendanceRequest(
            id=fixture_id("leave:" + key),
            staff_profile_id=person.staff_profile_uuid,
            requester_id=person.id,
            kind="leave",
            status="approved",
            start_day=leave_day,
            end_day=leave_day,
            reason="Training paid leave",
            leave_type="casual",
            approved_units={leave_day.isoformat(): 2},
            business_line=line,
            created_at=datetime.now(UTC),
        )
        db.add(leave)
        await db.flush()
        for offset in range((LAST - start).days + 1):
            day = start + timedelta(days=offset)
            loss = {3: 1, 4: 2, 5: 4}.get(offset, 0)
            status = {2: "on_leave", 4: "half_day", 5: "absent"}.get(
                offset, "week_off" if day.weekday() == 6 else "present"
            )
            db.add(
                AttendanceDay(
                    staff_profile_id=person.staff_profile_uuid,
                    day=day,
                    business_line=line,
                    policy_version=policy,
                    status=status,
                    leave_units=2 if status == "on_leave" else 0,
                    worked_minutes={"present": 480, "half_day": 240}.get(status, 0),
                    source="leave" if status == "on_leave" else "clock",
                    leave_request_id=leave.id if status == "on_leave" else None,
                    lop_units=loss,
                    late=loss == 1,
                )
            )
        await destination(
            db,
            person,
            checker,
            line,
            method="cheque" if key == "cheque" else "vpa",
            verify=key != "blocked",
        )
    await db.flush()
    totals = [row.model_dump(mode="json") for row in await _totals(db, MONTH, LAST)]
    db.add(
        AttendanceMonthRevision(month=MONTH, version=1, closed_at=datetime.now(UTC), totals=totals)
    )
    await db.flush()
