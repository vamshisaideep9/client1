"""Admin staff overview (client feedback round 6, slice 5).

"Admin should have an option to view every detail about employees."

``overview`` gathers what an Admin may already see about one staff member from
the existing reads: the Users & staff identity and contacts, the Teams page's
team and manager, the job hierarchy (``staff_information.staff_hierarchy``),
the payroll statutory details, salary structure, masked payment destination,
advances and issued payslips (the finance services), this month's attendance
calculation and leave balances (the attendance services) and the open work
the Teams page counts (``staff_teams.open_work_counts``).

Access
------
* The route admits a platform Admin only (``require_platform_admin``). A
  delegated Admin also needs the ``admin.staff_overview`` grant, which the
  route registry checks before the handler runs, and sees only staff whose
  every department is one the grant names: a dual-line person needs both,
  and platform staff (Admins and Sub Admins, who have no department) need an
  unrestricted Admin. This is the rule of the ``delegated_admin_line`` RLS
  policy. Anyone else outside that scope, and an unknown id, get the same 404.
* A delegated Admin does not get contact details, because Users & staff leaves
  staff accounts out for them (``contact_hidden``).
* The payroll sections (statutory details, salary structure, payment
  destination, advances and payslips) also need, for a delegated Admin, the
  grant the matching payroll page needs, checked by that page's own
  ``finance_access`` call (round 6 S6, user decision; see ``PAYROLL_PAGES``).
  Without it, for a department of this person, the section is withheld and
  named in ``payroll_hidden_sections``. Unrestricted Admins are unaffected.

Data handling
-------------
Runs on the finance (owner) session, because the payroll tables are deny-all
for ``api_user``; every query is bounded to the one staff member, and the
department rule above is applied here. Nothing is decrypted: the PAN, Aadhaar,
bank account and UPI ID are the masked forms the source reads store. Personal
contact records, nominees and KYC documents are not read. Each read appends
one ``staff_overview_viewed`` audit entry naming the target and the sections
returned, never a value.
"""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser
from app.models.attendance import AttendanceEmployment
from app.models.audit_log import AuditAction
from app.models.loan import LoanType
from app.models.payment_run import PaymentRun, PaymentRunItem
from app.models.profile import StaffProfile, StaffRole, SubAdminAccessProfile
from app.models.user import User
from app.schemas.staff_overview import (
    StaffOverview,
    StaffOverviewAttendance,
    StaffOverviewDestination,
    StaffOverviewPayslip,
    StaffOverviewProfile,
    StaffOverviewSalary,
    StaffOverviewSalaryComponent,
    StaffOverviewWork,
    StaffOverviewWorkLine,
)
from app.services import attendance, attendance_breakdown, attendance_requests
from app.services import payment_setup as setup
from app.services.admin import operational_email_for, operational_mobile_for
from app.services.admin_hierarchy import main_id
from app.services.admin_powers import allowed_lines
from app.services.audit_log import record
from app.services.finance_access import finance_access
from app.services.pay_documents import issued_at, issued_payslips, payslip_lines
from app.services.payment_candidates import PAYROLL_ROLES
from app.services.payroll_calculation import SPECIAL_ALLOWANCES
from app.services.profile_metadata import role_profiles_for_users
from app.services.salary_advance_requests import monthly_gross, structure_today
from app.services.salary_advances import list_for_line
from app.services.staff_information import ROLE_LABELS, staff_hierarchy
from app.services.staff_teams import open_work_counts
from app.services.statutory_profiles import for_staff as statutory_for_staff
from app.services.sub_admin_access import read_access

