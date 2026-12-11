"""Load a role walkthrough: named logins plus payments, payroll and round 4 data.

Run from the API container (development only):

    uv run python -m app.scripts.seed_role_walkthrough [--credentials] [--reset-passwords]

It creates one platform Admin, one Sub Admin holding every assignment on both
departments and, per department, an Account Manager, a Team Manager, a
Relationship Manager, two Telecallers, two Officers, two Agents and three
Clients (``role_walkthrough_roster``). New accounts get random passwords that
are printed once and never stored; a rerun prints "(unchanged)".

The data goes through the product's own services wherever they accept it,
acting as the right person: access grants, teams, attendance enrolment,
attendance requests and their two-stage review, the month close, salary
structures, statutory details, payment destinations, TDS and GST rates, salary
advances, Team Manager payroll requests, payment runs (claim, save, submit,
approve, retry), RazorpayX webhook settlement on synthetic ``pout_training_``
ids, Agent lead capture, expiry and resubmission, lead reassignment, client
Relationship Manager assignment and notes. Past dates that no service accepts
(clock punches, leave already taken, advances paid in September and October,
earnings records, leads and client records) are inserted as fixtures the same
way the other seeders do. Settled Agent and Client payments have their ledger
date moved to the planned payment day, so weekly, monthly and yearly
statements have history. Every row has a fixed id in its own UUIDv5 namespace;
reruns insert only what is missing and change nothing else.

Refused outside ``ENV=development``, with any Razorpay key, or with live batch
release on. Email and push copies of notifications are switched off for this
process, so no provider is called. Each scenario runs in its own transaction;
one that the database refuses (for example a month another user left with a
pending request) is skipped with its reason and the rest continue.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import func, select, text, update

from app.core.config import settings
from app.core.deps import CurrentUser, _set_rls_context
from app.core.security import generate_temp_password, hash_password, validate_password_policy
from app.db import base as _model_registry  # noqa: F401  # load every ORM model first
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
from app.models.audit_log import AuditAction
from app.models.client_relationship import ClientRelationshipManager
from app.models.commission import Commission
from app.models.contest import Contest, ContestResult
from app.models.fee_cashback import FeeCashback
from app.models.lead import Lead, LeadOrigin, LeadStatus
from app.models.loan import FinancialServiceEnquiry, LoanApplication, LoanStatus, LoanType
from app.models.notification import Notification
from app.models.payment_run import PaymentDestination, PaymentRun, PaymentRunItem, SalaryStructure
from app.models.payout import Payout, PayoutStatus
from app.models.payroll_request import PayrollRequest
from app.models.profile import (
    AgentProfile,
    ClientProfile,
    ProfileScope,
    ProfileStatus,
    StaffProfile,
    StaffRole,
    SubAdminAccessProfile,
)
from app.models.property import Property
from app.models.property_deal import PropertyDeal, PropertyDealStatus
from app.models.referral import Referral
from app.models.salary_advance import SalaryAdvance
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.models.statutory_profile import StaffStatutoryProfile
from app.models.task import Task, TaskStatus, TaskType
from app.models.tds import TdsOverride
from app.models.transaction import Transaction
from app.models.user import User, UserStatus
from app.schemas.attendance import (
    LOP_LEAVE_TYPE,
    AttendanceAdjustmentInput,
    AttendanceCorrectionInput,
    AttendanceDecisionInput,
    AttendanceEmploymentInput,
    AttendanceLeaveInput,
    AttendanceMonthAction,
)
from app.schemas.payment_runs import (
    BeneficiaryInput,
    DesignationInput,
    RunAction,
    RunPeriod,
    RunSelection,
    SalaryInput,
)
from app.schemas.payroll_components import SalaryAdvanceInput, StatutoryProfileInput
from app.schemas.payroll_requests import PayrollRequestDecision, PayrollRequestInput
from app.schemas.staff_teams import StaffTeamCreate
from app.schemas.sub_admin_access import RelationshipActivityInput, SubAdminAccessUpdate
from app.scripts.role_walkthrough_roster import (
    AUGUST,
    BY_KEY,
    DECEMBER,
    EARLIEST_RUN_DAY,
    LAST_FIXTURE_DAY,
    LINE_LABELS,
    LINES,
    PAY_MONTHS,
    PAYROLL_STAFF,
    ROSTER,
    SUB_ADMIN_KEYS,
    Person,
    grants_for,
    month_end,
    prospect_mobile,
    wt_uuid,
)
from app.services import attendance as clock
from app.services import (
    attendance_employment,
    attendance_month_close,
    attendance_requests,
    client_relationships,
    payment_setup,
    payments,
    payroll_requests,
    referrals,
    salary_advances,
    staff_teams,
    statutory_profiles,
    tds,
    team_manager,
)
from app.services import leads as leads_service
from app.services import payment_runs as runs
from app.services.audit_log import record
from app.services.fee_cashbacks import create_fee_cashback
from app.services.finance_access import finance_access
from app.services.payment_candidates import candidates
from app.services.payroll_calculation import totals
from app.services.sub_admin_access import read_access, update_access

IST = ZoneInfo("Asia/Kolkata")
# A RazorpayX payout id is "pout_" and 14 characters, so these can never match one.
TRAINING_GATEWAY_PREFIX = "pout_training_"
NOTE = "Role walkthrough"


class WalkthroughConflict(RuntimeError):
    """A roster identity belongs to an account this seed does not own."""


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------


def today_ist() -> date:
    return datetime.now(IST).date()


def dev_only() -> None:
    if (
        settings.ENV != "development"
        or settings.FINANCE_RUNS_LIVE_RELEASE
        or settings.RAZORPAY_KEY_ID
        or settings.RAZORPAY_KEY_SECRET
    ):
        raise RuntimeError(
            "The role walkthrough is development-only and requires empty provider "
            "credentials with live batch release off."
        )


def calendar_ready(today: date | None = None) -> None:
    if (today or today_ist()) < EARLIEST_RUN_DAY:
        raise RuntimeError("The role walkthrough needs November 2026 to be complete.")


def quiet_providers() -> None:
    """Switch off email and push copies of notifications for this process only."""
    settings.NOTIFICATION_EMAIL_ENABLED = False
    for name in ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"):
        if hasattr(settings, name):
            setattr(settings, name, "")


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


@dataclass
class Report:
    done: list[tuple[str, str]] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)

    def ok(self, scenario: str, how: str) -> None:
        self.done.append((scenario, how))

    def skip(self, scenario: str, reason: str) -> None:
        self.skipped.append((scenario, reason))


def reason_of(exc: BaseException) -> str:
    if isinstance(exc, HTTPException):
        return str(exc.detail)
    if isinstance(exc, clock.AttendanceError):
        return str(exc) or type(exc).__name__
    text = str(exc).splitlines()[0] if str(exc) else ""
    return f"{type(exc).__name__}: {text}"[:300]


async def attempt(report: Report, scenario: str, action: Callable[[], Awaitable[Any]]) -> bool:
    try:
        await action()
    except WalkthroughConflict:
        raise
    except Exception as exc:  # each scenario is independent; record why it stopped
        report.skip(scenario, reason_of(exc))
        return False
    return True


# ---------------------------------------------------------------------------
# People and sessions
# ---------------------------------------------------------------------------


@dataclass
class Who:
    person: Person | None
    user_id: UUID
    profile_id: UUID
    role: str
    line: str | None
    platform: bool = False

    @property
    def actor(self) -> CurrentUser:
        params: dict[str, Any] = {}
        if self.role == "agent":
            params["agent_profile_uuid"] = self.profile_id
        elif self.role == "client":
            params["client_profile_uuid"] = self.profile_id
        else:
            params["staff_profile_uuid"] = self.profile_id
            params["platform_scope"] = "true" if self.platform else "false"
        return CurrentUser(
            id=self.user_id,
            role=self.role,
            mobile=self.person.mobile if self.person else "",
            jti="role-walkthrough",
            exp=0,
            business_line=None if self.platform else self.line,
            **params,
        )


@dataclass
class Ctx:
    report: Report
    people: dict[str, Who] = field(default_factory=dict)
    main_admin: Who | None = None
    passwords: dict[str, str | None] = field(default_factory=dict)

    def __getitem__(self, key: str) -> Who:
        return self.people[key]


@asynccontextmanager
async def rls_session(who: Who):
    """A request-style session: api_user with the person's RLS context."""
    async with database.AsyncSessionLocal() as db:
        await _set_rls_context(
            db,
            user_uuid=str(who.user_id),
            role=who.role,
            business_line="" if who.platform else (who.line or ""),
            client_profile_uuid=str(who.profile_id) if who.role == "client" else "",
            agent_profile_uuid=str(who.profile_id) if who.role == "agent" else "",
            staff_profile_uuid=str(who.profile_id) if who.role not in ("agent", "client") else "",
            platform_scope="true" if who.platform else "false",
        )
        yield db


@asynccontextmanager
async def owner_session():
    """The owner session the finance and attendance routes use, in one transaction."""
    async with database.AsyncSessionLocal() as db, db.begin():
        yield db


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------


async def _primary_admin(db) -> Who:
    staff = await db.scalar(
        select(StaffProfile).where(
            StaffProfile.is_primary_admin.is_(True),
            StaffProfile.status == ProfileStatus.ACTIVE,
            StaffProfile.role == StaffRole.ADMIN,
        )
    )
    if staff is None:
        raise RuntimeError("No active Main Admin; seed the Admin account first.")
    return Who(None, staff.auth_user_uuid, staff.id, "admin", None, platform=True)


async def _assert_identity_free(db, person: Person, user_id: UUID) -> None:
    by_mobile = await db.scalar(select(User.id).where(User.mobile == person.mobile))
    by_email = await db.scalar(
        select(User.id).where(func.lower(User.email) == person.email.lower())
    )
    for owner, what in ((by_mobile, "mobile"), (by_email, "email")):
        if owner is not None and owner != user_id:
            raise WalkthroughConflict(f"The {what} for {person.key} belongs to another account.")
    for model, column in (
        (StaffProfile, StaffProfile.staff_code),
        (AgentProfile, AgentProfile.agent_code),
        (ClientProfile, ClientProfile.customer_code),
    ):
        owner = await db.scalar(select(model.auth_user_uuid).where(column == person.code))
        if owner is not None and owner != user_id:
            raise WalkthroughConflict(f"The code {person.code} belongs to another account.")
    existing = await db.get(User, user_id)
    if existing is not None and existing.mobile != person.mobile:
        raise WalkthroughConflict(f"The fixed id for {person.key} is taken by another account.")


def _profile_model(person: Person):
    return {"agent": AgentProfile, "client": ClientProfile}.get(person.role, StaffProfile)


async def ensure_accounts(db, ctx: Ctx, *, reset: bool) -> None:
    """Create missing roster accounts; never changes an existing one unless reset."""
    admin = await _primary_admin(db)
    ctx.main_admin = admin
    now = datetime.now(UTC)
    for person in ROSTER:
        user_id = wt_uuid("user:" + person.key)
        await _assert_identity_free(db, person, user_id)
        user = await db.get(User, user_id)
        password = None
        if user is None:
            password = generate_temp_password(person.mobile)
            validate_password_policy(password, person.mobile)
            user = User(
                id=user_id,
                first_name=person.first_name,
                last_name=person.last_name,
                mobile=person.mobile,
                email=person.email,
                location="Hyderabad",
                occupation="Role walkthrough",
                password_hash=await hash_password(password),
                status=UserStatus.ACTIVE,
                phone_verified_at=now,
                email_verified_at=now,
                created_by_auth_user_uuid=admin.user_id,
            )
            db.add(user)
            await db.flush()
        elif reset:
            password = generate_temp_password(person.mobile)
            validate_password_policy(password, person.mobile)
            user.password_hash = await hash_password(password)
            user.session_version += 1
        ctx.passwords[person.key] = password
        profile_id = wt_uuid(f"{person.role}:{person.key}")
        model = _profile_model(person)
        if await db.get(model, profile_id) is None:
            if person.role == "client":
                db.add(
                    ClientProfile(
                        id=profile_id,
                        auth_user_uuid=user_id,
                        business_line=person.line,
                        customer_code=person.code,
                        status=ProfileStatus.ACTIVE,
                    )
                )
            elif person.role == "agent":
                db.add(
                    AgentProfile(
                        id=profile_id,
                        auth_user_uuid=user_id,
                        agent_code=person.code,
                        business_line=person.line,
                        kyc_status="verified",
                        rera_code=(
                            f"RERA/WT/AG/{person.code[-1]}"
                            if person.line == "real_estate"
                            else None
                        ),
                        status=ProfileStatus.ACTIVE,
                        approved_by_staff_profile_uuid=admin.profile_id,
                        approved_at=now,
                    )
                )
            else:
                platform = person.role in ("admin", "sub_admin")
                db.add(
                    StaffProfile(
                        id=profile_id,
                        auth_user_uuid=user_id,
                        role=StaffRole(person.role),
                        scope=ProfileScope.PLATFORM if platform else ProfileScope.LINE,
                        business_line=None if platform else person.line,
                        staff_code=person.code,
                        status=ProfileStatus.ACTIVE,
                        created_by_auth_user_uuid=admin.user_id,
                        is_primary_admin=False,
                    )
                )
            await db.flush()
            if person.role == "client":
                await referrals.issue_code_on_session(db, user_id, skip_eligibility=True)
        ctx.people[person.key] = Who(
            person,
            user_id,
            profile_id,
            person.role,
            person.line,
            platform=person.role in ("admin", "sub_admin"),
        )


# ---------------------------------------------------------------------------
# Access, teams and attendance enrolment
# ---------------------------------------------------------------------------


async def seed_access(ctx: Ctx) -> None:
    agents = {key: who.profile_id for key, who in ctx.people.items() if who.role == "agent"}
    for key in SUB_ADMIN_KEYS:
        who = ctx[key]
        wanted = grants_for(key, agents)

        async def change(who=who, wanted=wanted, key=key) -> None:
            async with rls_session(ctx.main_admin) as db:
                current = read_access(await db.get(SubAdminAccessProfile, who.profile_id))
                if current and current.status == "active" and current.grants == wanted:
                    return
                await update_access(
                    db,
                    staff_id=who.profile_id,
                    actor_id=ctx.main_admin.user_id,
                    update=SubAdminAccessUpdate(
                        status="active",
                        grants=wanted,
                        expected_version=current.version if current else 0,
                    ),
                )
            ctx.report.ok(
                f"Access: {BY_KEY[key].label} {key}",
                "sub_admin_access.update_access as the Main Admin (audited)",
            )

        await attempt(ctx.report, f"Access grants for {key}", change)


async def seed_teams(ctx: Ctx) -> None:
    admin = ctx.main_admin
    if admin is None:
        raise RuntimeError("A Main Admin is required to create walkthrough teams.")
    for line in LINES:
        manager = ctx[f"tm-{line}"]
        for role, members, label in (
            ("telecaller", (f"tc-{line}-1", f"tc-{line}-2"), "telecallers"),
            ("employee", (f"of-{line}-1", f"of-{line}-2"), "officers"),
        ):

            async def build(line=line, manager=manager, role=role, members=members, label=label):
                async with rls_session(admin) as db:
                    team = await db.scalar(
                        select(StaffTeam).where(
                            StaffTeam.manager_staff_profile_uuid == manager.profile_id,
                            StaffTeam.business_line == line,
                            StaffTeam.member_role == role,
                            StaffTeam.archived_at.is_(None),
                        )
                    )
                    if team is None:
                        created = await staff_teams.create_team(
                            db,
                            StaffTeamCreate(
                                name=f"Walkthrough {LINE_LABELS[line]} {label}",
                                business_line=line,
                                member_role=role,
                                manager_staff_profile_uuid=manager.profile_id,
                            ),
                            actor_uuid=admin.user_id,
                            actor_role="admin",
                        )
                        team_id = created.id
                    else:
                        team_id = team.id
                    for key in members:
                        taken = await db.scalar(
                            select(StaffTeamMember.team_uuid).where(
                                StaffTeamMember.staff_profile_uuid == ctx[key].profile_id,
                                StaffTeamMember.business_line == line,
                            )
                        )
                        if taken is None:
                            await staff_teams.add_member(
                                db,
                                team_id,
                                ctx[key].profile_id,
                                actor_uuid=admin.user_id,
                                actor_role="admin",
                            )
                ctx.report.ok(
                    f"Team: {LINE_LABELS[line]} {label} managed by {manager.person.code}",
                    "staff_teams.create_team and add_member as the Main Admin",
                )

            await attempt(ctx.report, f"Team {line} {label}", build)


async def closed(db, month: date) -> bool:
    return bool(await clock.closed_months(db, month, month))


async def employment_start(person: Person) -> date:
    if person.key == "tc-loans-1":
        async with database.AsyncSessionLocal() as db:
            if not await closed(db, AUGUST):
                return AUGUST  # joined in August: hosts the pending comp-off
    if person.key == "of-real_estate-2":
        return date(2026, 9, 14)  # mid-month joiner: fewer payable days in September
    return PAY_MONTHS[0]


async def seed_employment(ctx: Ctx) -> None:
    for person in PAYROLL_STAFF:
        who = ctx[person.key]

        async def enrol(who=who, person=person) -> None:
            async with database.AsyncSessionLocal() as db:
                if await db.get(AttendanceEmployment, who.profile_id):
                    return
            await attendance_employment.save(
                ctx["admin"].actor,
                who.profile_id,
                AttendanceEmploymentInput(
                    start_day=await employment_start(person),
                    business_line=person.line,
                    reviewer_id=ctx[f"tm-{person.line}"].profile_id,
                    expected_version=0,
                ),
            )

        await attempt(ctx.report, f"Attendance enrolment for {person.key}", enrol)
    ctx.report.ok(
        "Attendance enrolment",
        "attendance_employment.save as the walkthrough Admin; Team Manager as reviewer",
    )


# ---------------------------------------------------------------------------
# Payroll setup: designations, structures, statutory details, destinations
# ---------------------------------------------------------------------------

RUPEE = 100
STRUCTURES: dict[str, dict[str, Any]] = {
    # Telecallers: ESI as a rate, Professional Tax, PF and gratuity.
    "telecaller": {
        "components": {
            "Basic": 18_000 * RUPEE,
            "house_rent_allowance": 4_000 * RUPEE,
            "mobile_allowance": 1_000 * RUPEE,
        },
        "provident_fund_paise": 2_160 * RUPEE,
        "gratuity_paise": 866 * RUPEE,
        "professional_tax_paise": 200 * RUPEE,
        "esi_bps": 75,
    },
    # Officers: petrol allowance in the structure, TDS, a fixed ESI on some.
    "employee": {
        "components": {
            "Basic": 25_000 * RUPEE,
            "house_rent_allowance": 8_000 * RUPEE,
            "mobile_allowance": 1_500 * RUPEE,
            "petrol_allowance": 2_000 * RUPEE,
        },
        "provident_fund_paise": 3_000 * RUPEE,
        "gratuity_paise": 1_203 * RUPEE,
        "professional_tax_paise": 200 * RUPEE,
        "tds_bps": 100,
    },
}
OVERRIDES = {
    "of-loans-2": {"esi_paise": 150 * RUPEE},
    "of-real_estate-1": {"gst_bps": 500, "tds_bps": 1_000},  # consultant on GST
}
DESIGNATIONS = {"telecaller": "Telecaller", "employee": "Field Officer"}
RAISE = ("of-loans-1", PAY_MONTHS[2], 28_000 * RUPEE)  # a raise from November
STATUTORY = {
    # The last Real Estate Telecaller has no statutory details (empty state).
    "tc-loans-1": ("BWTPS1234K", "100900000114", "TS/HYD/0012345/000/0000114", date(1996, 4, 12)),
    "tc-loans-2": ("CWTPJ2345L", "100900000115", "TS/HYD/0012345/000/0000115", date(1994, 9, 3)),
    "of-loans-1": ("DWTPK3456M", "100900000116", "TS/HYD/0012345/000/0000116", date(1990, 1, 25)),
    "of-loans-2": ("EWTPI4567N", "100900000117", "TS/HYD/0012345/000/0000117", date(1992, 6, 30)),
    "tc-real_estate-1": (
        "FWTPS5678P",
        "100900000134",
        "TS/HYD/0012345/000/0000134",
        date(1997, 11, 8),
    ),
    "of-real_estate-1": (
        "GWTPD6789Q",
        "100900000136",
        "TS/HYD/0012345/000/0000136",
        date(1988, 3, 17),
    ),
    "of-real_estate-2": (
        "HWTPR7890R",
        "100900000137",
        "TS/HYD/0012345/000/0000137",
        date(1993, 7, 21),
    ),
}
GENDERS = {
    "tc-loans-1": "female",
    "tc-loans-2": "male",
    "of-loans-1": "male",
    "of-loans-2": "female",
    "tc-real_estate-1": "male",
    "of-real_estate-1": "male",
    "of-real_estate-2": "female",
}
# Bank accounts for two people, cheque for one, UPI for the rest.
BANK = {
    "of-loans-1": ("HDFC0001234", "50100012340116"),
    "of-real_estate-1": ("SBIN0004567", "30200045670136"),
}
CHEQUE = "of-real_estate-2"
BLOCKED = "tc-real_estate-1"  # changes destination before November: unverified


def destination_input(key: str, *, changed: bool = False) -> BeneficiaryInput:
    if key == CHEQUE:
        return BeneficiaryInput.model_validate({"method": "cheque", "destination": {}})
    if key in BANK:
        ifsc, account = BANK[key]
        return BeneficiaryInput.model_validate(
            {"method": "bank_account", "destination": {"ifsc": ifsc, "account_number": account}}
        )
    suffix = "new" if changed else "pay"
    handle = key.replace("_", "").replace("-", ".")
    return BeneficiaryInput.model_validate(
        {"method": "vpa", "destination": {"vpa": f"wt.{handle}.{suffix}@okaxis"}}
    )


async def seed_payroll_setup(ctx: Ctx) -> None:
    for person in PAYROLL_STAFF:
        who, manager = ctx[person.key], ctx[f"am-{person.line}"]
        line = person.line

        async def setup(person=person, who=who, manager=manager, line=line) -> None:
            async with owner_session() as db:
                await finance_access(db, manager.actor, line, prepare=True, payroll=True)
                await payment_setup.set_designation(
                    db,
                    manager.actor,
                    line,
                    who.profile_id,
                    DesignationInput(designation=DESIGNATIONS[person.role]).designation,
                )
                employment = await db.get(AttendanceEmployment, who.profile_id)
                start = employment.start_day if employment else PAY_MONTHS[0]
                spec = {**STRUCTURES[person.role], **OVERRIDES.get(person.key, {})}
                if not await db.scalar(
                    select(SalaryStructure.staff_id).where(
                        SalaryStructure.staff_id == who.profile_id,
                        SalaryStructure.business_line == line,
                    )
                ):
                    await payment_setup.add_salary(
                        db,
                        manager.actor,
                        line,
                        SalaryInput(staff_id=who.profile_id, effective_from=start, **spec),
                    )
                    if person.key == RAISE[0]:
                        raised = {
                            **spec,
                            "components": {**spec["components"], "Basic": RAISE[2]},
                        }
                        await payment_setup.add_salary(
                            db,
                            manager.actor,
                            line,
                            SalaryInput(staff_id=who.profile_id, effective_from=RAISE[1], **raised),
                        )
                if person.key in STATUTORY and not await db.get(
                    StaffStatutoryProfile, who.profile_id
                ):
                    pan, uan, pf, born = STATUTORY[person.key]
                    await statutory_profiles.update(
                        db,
                        manager.actor,
                        line,
                        who.profile_id,
                        StatutoryProfileInput(
                            pan=pan,
                            uan=uan,
                            pf_number=pf,
                            date_of_birth=born,
                            gender=GENDERS[person.key],
                            work_location="Hyderabad",
                        ),
                    )
                if not await db.get(PaymentDestination, (who.user_id, line)):
                    data = destination_input(person.key)
                    await payment_setup.save_destination(db, who.actor, line, data)
                    row = await db.get(PaymentDestination, (who.user_id, line))
                    await payment_setup.verify_destination(
                        db, manager.actor, line, who.user_id, row.version, data
                    )

        await attempt(ctx.report, f"Payroll setup for {person.key}", setup)
    ctx.report.ok(
        "Salary structures, designations, statutory details and destinations",
        "payment_setup.add_salary / set_designation / save_destination / verify_destination "
        "and statutory_profiles.update as each department's Account Manager; PAN encrypted",
    )


async def seed_agent_client_rates(ctx: Ctx) -> None:
    rates = (
        ("ag-loans-1", "gst", 1_800, "GST registered Agent (18%)"),
        ("ag-loans-1", "tds", 500, "Lower deduction certificate on file (5%)"),
        ("cl-loans-1", "gst", 500, "Client registered for GST at 5%"),
    )
    for key, kind, bps, note in rates:
        who = ctx[key]
        manager = ctx[f"am-{who.line}"]

        async def save(who=who, manager=manager, kind=kind, bps=bps, note=note) -> None:
            async with owner_session() as db:
                await finance_access(db, manager.actor, who.line, prepare=True)
                if kind == "gst":
                    if await tds.gst_rate_for(db, who.user_id, who.line) == bps:
                        return
                    await tds.set_gst(db, manager.actor, who.line, who.user_id, bps, note)
                else:
                    row = await db.get(TdsOverride, (who.user_id, who.line))
                    if row is not None and row.rate_bps == bps:
                        return
                    await tds.set_override(db, manager.actor, who.line, who.user_id, bps, note)

        if await attempt(ctx.report, f"{kind.upper()} rate for {key}", save):
            ctx.report.ok(f"{kind.upper()} {bps / 100:g}% for {key}", f"tds.set_{kind}")


async def seed_recipient_destinations(ctx: Ctx) -> None:
    """Agents and Clients save UPI details; their department's Account Manager verifies them."""
    for key, who in ctx.people.items():
        if who.role not in ("agent", "client"):
            continue
        manager = ctx[f"am-{who.line}"]

        async def save(key=key, who=who, manager=manager) -> None:
            async with owner_session() as db:
                if await db.get(PaymentDestination, (who.user_id, who.line)):
                    return
                data = destination_input(key)
                await payment_setup.save_destination(db, who.actor, who.line, data)
                row = await db.get(PaymentDestination, (who.user_id, who.line))
                await finance_access(db, manager.actor, who.line, prepare=True)
                await payment_setup.verify_destination(
                    db, manager.actor, who.line, who.user_id, row.version, data
                )

        await attempt(ctx.report, f"Payment destination for {key}", save)
    ctx.report.ok(
        "Agent and Client payment destinations (UPI, verified)",
        "payment_setup.save_destination as the Agent or Client; verify_destination as the "
        "Account Manager",
    )