ACTION = "admin.staff_overview"
DEPARTMENTS = ("loans", "real_estate")
NOT_FOUND = "Staff member not found."
OPEN_ADVANCES = ("scheduled", "recovering")
ADVANCE_LIMIT = 10
PAYSLIP_LIMIT = 6
# Each payroll section, the payroll page action whose grant a delegated Admin
# needs for it, and that page's ``finance_access`` flags (the flags only
# matter for Sub Admins, who cannot open the overview; they are kept so the
# check is the page's own).
PAYROLL_PAGES = {
    "statutory": ("payment_runs.read_statutory_profile", {"payroll": True}),
    # Salary structures have no read page of their own: they are entered on
    # payroll setup with the salary action.
    "salary": ("payment_runs.salary", {"prepare": True, "payroll": True}),
    "destination": ("payment_runs.beneficiaries", {"prepare": True}),
    "advances": ("payment_runs.list_salary_advances", {"payroll": True}),
    "payslips": ("payment_runs.read_run", {"payroll": True}),
}


def visible_departments(actor: CurrentUser) -> frozenset[str] | None:
    """The departments a delegated Admin's grant names; None for an
    unrestricted platform Admin."""
    lines = allowed_lines(actor, ACTION)
    return None if lines is None else frozenset(lines)


def staff_departments(staff: StaffProfile, employment: AttendanceEmployment | None) -> set:
    """Every department the person belongs to; None stands for platform staff."""
    if staff.business_line == "both":
        lines: set = set(DEPARTMENTS)
    elif staff.business_line:
        lines = {staff.business_line}
    else:
        lines = {None}
    if employment is not None:
        lines.add(employment.business_line)
    return lines


def in_scope(visible: frozenset[str] | None, departments: set) -> bool:
    return visible is None or (None not in departments and departments <= visible)


async def payroll_lines(
    db: AsyncSession, actor: CurrentUser, section: str, wanted
) -> frozenset[str]:
    """The departments of ``wanted`` in which the actor may read the payroll
    page behind ``section``: all of them for an unrestricted Admin, otherwise
    those the page's own ``finance_access`` check admits with the page's
    action (a delegated Admin needs that action's grant for the department)."""
    if actor.admin_grants is None:
        return frozenset(wanted)
    action, flags = PAYROLL_PAGES[section]
    page = replace(actor, admin_action=action)
    allowed = set()
    for line in sorted(wanted):
        try:
            await finance_access(db, page, line, **flags)
        except HTTPException:
            continue
        allowed.add(line)
    return frozenset(allowed)


async def _sees_roster(db: AsyncSession, actor: CurrentUser) -> bool:
    """Admin supervision's roster rule (``admin_hierarchy.overview`` and the
    RLS read policy on ``sub_admin_supervision``): the Main Admin, or an Admin
    on reviewed grants with roster viewing. An unrestricted legacy Admin does
    not see which Sub Admins another Admin supervises."""
    if actor.admin_grants is not None:
        return any(grant.action == "staff.view" for grant in actor.admin_grants)
    return await main_id(db) == actor.staff_profile_uuid


def _role_label(staff: StaffProfile) -> str:
    if staff.is_primary_admin:
        return "Main Admin"
    return ROLE_LABELS.get(staff.role, str(staff.role))


async def _target(db: AsyncSession, staff_id: UUID):
    return (
        await db.execute(
            select(StaffProfile, User, AttendanceEmployment)
            .join(User, User.id == StaffProfile.auth_user_uuid)
            .outerjoin(
                AttendanceEmployment, AttendanceEmployment.staff_profile_id == StaffProfile.id
            )
            .where(StaffProfile.id == staff_id)
        )
    ).one_or_none()


def _salary(structure) -> StaffOverviewSalary:
    return StaffOverviewSalary(
        effective_from=structure.effective_from,
        business_line=structure.business_line,
        components=[
            StaffOverviewSalaryComponent(
                key=key, label=SPECIAL_ALLOWANCES.get(key, key), monthly_paise=int(amount)
            )
            for key, amount in (structure.components or {}).items()
        ],
        monthly_gross_paise=monthly_gross(structure),
        provident_fund_paise=structure.provident_fund_paise or 0,
        gratuity_paise=structure.gratuity_paise or 0,
        professional_tax_paise=structure.professional_tax_paise or 0,
        esi_paise=structure.esi_paise or 0,
        esi_bps=structure.esi_bps or 0,
        tds_bps=structure.tds_bps or 0,
        gst_bps=structure.gst_bps or 0,
    )