# ---------------------------------------------------------------------------
# Attendance
# ---------------------------------------------------------------------------

STAFF_INDEX = {person.key: index for index, person in enumerate(PAYROLL_STAFF)}
# Clock punches (IST) that produce each code through apply_clock_result.
PUNCHES = {
    "P": (time(9, 25), time(18, 40)),
    "LT": (time(10, 5), time(18, 45)),
    "EE": (time(9, 20), time(17, 0)),
    "HD": (time(9, 20), time(13, 45)),
    "AL": (time(9, 30), None),
    "FIX": (time(9, 28), time(16, 5)),  # corrected later to a full day
}
# Working-day ordinal in the month for each exception code.
ORDINALS = {"LT": 2, "EE": 3, "HD": 4, "A": 5, "AL": 6, "CL": 7, "SL": 8, "LOP": 9, "OD": 10}
FIX_ORDINAL = 11


def codes_for(key: str, month: date) -> set[str]:
    """Which exception codes a person shows in a month (everyone has one late login)."""
    i, m = STAFF_INDEX[key], month.month
    codes = {"LT"}
    codes.add("EE" if (i + m) % 2 == 0 else "HD")
    if (i + m) % 3 == 0:
        codes.add("A")
    if (i + m) % 3 == 1:
        codes.add("AL")
    leave = (i + m) % 4
    codes.add({0: "CL", 1: "SL", 2: "LOP", 3: "CL"}[leave])
    return codes


@dataclass(frozen=True)
class RequestPlan:
    name: str
    key: str
    kind: str  # on_duty | correction | late_waiver | early_exit | holiday_work | comp_off
    month: date
    outcome: str  # approved | rejected | pending
    sunday: int = 0  # the n-th Sunday for holiday work and comp-off


REQUESTS = (
    RequestPlan("OD approved", "tc-loans-2", "on_duty", PAY_MONTHS[0], "approved"),
    RequestPlan("Correction approved", "of-loans-2", "correction", PAY_MONTHS[0], "approved"),
    RequestPlan("WOH approved", "of-loans-1", "holiday_work", PAY_MONTHS[1], "approved", 2),
    RequestPlan("Comp-off approved", "of-loans-1", "comp_off", PAY_MONTHS[1], "approved", 2),
    RequestPlan("OD approved", "of-real_estate-1", "on_duty", PAY_MONTHS[1], "approved"),
    RequestPlan(
        "Late waiver approved", "tc-real_estate-2", "late_waiver", PAY_MONTHS[1], "approved"
    ),
    RequestPlan("WOH approved", "tc-real_estate-1", "holiday_work", PAY_MONTHS[2], "approved", 3),
    RequestPlan(
        "Early exit waiver rejected", "of-real_estate-2", "early_exit", PAY_MONTHS[2], "rejected"
    ),
    RequestPlan("Correction rejected", "tc-loans-1", "correction", PAY_MONTHS[2], "rejected"),
    RequestPlan("WOH approved", "tc-loans-1", "holiday_work", AUGUST, "approved", 5),
    RequestPlan("Comp-off pending", "tc-loans-1", "comp_off", AUGUST, "pending", 5),
)
FORCED = {("of-real_estate-2", PAY_MONTHS[2]): {"EE"}}


def working_days(month: date, weekly_off: list[int]) -> list[date]:
    days, day = [], month
    while day.month == month.month:
        if day.weekday() not in weekly_off:
            days.append(day)
        day += timedelta(days=1)
    return days


def nth_weekly_off(month: date, weekly_off: list[int], n: int) -> date | None:
    found, day = 0, month
    while day.month == month.month:
        if day.weekday() in weekly_off:
            found += 1
            if found == n:
                return day
        day += timedelta(days=1)
    return None


def at(day: date, moment: time) -> datetime:
    return datetime.combine(day, moment, IST)


def day_plan(key: str, month: date, weekly_off: list[int]) -> dict[date, str]:
    """The code planned for each exceptional day of a month (others: P / SUN / H)."""
    if month == DECEMBER:
        plan = {}
        if key == "of-loans-1":
            plan[date(2026, 12, 2)] = "FIX"  # pending correction
        if key == "tc-real_estate-1":
            plan[date(2026, 12, 3)] = "OD"  # pending on duty
        return plan
    work = working_days(month, weekly_off)
    plan: dict[date, str] = {}
    if month != AUGUST:
        for code in codes_for(key, month) | FORCED.get((key, month), set()):
            plan[work[ORDINALS[code] - 1]] = code
    for request in REQUESTS:
        if request.key != key or request.month != month:
            continue
        if request.kind == "on_duty":
            plan[work[ORDINALS["OD"] - 1]] = "OD"
        elif request.kind == "correction":
            plan[work[FIX_ORDINAL - 1]] = "FIX"
        elif request.kind == "holiday_work":
            sunday = nth_weekly_off(month, weekly_off, request.sunday)
            if sunday:
                plan[sunday] = "WORKED_OFF"
                if month == AUGUST:
                    # The comp-off day off stays free: the next working day.
                    later = [d for d in work if d > sunday]
                    if later:
                        plan[later[0]] = "FREE"
        elif request.kind == "comp_off":
            sunday = nth_weekly_off(month, weekly_off, request.sunday)
            later = [d for d in work if sunday and d > sunday]
            if later:
                plan[later[0]] = "FREE"
    return plan


async def leave_types(policy: AttendancePolicy) -> tuple[str, str]:
    quotas = list((policy.leave_quotas or {}).keys())
    casual = next((k for k in quotas if k in ("casual", "casual_leave", "cl")), None)
    sick = next((k for k in quotas if k in ("sick", "sick_leave", "sl")), None)
    return casual or "casual", sick or "sick"


async def _fixture_leave(db, who: Who, day: date, leave_type: str, policy, ctx: Ctx) -> UUID:
    request_id = wt_uuid(f"leave:{who.person.key}:{day.isoformat()}")
    if await db.get(AttendanceRequest, request_id) is None:
        decided = at(day - timedelta(days=3), time(11, 0))
        tm, admin = ctx[f"tm-{who.line}"], ctx["admin"]
        decisions = []
        if policy.session_clock:
            decisions.append(
                {
                    "status": "approved",
                    "actor_id": str(tm.user_id),
                    "actor_role": "sub_admin",
                    "at": decided.isoformat(),
                    "note": "Recommended",
                    "stage": "recommendation",
                }
            )
        decisions.append(
            {
                "status": "approved",
                "actor_id": str(admin.user_id),
                "actor_role": "admin",
                "at": (decided + timedelta(hours=2)).isoformat(),
                "note": "Approved",
                "stage": "decision",
            }
        )
        db.add(
            AttendanceRequest(
                id=request_id,
                staff_profile_id=who.profile_id,
                requester_id=who.user_id,
                kind="leave",
                status="approved",
                start_day=day,
                end_day=day,
                reason={
                    LOP_LEAVE_TYPE: "Personal work (unpaid)",
                }.get(leave_type, "Planned leave"),
                leave_type=leave_type,
                half_day=False,
                approved_units={day.isoformat(): 2},
                decisions=decisions,
                created_at=at(day - timedelta(days=5), time(10, 0)),
                business_line=who.line,
                two_stage=policy.session_clock,
                monthly_charges={},
            )
        )
        await db.flush()
    return request_id


async def _write_day(db, ctx: Ctx, who: Who, day: date, code: str | None) -> None:
    """One fixture day, built the way the clock, the rollover and leave approval build it."""
    if await db.get(AttendanceDay, (who.profile_id, day)) is not None:
        return
    policy = await clock.require_policy(db, day)
    calendar = await clock.day_without_clock(db, day, policy, who.line)
    if code == "WORKED_OFF" and calendar == "absent":
        code = None  # the planned weekly off is a working day under this policy
    if calendar != "absent" and code != "WORKED_OFF":
        # A weekly off or holiday nobody worked (SUN / H), as the rollover writes it.
        row = clock.new_day(
            who.profile_id,
            day,
            policy,
            calendar,
            "rollover",
            calendar_status=calendar,
            business_line=who.line,
        )
        row.uncovered_units = row.lop_units = 0
        db.add(row)
        return
    if calendar == "absent" and code in ("A", "OD", "FREE"):
        # No punch: absent (A), or the base day of an on-duty or comp-off request.
        row = clock.new_day(
            who.profile_id,
            day,
            policy,
            "absent",
            "rollover",
            calendar_status="absent",
            business_line=who.line,
        )
        row.uncovered_units = row.lop_units = 4
        db.add(row)
        return
    if calendar == "absent" and code in ("CL", "SL", "LOP"):
        casual, sick = await leave_types(policy)
        kind = {"CL": casual, "SL": sick, "LOP": LOP_LEAVE_TYPE}[code]
        request_id = await _fixture_leave(db, who, day, kind, policy, ctx)
        row = clock.new_day(
            who.profile_id,
            day,
            policy,
            "on_leave",
            "leave",
            calendar_status="absent",
            business_line=who.line,
        )
        row.leave_units, row.leave_request_id = 2, request_id
        row.leave_sessions = dict.fromkeys(("morning", "afternoon"), str(request_id))
        row.uncovered_units = row.lop_units = 0
        db.add(row)
        return
    start, end = PUNCHES["P"] if code in (None, "WORKED_OFF") else PUNCHES.get(code, PUNCHES["P"])
    row = clock.new_day(
        who.profile_id,
        day,
        policy,
        "checked_in",
        "clock",
        calendar_status=calendar,
        business_line=who.line,
    )
    row.check_in = row.original_check_in = at(day, start)
    db.add(row)
    if end is None:
        await clock.close_expired_day(db, row, policy)  # the system's midnight logout (AL)
        return
    row.check_out = row.original_check_out = at(day, end)
    clock.apply_clock_result(row, policy)


async def _has_days(db, who: Who, month: date) -> bool:
    return bool(
        await db.scalar(
            select(AttendanceDay.day)
            .where(
                AttendanceDay.staff_profile_id == who.profile_id,
                AttendanceDay.day.between(month, month_end(month)),
            )
            .limit(1)
        )
    )


async def seed_attendance_days(ctx: Ctx) -> None:
    """Clock days for August (one person), September to November and 1-3 December."""

    async def write() -> None:
        async with owner_session() as db:
            await db.execute(
                text("SELECT pg_advisory_xact_lock(:k)"), {"k": ATTENDANCE_POLICY_LOCK}
            )
            if not await db.scalar(select(AttendancePolicy.version).limit(1)):
                db.add(
                    AttendancePolicy(
                        version=1,
                        effective_from=AUGUST,
                        shift_start_minute=570,
                        shift_minutes=540,
                        grace_minutes=15,
                        half_day_minutes=240,
                        full_day_minutes=480,
                        weekly_off=[6],
                        leave_quotas={},
                        session_clock=True,
                        monthly_leave_rules={},
                        updated_by=ctx["admin"].user_id,
                    )
                )
                await db.flush()
            months = [AUGUST, *PAY_MONTHS, DECEMBER]
            frozen = {m for m in months if await closed(db, m)}
            missed: set[date] = set()
            unclocked: set[date] = set()
            written = 0
            last_day = min(LAST_FIXTURE_DAY, today_ist() - timedelta(days=1))
            for person in PAYROLL_STAFF:
                who = ctx[person.key]
                employment = await db.get(AttendanceEmployment, who.profile_id)
                if employment is None:
                    continue
                for month in months:
                    first = max(month, employment.start_day)
                    end = min(month_end(month), last_day)
                    if first > end:
                        continue
                    if month in frozen:
                        if not await _has_days(db, who, month):
                            missed.add(month)
                        continue
                    policies = [await clock.policy_for(db, first), await clock.policy_for(db, end)]
                    if not all(policy is not None and policy.session_clock for policy in policies):
                        unclocked.add(month)
                        continue
                    plan = day_plan(person.key, month, list(policies[1].weekly_off or []))
                    day = first
                    while day <= end:
                        before = await db.get(AttendanceDay, (who.profile_id, day))
                        await _write_day(db, ctx, who, day, plan.get(day))
                        written += before is None
                        day += timedelta(days=1)
                    await clock.recalculate_late_penalties(db, who.profile_id, first)
                cursor = await db.get(AttendanceRolloverState, who.profile_id)
                if cursor is None:
                    db.add(
                        AttendanceRolloverState(
                            staff_profile_id=who.profile_id, through_day=last_day
                        )
                    )
                elif cursor.through_day < last_day:
                    cursor.through_day = last_day
            if missed:
                ctx.report.skip(
                    "Attendance days in " + ", ".join(f"{m:%B}" for m in sorted(missed)),
                    "That month is already closed on this database and a closed month is never "
                    "edited; an Admin can reopen it and the seed can be rerun.",
                )
            if unclocked:
                ctx.report.skip(
                    "Attendance days in " + ", ".join(f"{m:%B}" for m in sorted(unclocked)),
                    "No session-clock attendance policy covers that month; payroll, the "
                    "attendance codes and regularizations all need it.",
                )
            ctx.report.ok(
                f"Attendance days ({written} new)",
                "Fixture clock days computed by attendance.apply_clock_result / "
                "close_expired_day / recalculate_late_penalties: P, LT, EE, HD, A, AL, SUN, "
                "H where configured, CL, SL and LOP leave",
            )

    await attempt(ctx.report, "Attendance days", write)


async def _request_exists(who: Who, plan: RequestPlan, day: date) -> AttendanceRequest | None:
    kind = {"correction": "correction"}.get(plan.kind, "adjustment")
    async with database.AsyncSessionLocal() as db:
        query = select(AttendanceRequest).where(
            AttendanceRequest.staff_profile_id == who.profile_id,
            AttendanceRequest.kind == kind,
            AttendanceRequest.start_day == day,
        )
        if kind == "adjustment":
            query = query.where(AttendanceRequest.adjustment_type == plan.kind)
        return await db.scalar(query.order_by(AttendanceRequest.created_at.desc()).limit(1))


async def _decide(ctx: Ctx, who: Who, request: AttendanceRequest, outcome: str) -> None:
    """Team Manager recommendation, then the Admin's decision (two-stage) or one decision."""
    tm, admin = ctx[f"tm-{who.line}"], ctx["admin"]
    note = "Checked against the team roster" if outcome == "approved" else "Not supported"
    if request.two_stage and not request.decisions:
        request = await attendance_requests.decide(
            tm.actor,
            request.id,
            AttendanceDecisionInput(
                status=outcome, note=note, expected_decisions=0, stage="recommendation"
            ),
        )
    if request.status == "pending":
        await attendance_requests.decide(
            admin.actor,
            request.id,
            AttendanceDecisionInput(
                status=outcome, note=note, expected_decisions=len(request.decisions)
            ),
        )


def _request_day(plan: RequestPlan, key: str, weekly_off: list[int]) -> date | None:
    work = working_days(plan.month, weekly_off)
    if plan.kind == "on_duty":
        return work[ORDINALS["OD"] - 1]
    if plan.kind == "correction":
        return work[FIX_ORDINAL - 1]
    if plan.kind == "late_waiver":
        return work[ORDINALS["LT"] - 1]
    if plan.kind == "early_exit":
        return work[ORDINALS["EE"] - 1]
    return nth_weekly_off(plan.month, weekly_off, plan.sunday)


async def run_request(ctx: Ctx, plan: RequestPlan) -> None:
    who = ctx[plan.key]
    async with database.AsyncSessionLocal() as db:
        policy = await clock.policy_for(db, plan.month)
        if policy is None:
            raise clock.AttendanceError("No attendance policy covers this month.")
        weekly_off = list(policy.weekly_off or [])
    day = _request_day(plan, plan.key, weekly_off)
    if day is None:
        raise clock.AttendanceError("No weekly off falls in this month.")
    existing = await _request_exists(who, plan, day)
    if existing is None:
        if plan.kind == "correction":
            values = AttendanceCorrectionInput(
                day=day,
                check_in=at(day, time(9, 28)),
                check_out=at(day, time(18, 35)),
                reason="Forgot to log out on time; worked the full shift",
            )
        else:
            values = AttendanceAdjustmentInput(
                day=day,
                adjustment_type=plan.kind,
                reason={
                    "on_duty": "Client visit outside the office",
                    "late_waiver": "Traffic diversion on the outer ring road",
                    "early_exit": "Left early for a family matter",
                    "holiday_work": "Month-end document collection on a weekly off",
                    "comp_off": "Compensatory day off for weekly-off work",
                }[plan.kind],
            )
        existing = await attendance_requests.submit(who.actor, values)
    if plan.outcome != "pending" and existing.status == "pending":
        await _decide(ctx, who, existing, plan.outcome)


async def seed_attendance_requests(ctx: Ctx) -> None:
    for plan in REQUESTS:

        async def go(plan=plan) -> None:
            await run_request(ctx, plan)
            ctx.report.ok(
                f"{plan.name} ({plan.key}, {plan.month:%B})",
                "attendance_requests.submit as the staff member; Team Manager recommendation "
                "and Admin decision through attendance_requests.decide",
            )

        await attempt(ctx.report, f"{plan.name} for {plan.key} in {plan.month:%B}", go)


async def seed_december_requests(ctx: Ctx) -> None:
    """Open items in the current month: pending correction and OD, leave of each kind."""
    plans = (
        ("Correction pending", "of-loans-1", "correction", date(2026, 12, 2), None, None),
        ("OD pending", "tc-real_estate-1", "on_duty", date(2026, 12, 3), None, None),
        ("Casual leave approved", "tc-loans-2", "leave", date(2026, 12, 7), "casual", "approved"),
        (
            "LOP leave approved",
            "of-loans-2",
            "leave",
            date(2026, 12, 8),
            LOP_LEAVE_TYPE,
            "approved",
        ),
        ("Sick leave pending", "of-real_estate-1", "leave", date(2026, 12, 9), "sick", None),
    )
    for name, key, kind, day, leave_type, outcome in plans:
        who = ctx[key]

        async def go(who=who, kind=kind, day=day, leave_type=leave_type, outcome=outcome):
            async with database.AsyncSessionLocal() as db:
                existing = await db.scalar(
                    select(AttendanceRequest).where(
                        AttendanceRequest.staff_profile_id == who.profile_id,
                        AttendanceRequest.start_day == day,
                        AttendanceRequest.kind.in_(("leave", "correction", "adjustment")),
                    )
                )
                policy = await clock.require_policy(db, day)
            if existing is None:
                if kind == "correction":
                    values = AttendanceCorrectionInput(
                        day=day,
                        check_in=at(day, time(9, 28)),
                        check_out=at(day, time(18, 35)),
                        reason="Logged out early by mistake",
                    )
                elif kind == "on_duty":
                    values = AttendanceAdjustmentInput(
                        day=day, adjustment_type="on_duty", reason="Bank visit for a sanction"
                    )
                else:
                    casual, sick = await leave_types(policy)
                    chosen = {"casual": casual, "sick": sick}.get(leave_type, leave_type)
                    values = AttendanceLeaveInput(
                        start_day=day,
                        end_day=day,
                        leave_type=chosen,
                        half_day=False,
                        reason="Planned personal leave",
                    )
                existing = await attendance_requests.submit(who.actor, values)
            if outcome and existing.status == "pending":
                await _decide(ctx, who, existing, outcome)

        if await attempt(ctx.report, f"{name} ({key})", go):
            ctx.report.ok(f"{name} ({key}, {day:%d %B})", "attendance_requests.submit / decide")


async def close_months(ctx: Ctx) -> dict[date, bool]:
    result: dict[date, bool] = {}
    for month in PAY_MONTHS:

        async def close(month=month) -> None:
            async with database.AsyncSessionLocal() as db:
                if await closed(db, month):
                    return
                version = await db.scalar(
                    select(func.max(AttendanceMonthRevision.version)).where(
                        AttendanceMonthRevision.month == month
                    )
                )
            await attendance_month_close.change(
                ctx["admin"].actor,
                month,
                AttendanceMonthAction(
                    expected_version=version or 0, note="Month closed for the role walkthrough"
                ),
                reopening=False,
            )

        result[month] = await attempt(ctx.report, f"Close attendance for {month:%B %Y}", close)
        if result[month]:
            ctx.report.ok(f"Attendance closed: {month:%B %Y}", "attendance_month_close.change")
    return result


# ---------------------------------------------------------------------------
# Advances, Team Manager requests and contest prizes for staff
# ---------------------------------------------------------------------------

ADVANCES = (
    # key, amount, paid month, recovery start, installment
    ("tc-loans-2", 6_000 * RUPEE, PAY_MONTHS[0], PAY_MONTHS[1], 3_000 * RUPEE),
    ("of-real_estate-1", 9_000 * RUPEE, PAY_MONTHS[1], PAY_MONTHS[2], 3_000 * RUPEE),
    ("of-loans-2", 12_000 * RUPEE, PAY_MONTHS[2], date(2027, 1, 1), 4_000 * RUPEE),
)


async def seed_advances(ctx: Ctx) -> None:
    for key, amount, paid, recovery, installment in ADVANCES:
        who = ctx[key]
        manager = ctx[f"am-{who.line}"]

        async def go(
            who=who,
            manager=manager,
            amount=amount,
            paid=paid,
            recovery=recovery,
            installment=installment,
            key=key,
        ) -> None:
            advance_id = wt_uuid(f"advance:{key}")
            async with owner_session() as db:
                if await db.get(SalaryAdvance, advance_id) or await db.scalar(
                    select(SalaryAdvance.id).where(
                        SalaryAdvance.staff_profile_uuid == who.profile_id,
                        SalaryAdvance.paid_month == paid,
                    )
                ):
                    return
                await finance_access(db, manager.actor, who.line, prepare=True, payroll=True)
                values = SalaryAdvanceInput(
                    staff_id=who.profile_id,
                    amount_paise=amount,
                    paid_month=paid,
                    recovery_start_month=recovery,
                    installment_paise=installment,
                    note=f"Salary advance paid with {paid:%B} payroll",
                )
                first, _last = salary_advances.open_months()
                if paid >= first:
                    await salary_advances.create(db, manager.actor, who.line, values)
                    return
                # Paid before the service's window (last month onward): a historical
                # row with the service's own audit entry, settled later by the real
                # payroll approval like any scheduled advance.
                state = await salary_advances.regular_state(db, who.line, paid)
                if state in salary_advances.LOCKED_STATES:
                    raise HTTPException(409, "That month's payroll is already submitted.")
                row = SalaryAdvance(
                    id=advance_id,
                    staff_profile_uuid=who.profile_id,
                    business_line=who.line,
                    amount_paise=amount,
                    paid_month=paid,
                    recovery_start_month=recovery,
                    installment_paise=installment,
                    outstanding_paise=amount,
                    status="scheduled",
                    note=values.note,
                    created_by=manager.user_id,
                )
                db.add(row)
                await db.flush()
                await record(
                    db,
                    action=AuditAction.SALARY_ADVANCE_CREATED,
                    entity_type="salary_advance",
                    entity_uuid=row.id,
                    actor_uuid=manager.user_id,
                    actor_role="sub_admin",
                    business_line=who.line,
                    detail={
                        "staff_profile_id": str(who.profile_id),
                        "amount_paise": amount,
                        "paid_month": paid.isoformat(),
                        "recovery_start_month": recovery.isoformat(),
                        "installment_paise": installment,
                    },
                )

        if await attempt(ctx.report, f"Salary advance for {key} ({paid:%B})", go):
            ctx.report.ok(
                f"Salary advance {key}: paid {paid:%B}, recovery from {recovery:%B %Y}",
                "salary_advances.create (November); September and October as historical "
                "fixture rows with the same audit entry; settled by payroll approval",
            )


async def seed_team_requests(ctx: Ctx, *, pending_only: bool = False) -> None:
    plans = (
        []
        if pending_only
        else [
            ("tc-loans-1", PAY_MONTHS[2], "performance_bonus", 2_500 * RUPEE, "accept"),
            ("of-loans-1", PAY_MONTHS[2], "petrol_allowance", 1_200 * RUPEE, "reject"),
            ("tc-real_estate-2", PAY_MONTHS[2], "allowance", 1_000 * RUPEE, "accept"),
        ]
    )
    if pending_only:
        previous, current = payroll_requests.open_months()
        for line in LINES:
            async with owner_session() as db:
                regular = await _regular(db, line, previous)
            month = current if regular and regular.state in ("submitted", "approved") else previous
            plans.append((f"of-{line}-2", month, "petrol_allowance", 800 * RUPEE, None))
    else:
        plans.append(("of-real_estate-1", DECEMBER, "performance_bonus", 3_000 * RUPEE, None))
    for key, month, kind, amount, decision in plans:
        who = ctx[key]
        tm, manager = ctx[f"tm-{who.line}"], ctx[f"am-{who.line}"]

        async def go(
            who=who,
            tm=tm,
            manager=manager,
            month=month,
            kind=kind,
            amount=amount,
            decision=decision,
        ) -> None:
            tasks = BackgroundTasks()
            async with owner_session() as db:
                row = await db.scalar(
                    select(PayrollRequest).where(
                        PayrollRequest.staff_profile_uuid == who.profile_id,
                        PayrollRequest.month == month,
                        PayrollRequest.kind == kind,
                    )
                )
                if row is None:
                    read = await payroll_requests.create(
                        db,
                        tm.actor,
                        PayrollRequestInput(
                            staff_profile_id=who.profile_id,
                            business_line=who.line,
                            month=month,
                            kind=kind,
                            amount_paise=amount,
                            note="Strong month on conversions"
                            if kind != "petrol_allowance"
                            else "Extra field visits this month",
                        ),
                        tasks,
                    )
                    row_id, status = read.id, "pending"
                else:
                    row_id, status = row.id, row.status
            await tasks()
            if decision and status == "pending":
                tasks = BackgroundTasks()
                async with owner_session() as db:
                    await payroll_requests.decide(
                        db,
                        manager.actor,
                        row_id,
                        PayrollRequestDecision(
                            decision=decision,
                            note="" if decision == "accept" else "Petrol is in the structure",
                        ),
                        tasks,
                    )
                await tasks()

        label = decision or "pending"
        if await attempt(ctx.report, f"Team Manager request {kind} for {key} ({label})", go):
            ctx.report.ok(
                f"Team Manager request: {kind} for {key}, {month:%B} ({label})",
                "payroll_requests.create as the Team Manager; decide as the Account Manager",
            )