async def _attendance(db, actor, line: str, user_id: UUID, month) -> StaffOverviewAttendance | None:
    """This month's attendance calculation, or None when it is unavailable
    (for example a record in another department)."""
    try:
        result = await attendance_breakdown.breakdown(db, actor, line, month, user_id)
    except HTTPException:
        return None
    return StaffOverviewAttendance(
        month=result.month,
        business_line=result.business_line,
        working_days=result.working_days,
        payable_days=result.payable_days,
        lop_days=result.lop_days,
        paid_days=result.paid_days,
        closed=result.closed,
        issue=result.issue,
        codes=[code for code in result.summary if code.used or code.lop_units],
    )


async def _payslips(db, user_id: UUID, lines) -> list[StaffOverviewPayslip]:
    stmt = issued_payslips(user_id)
    if lines is not None:
        stmt = stmt.where(PaymentRun.business_line.in_(sorted(lines)))
    rows = (
        await db.execute(
            stmt.order_by(
                PaymentRun.month.desc(), PaymentRun.updated_at.desc(), PaymentRunItem.id
            ).limit(PAYSLIP_LIMIT)
        )
    ).all()
    result = []
    for item, run, status in rows:
        earnings, deductions = payslip_lines(item.snapshot)
        result.append(
            StaffOverviewPayslip(
                id=item.id,
                run_id=run.id,
                month=run.month,
                business_line=run.business_line,
                net_paise=item.amount_paise,
                gross_paise=sum(line.paid for line in earnings),
                deductions_paise=sum(line.paid for line in deductions),
                status=status or "zero_net",
                issued_at=issued_at(run),
            )
        )
    return result


async def _advances(db, staff_id: UUID, lines):
    rows = []
    for line in sorted(lines):
        rows.extend(await list_for_line(db, line, staff_id))
    rows.sort(key=lambda row: row.created_at, reverse=True)
    rows.sort(key=lambda row: row.status not in OPEN_ADVANCES)
    return rows[:ADVANCE_LIMIT]


async def _work(db, staff: StaffProfile, lines) -> StaffOverviewWork | None:
    if staff.role == StaffRole.TELECALLER:
        counts, _ = await open_work_counts(db, telecallers=[staff.id])
        kind = "leads"
    elif staff.role == StaffRole.EMPLOYEE:
        _, counts = await open_work_counts(db, officers=[staff.id])
        kind = "tasks"
    else:
        return None
    by_line = [
        StaffOverviewWorkLine(business_line=line, count=count)
        for (_, line), count in sorted(counts.items(), key=lambda item: item[0][1])
        if lines is None or line in lines
    ]
    return StaffOverviewWork(
        kind=kind, total=sum(row.count for row in by_line), by_department=by_line
    )