async def staff_contest(ctx: Ctx) -> None:
    """A finalized staff contest prize that October payroll pays (fixture, as in
    seed_payment_scenarios)."""

    async def go() -> None:
        async with owner_session() as db:
            contest_id = wt_uuid("contest:staff:loans")
            if await db.get(Contest, contest_id):
                return
            await _contest(db, ctx, contest_id, "loans", "employee", "Walkthrough October star")
            winner = ctx["of-loans-2"]
            db.add(
                ContestResult(
                    id=wt_uuid("award:staff:loans"),
                    contest_uuid=contest_id,
                    business_line="loans",
                    kind="individual",
                    staff_profile_uuid=winner.profile_id,
                    recipient_user_uuid=winner.user_id,
                    qualified=True,
                    won=True,
                    metric_value=6,
                    prize_paise=2_000 * RUPEE,
                    payment_status="unpaid",
                )
            )

    if await attempt(ctx.report, "Staff contest prize", go):
        ctx.report.ok("Staff contest prize (of-loans-2, October payroll)", "fixture contest")


async def _contest(db, ctx: Ctx, contest_id: UUID, line: str, audience: str, title: str) -> None:
    now = datetime.now(UTC)
    criteria = (
        {"version": 1, "loans": {"counted_stage": "disbursed", "count_at_least": 1}}
        if line == "loans"
        else {"version": 1, "real_estate": {"counted_stage": "closed", "count_at_least": 1}}
    )
    db.add(
        Contest(
            id=contest_id,
            title=title,
            business_line=line,
            audience=audience,
            metric="cases",
            criteria=criteria,
            win_mode="threshold",
            prize_paise=2_000 * RUPEE,
            starts_on=PAY_MONTHS[1],
            ends_on=month_end(PAY_MONTHS[1]),
            status="finalized",
            created_by_uuid=ctx.main_admin.user_id,
            checker_uuid=ctx["admin"].user_id,
            reviewed_at=now,
            finalized_by_uuid=ctx["admin"].user_id,
            finalized_at=now,
        )
    )
    await db.flush()


# ---------------------------------------------------------------------------
# Payroll runs
# ---------------------------------------------------------------------------

# (month index, key) -> outcome. Everyone else's transfer settles.
OUTCOMES = {
    (0, "tc-loans-1"): "failed",
    (0, "of-real_estate-1"): "reversed",
    (1, "of-loans-1"): "retried",
    (1, "tc-real_estate-2"): "queued",
    (2, "tc-loans-2"): "zero",
}
EVENTS = {
    "settled": ("payout.processed",),
    "failed": ("payout.failed",),
    "reversed": ("payout.processed", "payout.reversed"),
    "retried": ("payout.failed", "payout.processed"),
    "queued": (),
}
INCENTIVES = {
    "tc-loans-1": {"performance_bonus": 1_500 * RUPEE},
    "tc-loans-2": {"petrol_allowance": 800 * RUPEE},
    "of-loans-1": {"performance_bonus": 2_000 * RUPEE, "allowance": 500 * RUPEE},
    "of-loans-2": {"mobile_allowance": 300 * RUPEE},
    "tc-real_estate-1": {"performance_bonus": 1_000 * RUPEE},
    "tc-real_estate-2": {"house_rent_allowance": 500 * RUPEE},
    "of-real_estate-1": {"performance_bonus": 2_500 * RUPEE},
    "of-real_estate-2": {"allowance": 700 * RUPEE},
}
INCOME_TAX = {"of-loans-2": 1_500 * RUPEE, "of-real_estate-2": 900 * RUPEE}


def hand_off(payout: Payout) -> None:
    """Leave an approved transfer in flight, as a RazorpayX hand-off does before its webhook."""
    payout.gateway_payout_id = TRAINING_GATEWAY_PREFIX + payout.id.hex[:14]
    payout.gateway_status = "queued"
    payout.status = PayoutStatus.INITIATED


async def _our_run(db, line: str, category: str, month: date, owner: UUID, supplemental=False):
    return await db.scalar(
        select(PaymentRun)
        .where(
            PaymentRun.business_line == line,
            PaymentRun.category == category,
            PaymentRun.month == month,
            PaymentRun.owner_id == owner,
            PaymentRun.supplemental.is_(supplemental),
        )
        .order_by(PaymentRun.updated_at.desc())
        .limit(1)
    )


async def _regular(db, line: str, month: date) -> PaymentRun | None:
    return await db.scalar(
        select(PaymentRun).where(
            PaymentRun.business_line == line,
            PaymentRun.category == "salary",
            PaymentRun.month == month,
            PaymentRun.supplemental.is_(False),
        )
    )


def _payroll_keys(line: str) -> list[str]:
    return [p.key for p in PAYROLL_STAFF if p.line == line]


async def _salary_rows(db, ctx: Ctx, run: PaymentRun, line: str, index: int) -> list[dict]:
    options = {c.recipient_id: c for c in await candidates(db, run)}
    rows = []
    for key in _payroll_keys(line):
        candidate = options.get(ctx[key].user_id)
        if candidate is None or candidate.issue or candidate.key.startswith("adjust:"):
            continue
        # Accepted Team Manager requests arrive pre-filled and win over the defaults.
        incentives = {**INCENTIVES[key], **candidate.incentives}
        deductions = dict(candidate.standard_deductions)
        if key in INCOME_TAX and index >= 1:
            deductions["income_tax"] = INCOME_TAX[key]
        if OUTCOMES.get((index, key)) == "zero":
            # A held salary nets to zero: no transfer is created for that payslip.
            deductions["Salary on hold"] = 0
            for _ in range(5):
                *_, net = totals(
                    candidate.fixed,
                    candidate.earned_awards,
                    incentives,
                    deductions,
                    candidate.standard_tds_bps,
                    advances=candidate.advances,
                    recoveries=candidate.recoveries,
                    esi_bps=candidate.standard_esi_bps,
                    gst_bps=candidate.standard_gst_bps,
                )
                if net == 0:
                    break
                deductions["Salary on hold"] = max(deductions["Salary on hold"] + net, 0)
        rows.append(
            {
                "key": candidate.key,
                "incentives": incentives,
                "deductions": deductions,
                "reason": "Monthly incentives and deductions reviewed by the Account Manager",
            }
        )
    return rows


async def payroll_month(ctx: Ctx, line: str, index: int) -> None:
    month = PAY_MONTHS[index]
    maker, admin = ctx[f"am-{line}"], ctx["admin"]
    async with owner_session() as db:
        run = await _our_run(db, line, "salary", month, maker.user_id)
        supplemental = False
        if run is None:
            regular = await _regular(db, line, month)
            if regular is not None and regular.state == "draft" and regular.owner_id is None:
                regular = None  # the scheduler's unclaimed draft: claiming takes ownership
            if regular is not None and regular.state != "approved":
                raise HTTPException(
                    409,
                    f"Another person's {month:%B} {LINE_LABELS[line]} payroll is {regular.state}; "
                    "finish it and rerun.",
                )
            supplemental = regular is not None
            run = await _our_run(db, line, "salary", month, maker.user_id, supplemental)
        if run is None:
            detail = await runs.claim(
                db,
                maker.actor,
                RunPeriod(
                    month=month, business_line=line, category="salary", supplemental=supplemental
                ),
            )
            run = await db.get(PaymentRun, detail.run.id)
        if run.state == "draft":
            rows = await _salary_rows(db, ctx, run, line, index)
            await runs.save(db, run, maker.actor, RunSelection(version=run.version, rows=rows))
            await runs.change(db, run, maker.actor, "submit", RunAction(version=run.version))
        if run.state == "submitted":
            await runs.change(db, run, admin.actor, "approve", RunAction(version=run.version))
            for item in await db.scalars(
                select(PaymentRunItem).where(PaymentRunItem.run_id == run.id)
            ):
                payout = await db.get(Payout, item.payout_id) if item.payout_id else None
                if payout is None or payout.status != PayoutStatus.APPROVED:
                    continue
                if (
                    str(getattr(payout.destination_type, "value", payout.destination_type))
                    == "cheque"
                ):
                    continue  # a cheque waits for manual issuance
                hand_off(payout)
            await db.flush()
        run_id = run.id
    await deliver_outcomes(ctx, run_id, index)


def _outcome(index: int, key: str | None) -> str:
    return OUTCOMES.get((index, key), "settled") if key else "settled"


async def deliver_outcomes(ctx: Ctx, run_id: UUID, index: int, plan: dict | None = None) -> None:
    """Send each in-flight transfer its RazorpayX events through the webhook path.

    Reads the current state before each step, so a rerun finishes an interrupted
    pass and otherwise changes nothing.
    """
    by_user = {who.user_id: key for key, who in ctx.people.items()}
    async with database.AsyncSessionLocal() as db:
        items = list(
            await db.scalars(select(PaymentRunItem).where(PaymentRunItem.run_id == run_id))
        )
    for item in items:
        wanted = (plan or {}).get(item.source_key) or _outcome(index, by_user.get(item.user_id))
        events = EVENTS.get(wanted, ("payout.processed",))
        for _attempt in range(len(events) + 2):
            async with database.AsyncSessionLocal() as db:
                current = await db.get(PaymentRunItem, item.id)
                payout = await db.get(Payout, current.payout_id) if current.payout_id else None
            if payout is None or not (payout.gateway_payout_id or "").startswith(
                TRAINING_GATEWAY_PREFIX
            ):
                break
            step = _next_step(wanted, events, payout)
            if step is None:
                break
            if step == "retry":
                await _retry(ctx, run_id, payout.id)
                continue
            await payments.settle_from_webhook(
                event=step, gateway_payout_id=payout.gateway_payout_id
            )


def _next_step(wanted: str, events: tuple[str, ...], payout: Payout) -> str | None:
    if not events:
        return None
    retried = payout.idempotency_key.startswith("rty-")
    if payout.status == PayoutStatus.INITIATED:
        return events[-1] if retried else events[0]
    if payout.status == PayoutStatus.FAILED and wanted == "retried" and not retried:
        return "retry"
    if payout.status == PayoutStatus.PAID and wanted == "reversed":
        return "payout.reversed"
    return None


async def _retry(ctx: Ctx, run_id: UUID, payout_id: UUID) -> None:
    async with owner_session() as db:
        admin = ctx["admin"].actor
        run = await runs.locked(db, run_id, admin, admin_only=True)
        item = await db.scalar(select(PaymentRunItem).where(PaymentRunItem.payout_id == payout_id))
        if item is None:
            return
        await runs.retry(db, run, admin, payout_id, run.version)
        hand_off(await db.get(Payout, item.payout_id))


async def change_blocked_destination(ctx: Ctx) -> None:
    """Before November: one Telecaller submits new UPI details, which await verification."""
    who = ctx[BLOCKED]

    async def go() -> None:
        async with owner_session() as db:
            row = await db.get(PaymentDestination, (who.user_id, who.line))
            if row is None or row.verified_by is None:
                return
            await payment_setup.save_destination(
                db, who.actor, who.line, destination_input(BLOCKED, changed=True)
            )

    if await attempt(ctx.report, "Unverified destination before November", go):
        ctx.report.ok(
            f"Blocked payslip: {BLOCKED} changed UPI details before November (unverified)",
            "payment_setup.save_destination as the Telecaller",
        )


async def supplemental_states(ctx: Ctx) -> None:
    """Supplemental runs for the other states: submitted, returned and draft."""
    plans = (
        ("loans", 0, "submit", "of-loans-1", "Arrears for September field visits"),
        ("real_estate", 1, "return", "of-real_estate-2", "October conveyance arrears"),
        ("loans", 2, "draft", "tc-loans-1", "November weekend support"),
    )
    for line, index, state, key, reason in plans:
        month = PAY_MONTHS[index]
        maker, admin = ctx[f"am-{line}"], ctx["admin"]

        async def go(
            line=line, month=month, state=state, key=key, reason=reason, maker=maker, admin=admin
        ) -> None:
            async with owner_session() as db:
                if await _our_run(db, line, "salary", month, maker.user_id, True):
                    return
                regular = await _regular(db, line, month)
                if regular is None or regular.state != "approved":
                    raise HTTPException(409, "The regular payroll for that month is not approved.")
                detail = await runs.claim(
                    db,
                    maker.actor,
                    RunPeriod(
                        month=month, business_line=line, category="salary", supplemental=True
                    ),
                )
                run = await db.get(PaymentRun, detail.run.id)
                target = next(
                    c for c in await candidates(db, run) if c.recipient_id == ctx[key].user_id
                )
                await runs.save(
                    db,
                    run,
                    maker.actor,
                    RunSelection(
                        version=run.version,
                        rows=[
                            {
                                "key": target.key,
                                "incentives": {"allowance": 1_250 * RUPEE},
                                "reason": reason,
                            }
                        ],
                    ),
                )
                if state in ("submit", "return"):
                    await runs.change(
                        db, run, maker.actor, "submit", RunAction(version=run.version)
                    )
                if state == "return":
                    await runs.change(
                        db,
                        run,
                        admin.actor,
                        "return",
                        RunAction(version=run.version, reason="Attach the approved visit log"),
                    )

        label = {"submit": "awaiting approval", "return": "returned", "draft": "draft"}[state]
        if await attempt(ctx.report, f"Supplemental payroll {line} {month:%B} ({label})", go):
            ctx.report.ok(
                f"Supplemental payroll {LINE_LABELS[line]} {month:%B}: {label}",
                "payment_runs.claim / save / change",
            )


async def seed_payroll(ctx: Ctx, closed_ok: dict[date, bool]) -> None:
    for index, month in enumerate(PAY_MONTHS):
        if index == 2:
            await change_blocked_destination(ctx)
        if not closed_ok.get(month):
            ctx.report.skip(
                f"Payroll for {month:%B %Y}",
                "Its attendance month did not close, so payroll cannot be prepared.",
            )
            continue
        for line in LINES:

            async def go(line=line, index=index) -> None:
                await payroll_month(ctx, line, index)

            if await attempt(ctx.report, f"Payroll {LINE_LABELS[line]} {month:%B %Y}", go):
                ctx.report.ok(
                    f"Payroll {LINE_LABELS[line]} {month:%B %Y}: claimed, saved, submitted, "
                    "approved, transfers settled by webhook",
                    "payment_runs.claim / save / change (Account Manager, then Admin), "
                    "payments.settle_from_webhook on pout_training_ ids, payment_runs.retry",
                )
    await supplemental_states(ctx)
    ctx.report.skip(
        "December payroll draft",
        "Payroll can only be prepared for a completed, closed attendance month "
        "(payment_candidates.closed_revision); December is still open. The scheduler drafts "
        "it after December is closed.",
    )


# ---------------------------------------------------------------------------
# Leads, client records and Relationship Managers
# ---------------------------------------------------------------------------


async def _products(db) -> dict[str, list[LoanType]]:
    rows = list(
        await db.scalars(
            select(LoanType).where(LoanType.active.is_(True)).order_by(LoanType.display_order)
        )
    )
    found: dict[str, list[LoanType]] = {}
    for row in rows:
        found.setdefault(row.category, []).append(row)
    return found


def _ago(days: int, hour: int = 11) -> datetime:
    return datetime.combine(LAST_FIXTURE_DAY - timedelta(days=days), time(hour, 0), IST)


@dataclass(frozen=True)
class LeadPlan:
    key: str
    telecaller: str | None
    status: LeadStatus
    agent: str | None = None
    client: str | None = None
    product: int | None = None  # index into loan products; -1 card, -2 insurance
    days_ago: int = 20
    number: int = 0


def lead_plans(line: str) -> list[LeadPlan]:
    s = 0 if line == "loans" else 100
    tc1, tc2 = f"tc-{line}-1", f"tc-{line}-2"
    ag1, ag2 = f"ag-{line}-1", f"ag-{line}-2"
    loans = line == "loans"
    return [
        LeadPlan(
            f"{line}:client-1",
            tc1,
            LeadStatus.CONVERTED,
            ag1,
            f"cl-{line}-1",
            0 if loans else None,
            75,
        ),
        LeadPlan(
            f"{line}:client-2",
            tc2,
            LeadStatus.WORKING,
            None,
            f"cl-{line}-2",
            1 if loans else None,
            60,
        ),
        LeadPlan(
            f"{line}:client-3",
            tc1,
            LeadStatus.CONVERTED,
            None,
            f"cl-{line}-3",
            2 if loans else None,
            45,
        ),
        LeadPlan(
            f"{line}:p1", tc1, LeadStatus.ASSIGNED, ag2, None, 0 if loans else None, 3, 201 + s
        ),
        LeadPlan(
            f"{line}:p2", tc1, LeadStatus.WORKING, None, None, -1 if loans else None, 12, 202 + s
        ),
        LeadPlan(
            f"{line}:p3", tc2, LeadStatus.WORKING, ag1, None, -2 if loans else None, 24, 203 + s
        ),
        LeadPlan(
            f"{line}:p4", tc2, LeadStatus.CLOSED, None, None, 1 if loans else None, 50, 204 + s
        ),
        LeadPlan(
            f"{line}:p5", tc1, LeadStatus.WORKING, ag2, None, 2 if loans else None, 18, 205 + s
        ),  # the Team Manager moves it to the other Telecaller
        LeadPlan(
            f"{line}:x1", tc2, LeadStatus.WORKING, ag2, None, 0 if loans else None, 45, 206 + s
        ),  # expires, then the Agent resubmits it
        LeadPlan(
            f"{line}:x2", tc2, LeadStatus.ASSIGNED, ag2, None, -1 if loans else None, 40, 207 + s
        ),  # expires and stays expired
        LeadPlan(
            f"{line}:p6", None, LeadStatus.NEW, None, None, 1 if loans else None, 1, 208 + s
        ),  # waiting for assignment
        LeadPlan(
            f"{line}:p7", None, LeadStatus.RELEASED, None, None, 2 if loans else None, 9, 209 + s
        ),  # released back to the pool
    ]


async def seed_records(ctx: Ctx) -> None:
    async def go() -> None:
        async with owner_session() as db:
            products = await _products(db)
            loan_products = products.get("loan", [])
            listing = await db.scalar(
                select(Property)
                .where(Property.business_line == "real_estate", Property.active.is_(True))
                .order_by(Property.created_at)
                .limit(1)
            )
            for line in LINES:
                for plan in lead_plans(line):
                    await _lead(db, ctx, line, plan, loan_products, products)
            await db.flush()
            for line in LINES:
                if line == "loans":
                    await _loan_records(db, ctx, loan_products, products)
                elif listing is not None:
                    await _deal_records(db, ctx, listing)
                else:
                    ctx.report.skip(
                        "Real Estate property deals",
                        "No active Real Estate listing exists to attach deals to.",
                    )
            await _tasks(db, ctx)

    if await attempt(ctx.report, "Leads, loan applications, deals, enquiries and tasks", go):
        ctx.report.ok(
            "Leads in every status with products; loan applications, property deals, card and "
            "insurance enquiries; Officer tasks",
            "Fixture rows (LD-, LN-, RE-, CC-, IN- references come from the database "
            "sequences), as seed_bulk inserts them",
        )


def _product_for(plan: LeadPlan, loan_products, products) -> LoanType | None:
    if plan.product is None:
        return None
    if plan.product == -1:
        return (products.get("credit_card") or [None])[0]
    if plan.product == -2:
        return (products.get("insurance") or [None])[0]
    return loan_products[plan.product % len(loan_products)] if loan_products else None


async def _lead(db, ctx: Ctx, line: str, plan: LeadPlan, loan_products, products) -> None:
    lead_id = wt_uuid("lead:" + plan.key)
    if await db.get(Lead, lead_id):
        return
    product = _product_for(plan, loan_products, products)
    client = ctx[plan.client] if plan.client else None
    created = _ago(plan.days_ago)
    expired = plan.key.endswith((":x1", ":x2"))
    db.add(
        Lead(
            id=lead_id,
            client_profile_uuid=client.profile_id if client else None,
            business_line=line,
            origin=LeadOrigin.AGENT if plan.agent else LeadOrigin.DIRECT,
            origin_agent_profile_uuid=ctx[plan.agent].profile_id if plan.agent else None,
            assigned_telecaller_profile_uuid=(
                ctx[plan.telecaller].profile_id
                if plan.telecaller and plan.status != LeadStatus.NEW
                else None
            ),
            product_id=product.id if product else None,
            name=client.person.name if client else f"Walkthrough prospect {plan.number}",
            mobile=client.person.mobile if client else prospect_mobile(plan.number),
            requirement=(
                {"product": product.label}
                if product
                else {"property_type": "Apartment", "budget": "80 L"}
                if line == "real_estate"
                else None
            ),
            detail_ownership={},
            status=plan.status,
            released_at=created + timedelta(days=2) if plan.status == LeadStatus.RELEASED else None,
            release_reason=(
                "Customer asked to be called next quarter"
                if plan.status == LeadStatus.RELEASED
                else None
            ),
            expires_at=(
                created + timedelta(days=settings.AGENT_LEAD_EXPIRY_DAYS)
                if plan.agent and not client
                else None
            )
            if not expired
            else created + timedelta(days=5),
            created_at=created,
        )
    )


OPEN_CASHBACK_LOAN_ID = wt_uuid("loan:open-cashback")


async def seed_open_cashback(ctx: Ctx) -> None:
    """Leave a refund for manual selection, independent of the historical batch."""

    async def create() -> None:
        async with owner_session() as db:
            if await db.get(LoanApplication, OPEN_CASHBACK_LOAN_ID):
                return
            plan = next(p for p in lead_plans("loans") if p.client == "cl-loans-3")
            products = await _products(db)
            loans = products.get("loan", [])
            product = _product_for(plan, loans, products)
            if product is None:
                raise HTTPException(409, "No active loan product for the walkthrough cashback.")
            await _lead(db, ctx, "loans", plan, loans, products)
            await db.flush()
            db.add(
                LoanApplication(
                    id=OPEN_CASHBACK_LOAN_ID,
                    lead_uuid=wt_uuid("lead:" + plan.key),
                    client_profile_uuid=ctx[plan.client].profile_id,
                    business_line="loans",
                    loan_type_id=product.id,
                    status=LoanStatus.CLOSED,
                    opened_at=_ago(40),
                    disbursed_at=_ago(30),
                    closed_at=_ago(15),
                    processing_fee=1_500,
                    fee_outcome="cashback",
                    form_version=product.form_version,
                    form_schema_snapshot=product.custom_fields or {},
                )
            )
            await db.flush()
            await create_fee_cashback(
                db,
                loan_application_uuid=OPEN_CASHBACK_LOAN_ID,
                amount_paise=1_500 * RUPEE,
                notes=NOTE,
                entered_by_uuid=ctx["admin"].user_id,
                entered_by_role="admin",
            )

    if await attempt(ctx.report, "Fee cashback for manual selection", create):
        ctx.report.ok("Fee cashback for manual selection", "Closed walkthrough loan and refund")


async def _loan_records(db, ctx: Ctx, loan_products, products) -> None:
    if not loan_products:
        ctx.report.skip("Loan applications", "No active loan product is configured.")
        return
    statuses = [
        ("cl-loans-1", LoanStatus.DISBURSED, 0, 70),
        ("cl-loans-1", LoanStatus.DISBURSED, 1, 66),
        ("cl-loans-1", LoanStatus.DISBURSED, 2, 62),
        ("cl-loans-1", LoanStatus.DISBURSED, 0, 58),
        ("cl-loans-1", LoanStatus.CLOSED, 1, 90),
        ("cl-loans-2", LoanStatus.UNDER_REVIEW, 1, 20),
        ("cl-loans-2", LoanStatus.SANCTIONED, 2, 25),
        ("cl-loans-2", LoanStatus.DISBURSED, 0, 40),
        ("cl-loans-2", LoanStatus.DISBURSED, 1, 35),
        ("cl-loans-3", LoanStatus.REJECTED, 2, 30),
        ("cl-loans-3", LoanStatus.ON_HOLD, 0, 15),
        ("cl-loans-3", LoanStatus.NEW, 1, 4),
        ("cl-loans-3", LoanStatus.SUBMITTED_TO_BANK, 2, 9),
        # Every other stage, so each status filter has a hit.
        ("cl-loans-2", LoanStatus.ASSIGNED, 0, 6),
        ("cl-loans-3", LoanStatus.CONTACTED, 1, 8),
        ("cl-loans-2", LoanStatus.DOCS_COLLECTED, 2, 11),
        ("cl-loans-3", LoanStatus.AGREEMENT_COLLECTED, 0, 13),
        ("cl-loans-2", LoanStatus.AGREEMENT_SUBMITTED_TO_BANK, 1, 17),
    ]
    sanctioned = (LoanStatus.SANCTIONED, LoanStatus.DISBURSED, LoanStatus.CLOSED)
    cashback = {e.record for e in EARNINGS if e.category == "cashback"}
    for n, (key, status, product_index, days) in enumerate(statuses):
        app_id = wt_uuid(f"loan:{n}")
        if await db.get(LoanApplication, app_id):
            continue
        product = loan_products[product_index % len(loan_products)]
        opened = _ago(days)
        done = status in (LoanStatus.DISBURSED, LoanStatus.CLOSED, LoanStatus.REJECTED)
        amount = 500_000 + 150_000 * n  # rupees
        db.add(
            LoanApplication(
                id=app_id,
                lead_uuid=wt_uuid(f"lead:loans:client-{key[-1]}"),
                client_profile_uuid=ctx[key].profile_id,
                business_line="loans",
                loan_type_id=product.id,
                amount_requested=amount,
                amount_sanctioned=amount if status in sanctioned else None,
                processing_fee=amount // 100 if status in sanctioned else None,
                fee_outcome="cashback" if n in cashback else None,
                status=status,
                status_reason={
                    LoanStatus.REJECTED: "Income below lender policy",
                    LoanStatus.ON_HOLD: "Awaiting updated bank statement",
                }.get(status),
                form_version=product.form_version,
                form_schema_snapshot=product.custom_fields or {},
                form_answers=None,
                opened_at=opened,
                closed_at=opened + timedelta(days=21) if done else None,
            )
        )
    enquiries = (
        ("credit_card", "cl-loans-2", 22),
        ("insurance", "cl-loans-2", 16),
        ("credit_card", "cl-loans-3", 7),
    )
    for n, (category, key, days) in enumerate(enquiries):
        product = (products.get(category) or [None])[0]
        enquiry_id = wt_uuid(f"enquiry:{n}")
        if product is None:
            ctx.report.skip(f"{category} enquiry", f"No active {category} product is configured.")
            continue
        if await db.get(FinancialServiceEnquiry, enquiry_id):
            continue
        db.add(
            FinancialServiceEnquiry(
                id=enquiry_id,
                lead_uuid=wt_uuid(f"lead:loans:client-{key[-1]}"),
                client_profile_uuid=ctx[key].profile_id,
                business_line="loans",
                product_id=product.id,
                product_category=product.category,
                form_version=product.form_version,
                form_schema_snapshot=product.custom_fields or {},
                form_answers=None,
                submitted_at=_ago(days),
            )
        )
    await db.flush()