async def overview(db: AsyncSession, actor: CurrentUser, staff_id: UUID) -> StaffOverview:
    visible = visible_departments(actor)
    found = await _target(db, staff_id)
    if found is None:
        raise HTTPException(404, NOT_FOUND)
    staff, user, employment = found
    departments = staff_departments(staff, employment)
    if not in_scope(visible, departments):
        raise HTTPException(404, NOT_FOUND)
    lines = visible if visible is not None else frozenset(DEPARTMENTS)
    today = attendance.work_date(attendance.utc_now())
    payroll = staff.role in PAYROLL_ROLES
    pay_line = employment.business_line if (payroll and employment) else None

    product = await db.get(LoanType, staff.loan_specialty_id) if staff.loan_specialty_id else None
    hide_contact = visible is not None
    profile = StaffOverviewProfile(
        staff_id=staff.id,
        user_id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        staff_code=staff.staff_code,
        role=staff.role.value,
        role_label=_role_label(staff),
        designation=staff.designation,
        business_line=staff.business_line,
        payroll_department=employment.business_line if employment else None,
        product_id=staff.loan_specialty_id,
        product_label=product.label if product else None,
        profile_status=staff.status.value,
        account_status=user.status.value,
        mobile=None if hide_contact else operational_mobile_for(user),
        email=None if hide_contact else operational_email_for(user),
        contact_hidden=hide_contact,
        date_of_joining=employment.start_day if employment else None,
        employment_end=employment.end_day if employment else None,
        account_created_at=user.created_at,
        last_login_at=user.last_login_at,
    )

    teams = [
        team
        for role_profile in (await role_profiles_for_users(db, [user.id])).get(user.id, [])
        if role_profile.profile_uuid == staff.id
        for team in role_profile.teams
        if team.business_line in lines
    ]
    access = (
        read_access(await db.get(SubAdminAccessProfile, staff.id))
        if staff.role == StaffRole.SUB_ADMIN
        else None
    )
    hierarchy = await staff_hierarchy(
        db,
        staff,
        " ".join(part for part in (user.first_name, user.last_name) if part),
        access,
        roster=staff.role == StaffRole.ADMIN and await _sees_roster(db, actor),
    )
    hierarchy.departments = [
        department
        for department in hierarchy.departments
        if department.department is None or department.department in lines
    ]

    statutory = salary = destination = attendance_month = None
    leave = []
    hidden: set[str] = set()
    concrete = frozenset(line for line in departments if line is not None)

    async def readable(section: str, wanted, mine) -> frozenset[str]:
        """The departments of ``wanted`` whose payroll page for ``section``
        the actor may read. Leaving out one of ``mine`` (this person's
        departments the section covers) withholds the section."""
        allowed = await payroll_lines(db, actor, section, wanted)
        if set(mine) - allowed:
            hidden.add(section)
        return allowed

    if pay_line is not None:
        if pay_line in await readable("statutory", {pay_line}, {pay_line}):
            try:
                statutory = await statutory_for_staff(db, pay_line, staff.id)
            except HTTPException:
                statutory = None
        if pay_line in await readable("destination", {pay_line}, {pay_line}):
            beneficiaries = await setup.beneficiaries(db, pay_line, user.id)
            if beneficiaries:
                saved = beneficiaries[0]
                destination = StaffOverviewDestination(
                    business_line=pay_line,
                    method=saved.method,
                    hint=saved.hint,
                    verified=saved.verified,
                )
        attendance_month = await _attendance(db, actor, pay_line, user.id, today.replace(day=1))
        leave = await attendance_requests.balances(db, staff.id, today)
    advances = []
    if payroll:
        structure = await structure_today(db, staff.id, today)
        # Without a structure the payroll department decides, so whether a
        # section is withheld never depends on whether a structure exists.
        salary_line = structure.business_line if structure is not None else pay_line
        if salary_line in lines and salary_line in await readable(
            "salary", {salary_line}, {salary_line}
        ):
            salary = _salary(structure) if structure is not None else None
        advances = await _advances(
            db, staff.id, await readable("advances", lines, lines & concrete)
        )
    slip_lines = await readable("payslips", lines, lines & concrete if payroll else ())
    payslips = await _payslips(db, user.id, None if visible is None else slip_lines)
    work = await _work(db, staff, lines)
    withheld = [section for section in PAYROLL_PAGES if section in hidden]

    result = StaffOverview(
        profile=profile,
        teams=teams,
        hierarchy=hierarchy,
        statutory=statutory,
        salary=salary,
        destination=destination,
        attendance=attendance_month,
        leave=leave,
        advances=advances,
        payslips=payslips,
        work=work,
        payroll_hidden=bool(withheld),
        payroll_hidden_sections=withheld,
    )
    sections = sorted(
        name
        for name in (
            "teams",
            "statutory",
            "salary",
            "destination",
            "attendance",
            "leave",
            "advances",
            "payslips",
            "work",
        )
        if getattr(result, name)
    )
    await record(
        db,
        action=AuditAction.STAFF_OVERVIEW_VIEWED,
        entity_type="staff_profile",
        entity_uuid=staff.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=next(iter(concrete)) if len(concrete) == 1 else None,
        # Section names only, never a value from them.
        detail={"sections": ["profile", "hierarchy", *sections]},
    )
    return result