DEALS = [
    ("cl-real_estate-1", PropertyDealStatus.CLOSED, 80),
    ("cl-real_estate-1", PropertyDealStatus.CLOSED, 70),
    ("cl-real_estate-1", PropertyDealStatus.CLOSED, 60),
    ("cl-real_estate-1", PropertyDealStatus.BOOKED, 20),
    ("cl-real_estate-2", PropertyDealStatus.NEGOTIATION, 14),
    ("cl-real_estate-2", PropertyDealStatus.SITE_VISIT_DONE, 10),
    ("cl-real_estate-2", PropertyDealStatus.CLOSED, 50),
    ("cl-real_estate-3", PropertyDealStatus.NEW, 3),
    ("cl-real_estate-3", PropertyDealStatus.REJECTED, 33),
    ("cl-real_estate-3", PropertyDealStatus.AGREEMENT_SIGNED, 26),
    ("cl-real_estate-2", PropertyDealStatus.CONTACTED, 5),
    ("cl-real_estate-3", PropertyDealStatus.ON_HOLD, 19),
]


async def _deal_records(db, ctx: Ctx, listing: Property) -> None:
    for n, (key, status, days) in enumerate(DEALS):
        deal_id = wt_uuid(f"deal:{n}")
        if await db.get(PropertyDeal, deal_id):
            continue
        opened = _ago(days)
        done = status in (PropertyDealStatus.CLOSED, PropertyDealStatus.REJECTED)
        db.add(
            PropertyDeal(
                id=deal_id,
                lead_uuid=wt_uuid(f"lead:real_estate:client-{key[-1]}"),
                client_profile_uuid=ctx[key].profile_id,
                property_id=listing.id,
                business_line="real_estate",
                price_quoted=7_500_000 + 250_000 * n,
                status=status,
                status_reason={
                    PropertyDealStatus.REJECTED: "Buyer chose another project",
                    PropertyDealStatus.ON_HOLD: "Waiting for the home loan sanction",
                }.get(status),
                opened_at=opened,
                closed_at=opened + timedelta(days=30) if done else None,
            )
        )
    await db.flush()


async def _tasks(db, ctx: Ctx) -> None:
    for line in LINES:
        for n, (lead_key, officer, kind, status, raiser) in enumerate(
            (
                (
                    f"{line}:p2",
                    f"of-{line}-1",
                    TaskType.DOCUMENT_COLLECTION,
                    TaskStatus.IN_PROGRESS,
                    f"tc-{line}-1",
                ),
                (
                    f"{line}:p3",
                    f"of-{line}-2",
                    TaskType.BACKGROUND_CHECK,
                    TaskStatus.COMPLETED,
                    f"tc-{line}-2",
                ),
                (
                    f"{line}:client-2",
                    f"of-{line}-1",
                    TaskType.PROPERTY_VISIT
                    if line == "real_estate"
                    else TaskType.DOCUMENT_COLLECTION,
                    TaskStatus.ASSIGNED,
                    f"tc-{line}-2",
                ),
            )
        ):
            task_id = wt_uuid(f"task:{line}:{n}")
            if await db.get(Task, task_id):
                continue
            db.add(
                Task(
                    id=task_id,
                    assigned_employee_profile_uuid=ctx[officer].profile_id,
                    raised_by_staff_profile_uuid=ctx[raiser].profile_id,
                    business_line=line,
                    task_type=kind,
                    lead_uuid=wt_uuid("lead:" + lead_key),
                    status=status,
                    notes="Collect KYC copies and income proof",
                    due_at=_ago(-5),
                    completed_at=_ago(2) if status == TaskStatus.COMPLETED else None,
                    created_at=_ago(10 + n),
                )
            )
    await db.flush()


async def seed_lead_flows(ctx: Ctx) -> None:
    """Agent capture and manual reassignment, Team Manager reassignment, expiry, resubmission."""
    from app.jobs.expire_agent_leads import expire_agent_leads

    admin = ctx["admin"]
    for line in LINES:
        s = 0 if line == "loans" else 100
        agent = ctx[f"ag-{line}-1"]
        tc1, tc2 = ctx[f"tc-{line}-1"], ctx[f"tc-{line}-2"]

        async def capture(line=line, s=s, agent=agent, tc1=tc1, tc2=tc2) -> None:
            mobile = prospect_mobile(210 + s)
            async with database.AsyncSessionLocal() as db:
                lead = await db.scalar(select(Lead).where(Lead.mobile == mobile))
            if lead is None:
                products = []
                if line == "loans":
                    async with database.AsyncSessionLocal() as db:
                        products = (await _products(db)).get("loan", [])
                lead, _ = await leads_service.capture_agent_lead_with_outcome(
                    mobile=mobile,
                    name="Walkthrough Agent introduction",
                    business_line=line,
                    agent_profile_uuid=agent.profile_id,
                    requirement={"product_slug": products[0].name} if products else None,
                )
            if lead.reassign_count:
                return
            if lead.assigned_telecaller_profile_uuid is None:
                async with rls_session(admin) as db:
                    await leads_service.assign_lead_to_telecaller(
                        db, lead.id, tc1.profile_id, actor_uuid=admin.user_id, actor_role="admin"
                    )
                async with database.AsyncSessionLocal() as db:
                    lead = await db.get(Lead, lead.id)
            target = tc2 if lead.assigned_telecaller_profile_uuid == tc1.profile_id else tc1
            async with rls_session(admin) as db:
                await leads_service.release_lead_from_telecaller(
                    db,
                    lead.id,
                    telecaller_staff_profile_uuid=target.profile_id,
                    release_reason="Moved to the walkthrough team",
                    actor_uuid=admin.user_id,
                    actor_role="admin",
                )

        if await attempt(ctx.report, f"Agent lead capture and reassignment ({line})", capture):
            ctx.report.ok(
                f"Agent-introduced lead reassigned to the walkthrough team ({LINE_LABELS[line]})",
                "leads.capture_agent_lead_with_outcome as the Agent (round-robin), then "
                "leads.release_lead_from_telecaller as the Admin (reassign_count 1)",
            )

        tm = ctx[f"tm-{line}"]

        async def tm_move(line=line, tm=tm, tc2=tc2) -> None:
            lead_id = wt_uuid(f"lead:{line}:p5")
            async with database.AsyncSessionLocal() as db:
                lead = await db.get(Lead, lead_id)
                team = await db.scalar(
                    select(StaffTeam).where(
                        StaffTeam.manager_staff_profile_uuid == tm.profile_id,
                        StaffTeam.business_line == line,
                        StaffTeam.member_role == "telecaller",
                        StaffTeam.archived_at.is_(None),
                    )
                )
            if (
                lead is None
                or team is None
                or lead.assigned_telecaller_profile_uuid == tc2.profile_id
            ):
                return
            async with rls_session(tm) as db:
                await team_manager.reassign_lead(
                    db,
                    team.id,
                    tm.profile_id,
                    lead_id,
                    tc2.profile_id,
                    actor_uuid=tm.user_id,
                    actor_role="sub_admin",
                )

        if await attempt(ctx.report, f"Team Manager lead reassignment ({line})", tm_move):
            ctx.report.ok(
                f"Team Manager reassigned a lead between Telecallers ({LINE_LABELS[line]})",
                "team_manager.reassign_lead in the Team Manager's RLS session",
            )

    async def expire() -> None:
        await expire_agent_leads()

    if await attempt(ctx.report, "Agent lead expiry", expire):
        ctx.report.ok(
            "Agent leads past their window expired",
            "jobs.expire_agent_leads (the scheduler job; also expires any other overdue lead)",
        )
    for line in LINES:
        agent = ctx[f"ag-{line}-2"]

        async def resubmit(line=line, agent=agent) -> None:
            lead_id = wt_uuid(f"lead:{line}:x1")
            async with database.AsyncSessionLocal() as db:
                lead = await db.get(Lead, lead_id)
            if lead is None or lead.resubmit_count or lead.agent_expired_at is None:
                return
            await leads_service.resubmit_agent_lead(
                lead_id=lead_id,
                agent_profile_uuid=agent.profile_id,
                actor_auth_user_uuid=agent.user_id,
            )

        if await attempt(ctx.report, f"Agent lead resubmission ({line})", resubmit):
            ctx.report.ok(
                "Expired Agent lead resubmitted and returned to its Telecaller "
                f"({LINE_LABELS[line]})",
                "leads.resubmit_agent_lead as the Agent (resubmit_count and reassign_count 1)",
            )


async def seed_relationships(ctx: Ctx) -> None:
    for line in LINES:
        for n in (1, 2):
            client = ctx[f"cl-{line}-{n}"]

            async def auto(client=client, line=line) -> None:
                async with owner_session() as db:
                    await client_relationships.ensure_assigned(
                        db, client_profile_uuid=client.profile_id, business_line=line
                    )

            how = "the Agent who introduced them" if n == 1 else "least-loaded"
            if await attempt(ctx.report, f"Client RM ({client.person.key}, {how})", auto):
                ctx.report.ok(
                    f"Client Relationship Manager by {how}: {client.person.key}",
                    "client_relationships.ensure_assigned (the function the client journeys call)",
                )
        client = ctx[f"cl-{line}-3"]
        target = ctx["all-access"].profile_id if line == "loans" else None

        async def by_admin(client=client, target=target) -> None:
            async with database.AsyncSessionLocal() as db:
                current = await db.get(ClientRelationshipManager, client.profile_id)
                if target is not None:
                    if current is not None and current.staff_profile_uuid == target:
                        return
                elif current is None and await client_relationships._cleared_by_admin(
                    db, client.profile_id
                ):
                    return
            async with rls_session(ctx.main_admin) as db:
                await client_relationships.admin_set(
                    db,
                    client_profile_id=client.profile_id,
                    sub_admin_profile_id=target,
                    actor_id=ctx.main_admin.user_id,
                )

        label = "set by the Main Admin" if target else "explicit no Relationship Manager"
        if await attempt(ctx.report, f"Client RM ({client.person.key}, {label})", by_admin):
            ctx.report.ok(
                f"Client Relationship Manager {label}: {client.person.key}",
                "client_relationships.admin_set in the Main Admin's RLS session",
            )
        rm = ctx[f"rm-{line}"]

        async def notes(rm=rm, line=line) -> None:
            client_id = ctx[f"cl-{line}-1"].profile_id
            agent_id = ctx[f"ag-{line}-1"].profile_id
            async with database.AsyncSessionLocal() as db:
                have = set(
                    await db.scalars(
                        text("SELECT note FROM relationship_activity WHERE staff_profile_id = :s"),
                        {"s": rm.profile_id},
                    )
                )
            client_note = (
                "Called about the disbursed loan; wants a top-up next quarter."
                if line == "loans"
                else "Visited the booked flat; registration planned for January."
            )
            if client_note not in have:
                async with rls_session(rm) as db:
                    await client_relationships.add_note(
                        db,
                        client_profile_id=client_id,
                        staff_profile_id=rm.profile_id,
                        payload=RelationshipActivityInput(kind="follow_up", note=client_note),
                    )
            agent_note = "Recommend two more referrals this month to reach the contest target."
            if agent_note not in have:
                async with rls_session(rm) as db:
                    await db.execute(
                        text(
                            "INSERT INTO relationship_activity "
                            "(id, agent_profile_id, staff_profile_id, kind, note) "
                            "VALUES (:id, :agent, :staff, 'recommendation', :note)"
                        ),
                        {
                            "id": uuid4(),
                            "agent": agent_id,
                            "staff": rm.profile_id,
                            "note": agent_note,
                        },
                    )
                    await db.commit()

        if await attempt(ctx.report, f"Relationship Manager notes ({line})", notes):
            ctx.report.ok(
                f"Relationship Manager notes on a Client and an Agent ({LINE_LABELS[line]})",
                "client_relationships.add_note and the Agent activity insert, in the "
                "Relationship Manager's RLS session (policies re-check the grant)",
            )


# ---------------------------------------------------------------------------
# Agent and Client payments
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Earning:
    key: str
    category: str  # commission | referral_bonus | cashback | contest_reward
    who: str
    amount: int
    paid_on: date
    outcome: str = "settled"
    record: int | None = None  # loan application / deal index for commissions and cashback


EARNINGS = (
    # Loans: Agent 1 is on 18% GST and 5% TDS; Client 1 on 5% GST.
    Earning("c1", "commission", "ag-loans-1", 12_000 * RUPEE, date(2026, 11, 3), record=0),
    Earning("c2", "commission", "ag-loans-1", 8_500 * RUPEE, date(2026, 11, 18), record=1),
    Earning("c3", "commission", "ag-loans-1", 15_000 * RUPEE, date(2026, 2, 10), record=2),
    Earning("c4", "commission", "ag-loans-1", 6_000 * RUPEE, date(2026, 10, 6), "reversed", 3),
    Earning("c5", "commission", "ag-loans-2", 9_000 * RUPEE, date(2026, 9, 22), record=7),
    Earning("c6", "commission", "ag-loans-2", 4_000 * RUPEE, date(2026, 11, 24), "failed", 8),
    Earning("k1", "contest_reward", "ag-loans-1", 2_000 * RUPEE, date(2026, 11, 25)),
    Earning("r1", "referral_bonus", "cl-loans-1", 1_500 * RUPEE, date(2026, 11, 10)),
    Earning("r2", "referral_bonus", "cl-loans-2", 1_000 * RUPEE, date(2025, 12, 15)),
    Earning("r3", "referral_bonus", "cl-loans-3", 1_200 * RUPEE, date(2026, 10, 20)),
    Earning("f1", "cashback", "cl-loans-1", 2_500 * RUPEE, date(2026, 12, 2), record=4),
    Earning("f2", "cashback", "cl-loans-2", 1_800 * RUPEE, date(2026, 11, 12), record=7),
    # Real Estate
    Earning("c7", "commission", "ag-real_estate-1", 40_000 * RUPEE, date(2026, 11, 4), record=0),
    Earning("c8", "commission", "ag-real_estate-1", 35_000 * RUPEE, date(2026, 11, 19), record=1),
    Earning("c9", "commission", "ag-real_estate-1", 30_000 * RUPEE, date(2026, 3, 5), record=2),
    Earning("c10", "commission", "ag-real_estate-2", 25_000 * RUPEE, date(2026, 10, 14), record=6),
    Earning("k2", "contest_reward", "ag-real_estate-2", 2_000 * RUPEE, date(2026, 11, 26)),
    Earning("r4", "referral_bonus", "cl-real_estate-1", 5_000 * RUPEE, date(2026, 11, 12)),
    Earning("r5", "referral_bonus", "cl-real_estate-2", 5_000 * RUPEE, date(2026, 9, 15)),
    Earning("r6", "referral_bonus", "cl-real_estate-3", 5_000 * RUPEE, date(2026, 1, 20)),
)
BULK_MONTH = date(2026, 11, 1)


def source_id(earning: Earning) -> UUID:
    return wt_uuid(f"earning:{earning.key}")


async def seed_earning_sources(ctx: Ctx) -> None:
    async def go() -> None:
        async with owner_session() as db:
            for earning in EARNINGS:
                who = ctx[earning.who]
                line = who.line
                sid = source_id(earning)
                model = {
                    "commission": Commission,
                    "referral_bonus": Referral,
                    "cashback": FeeCashback,
                    "contest_reward": ContestResult,
                }[earning.category]
                if await db.get(model, sid):
                    continue
                created = datetime.combine(earning.paid_on - timedelta(days=7), time(12), IST)
                if earning.category == "commission":
                    record_id = wt_uuid(
                        f"loan:{earning.record}" if line == "loans" else f"deal:{earning.record}"
                    )
                    parent = await db.get(
                        LoanApplication if line == "loans" else PropertyDeal, record_id
                    )
                    if parent is None:
                        raise HTTPException(409, "The client records for commissions are missing.")
                    db.add(
                        Commission(
                            id=sid,
                            agent_auth_user_uuid=who.user_id,
                            agent_profile_uuid=who.profile_id,
                            business_line=line,
                            lead_uuid=parent.lead_uuid,
                            loan_application_uuid=record_id if line == "loans" else None,
                            property_deal_uuid=record_id if line != "loans" else None,
                            agreed_amount_paise=earning.amount,
                            status="pending",
                            entered_by_uuid=ctx.main_admin.user_id,
                            notes=NOTE,
                            created_at=created,
                        )
                    )
                elif earning.category == "referral_bonus":
                    db.add(
                        Referral(
                            id=sid,
                            referrer_auth_user_uuid=who.user_id,
                            referred_mobile=prospect_mobile(350 + int(earning.key[1:])),
                            business_line=line,
                            conversion_status="accrued",
                            bonus_amount_paise=earning.amount,
                            accrual_reason="accrued",
                            converted_at=created,
                            created_at=created,
                        )
                    )
                elif earning.category == "cashback":
                    application = await db.get(LoanApplication, wt_uuid(f"loan:{earning.record}"))
                    if application is None:
                        raise HTTPException(409, "The loan applications for cashbacks are missing.")
                    db.add(
                        FeeCashback(
                            id=sid,
                            loan_application_uuid=application.id,
                            client_profile_uuid=who.profile_id
                            if application.client_profile_uuid == who.profile_id
                            else application.client_profile_uuid,
                            recipient_auth_user_uuid=who.user_id,
                            business_line="loans",
                            processing_fee_paise=earning.amount,
                            amount_paise=earning.amount,
                            status="pending",
                            entered_by_uuid=ctx.main_admin.user_id,
                            notes=NOTE,
                            created_at=created,
                        )
                    )
                else:
                    contest_id = wt_uuid(f"contest:agent:{line}")
                    if not await db.get(Contest, contest_id):
                        await _contest(
                            db,
                            ctx,
                            contest_id,
                            line,
                            "agent",
                            f"Walkthrough {LINE_LABELS[line]} Agent drive",
                        )
                    db.add(
                        ContestResult(
                            id=sid,
                            contest_uuid=contest_id,
                            business_line=line,
                            kind="individual",
                            agent_profile_uuid=who.profile_id,
                            recipient_user_uuid=who.user_id,
                            qualified=True,
                            won=True,
                            metric_value=3,
                            prize_paise=earning.amount,
                            payment_status="unpaid",
                        )
                    )
                await db.flush()

    if await attempt(ctx.report, "Agent and Client earnings records", go):
        ctx.report.ok(
            "Commissions, referral rewards, fee cashbacks and Agent contest prizes",
            "Fixture earning records (as seed_payment_scenarios); paid through payment runs",
        )


async def bulk_run(ctx: Ctx, line: str, category: str) -> None:
    maker, admin = ctx[f"am-{line}"], ctx["admin"]
    mine = [e for e in EARNINGS if e.category == category and ctx[e.who].line == line]
    if not mine:
        return
    plan = {f"{category}:{source_id(e)}": e.outcome for e in mine}
    async with owner_session() as db:
        run = await _our_run(db, line, category, BULK_MONTH, maker.user_id)
        if run is None:
            detail = await runs.claim(
                db, maker.actor, RunPeriod(month=BULK_MONTH, business_line=line, category=category)
            )
            run = await db.get(PaymentRun, detail.run.id)
            if run.owner_id != maker.user_id:
                raise HTTPException(
                    409, "Another person's draft for this month holds the category."
                )
        if run.state == "draft":
            available = {c.key: c for c in await candidates(db, run)}
            rows = [{"key": key} for key in plan if key in available and not available[key].issue]
            if not rows:
                raise HTTPException(409, "No walkthrough earning is eligible for this run.")
            await runs.save(db, run, maker.actor, RunSelection(version=run.version, rows=rows))
            await runs.change(db, run, maker.actor, "submit", RunAction(version=run.version))
        if run.state == "submitted":
            await runs.change(db, run, admin.actor, "approve", RunAction(version=run.version))
            for item in await db.scalars(
                select(PaymentRunItem).where(PaymentRunItem.run_id == run.id)
            ):
                payout = await db.get(Payout, item.payout_id) if item.payout_id else None
                if payout is not None and payout.status == PayoutStatus.APPROVED:
                    hand_off(payout)
            await db.flush()
        run_id = run.id
    await deliver_outcomes(ctx, run_id, -1, plan)
    await backdate(run_id)


async def backdate(run_id: UUID) -> None:
    """Move each settled ledger entry to its planned payment day (statement history)."""
    days = {f"{e.category}:{source_id(e)}": e.paid_on for e in EARNINGS}
    async with owner_session() as db:
        for item in await db.scalars(select(PaymentRunItem).where(PaymentRunItem.run_id == run_id)):
            payout = await db.get(Payout, item.payout_id) if item.payout_id else None
            when = days.get(item.source_key)
            if payout is None or when is None or payout.ledger_transaction_id is None:
                continue
            moment = datetime.combine(when, time(15, 30), IST)
            await db.execute(
                update(Transaction)
                .where(
                    Transaction.id == payout.ledger_transaction_id, Transaction.created_at != moment
                )
                .values(created_at=moment)
            )
            if payout.reversal_transaction_id is not None:
                await db.execute(
                    update(Transaction)
                    .where(Transaction.id == payout.reversal_transaction_id)
                    .values(created_at=moment + timedelta(days=2))
                )


async def seed_approval_queue(ctx: Ctx) -> None:
    """Submit a dedicated referral batch per department without touching an existing draft."""
    for line, number in zip(LINES, (398, 399), strict=True):

        async def submit(line=line, number=number):
            maker = ctx[f"am-{line}"]
            recipient = ctx[f"cl-{line}-1"]
            run_id = wt_uuid(f"approval-queue:{line}")
            source_id = wt_uuid(f"approval-referral:{line}")
            async with owner_session() as db:
                await finance_access(db, maker.actor, line, prepare=True)
                if await db.get(PaymentRun, run_id):
                    return
                db.add(
                    Referral(
                        id=source_id,
                        referrer_auth_user_uuid=recipient.user_id,
                        referred_mobile=prospect_mobile(number),
                        business_line=line,
                        conversion_status="accrued",
                        bonus_amount_paise=1_500 * RUPEE,
                        accrual_reason="accrued",
                        converted_at=datetime.now(UTC),
                    )
                )
                run = PaymentRun(
                    id=run_id,
                    category="referral_bonus",
                    business_line=line,
                    month=DECEMBER,
                    owner_id=maker.user_id,
                    state="draft",
                )
                runs.event(
                    run, maker.user_id, "Claimed", "Development walkthrough referral rewards"
                )
                db.add(run)
                await db.flush()
                await runs.save(
                    db,
                    run,
                    maker.actor,
                    RunSelection(
                        version=run.version, rows=[{"key": f"referral_bonus:{source_id}"}]
                    ),
                )
                await runs.change(db, run, maker.actor, "submit", RunAction(version=run.version))

        label = f"Referral approval example ({line})"
        if await attempt(ctx.report, label, submit):
            ctx.report.ok(label, "Account Manager submitted the batch for independent review")


async def seed_bulk_runs(ctx: Ctx) -> None:
    for line in LINES:
        for category in ("commission", "referral_bonus", "cashback", "contest_reward"):

            async def go(line=line, category=category) -> None:
                await bulk_run(ctx, line, category)

            if any(e.category == category and ctx[e.who].line == line for e in EARNINGS) and (
                await attempt(ctx.report, f"{category} run ({line})", go)
            ):
                ctx.report.ok(
                    f"{LINE_LABELS[line]} {category.replace('_', ' ')} run approved and settled",
                    "payment_runs.claim / save / change; settle_from_webhook; ledger date moved "
                    "to the planned payment day",
                )


# ---------------------------------------------------------------------------
# Notifications and the run
# ---------------------------------------------------------------------------


async def mark_some_read(ctx: Ctx) -> None:
    async def go() -> None:
        async with owner_session() as db:
            for who in ctx.people.values():
                rows = list(
                    await db.scalars(
                        select(Notification)
                        .where(Notification.user_uuid == who.user_id)
                        .order_by(Notification.created_at)
                    )
                )
                if len(rows) >= 2 and not any(row.read_at for row in rows):
                    rows[0].read_at = datetime.now(UTC)

    if await attempt(ctx.report, "Notifications read state", go):
        ctx.report.ok(
            "Notifications from the real emit paths; the oldest read, the rest unread",
            "Lead, attendance, payroll request and payment events above",
        )


async def walkthrough(*, reset: bool = False) -> Ctx:
    dev_only()
    calendar_ready()
    quiet_providers()
    ctx = Ctx(report=Report())
    async with owner_session() as db:
        await ensure_accounts(db, ctx, reset=reset)
    ctx.report.ok("Accounts", f"{len(ROSTER)} roster accounts (fixture users and profiles)")
    await seed_access(ctx)
    await seed_teams(ctx)
    await seed_employment(ctx)
    await seed_payroll_setup(ctx)
    await seed_agent_client_rates(ctx)
    await seed_recipient_destinations(ctx)
    await seed_open_cashback(ctx)
    await seed_attendance_days(ctx)
    await seed_attendance_requests(ctx)
    await seed_december_requests(ctx)
    await seed_advances(ctx)
    await staff_contest(ctx)
    await seed_team_requests(ctx)
    closed_ok = await close_months(ctx)
    await seed_payroll(ctx, closed_ok)
    await seed_records(ctx)
    await seed_lead_flows(ctx)
    await seed_relationships(ctx)
    await seed_earning_sources(ctx)
    await seed_bulk_runs(ctx)
    await seed_team_requests(ctx, pending_only=True)
    await seed_approval_queue(ctx)
    await mark_some_read(ctx)
    return ctx


def credentials_table(ctx: Ctx | None) -> str:
    lines = [
        "Role | Department | Name | Mobile | Password | What to check",
        "--- | --- | --- | --- | --- | ---",
    ]
    for person in ROSTER:
        if ctx is None:
            shown = "(not shown: printed once when created)"
        else:
            shown = ctx.passwords.get(person.key) or "(unchanged)"
        lines.append(
            f"{person.label} | {LINE_LABELS[person.line]} | {person.name} ({person.code}) | "
            f"{person.mobile} | {shown} | {person.checks}"
        )
    return "\n".join(lines)


def summary(ctx: Ctx) -> str:
    out = ["", f"Scenarios loaded or already present: {len(ctx.report.done)}"]
    out += [f"  + {scenario} [{how}]" for scenario, how in ctx.report.done]
    out.append(f"Scenarios skipped: {len(ctx.report.skipped)}")
    out += [f"  - {scenario}: {why}" for scenario, why in ctx.report.skipped]
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--credentials", action="store_true", help="Print the roster only.")
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="Give every walkthrough account a new random password (this roster only).",
    )
    args = parser.parse_args()
    if args.credentials:
        dev_only()
        print(credentials_table(None))
        return
    ctx = asyncio.run(walkthrough(reset=args.reset_passwords))
    print(credentials_table(ctx))
    print(summary(ctx))


if __name__ == "__main__":
    main()
