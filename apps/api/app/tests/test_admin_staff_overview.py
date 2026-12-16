"""GET /api/v1/admin/staff/{staff_id}/overview — round 6 S5, Admin staff overview.

Covers: a platform Admin reads every section for a Loans Telecaller on payroll
(profile and contacts, team and manager, hierarchy, statutory with the masked
PAN, salary structure, masked bank destination, advances, payslips, open
leads, this month's attendance) with no raw PAN or account number anywhere;
each read is audited with section names only; Admins and Officers get the
sections their role has; an unknown id is a 404 with no audit; Sub Admins and
line staff are refused. A delegated Admin needs the ``admin.staff_overview``
grant, reads only staff wholly inside its departments (a dual-line person
needs both, platform staff never), and gets no contact details; its payroll
sections also need the payroll pages' own grants (round 6 S6). This month's
attendance codes and leave balances follow the recorded days. An Admin
target's supervised Sub Admins follow the Admin supervision roster rule.

Requires: running Postgres + Redis. Fictional data only.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.deps import CurrentUser
from app.db import session as database
from app.models.attendance import AttendanceDay, AttendanceEmployment, AttendancePolicy
from app.models.audit_log import AuditAction, AuditLog
from app.models.payment_run import PaymentDestination, PaymentRun, PaymentRunItem, SalaryStructure
from app.models.profile import StaffRole
from app.models.salary_advance import SalaryAdvance
from app.schemas.admin_hierarchy import Grant
from app.schemas.payment_runs import BeneficiaryInput
from app.services import attendance, payment_setup
from app.services import staff_overview as service
from app.tests.contest_support import headers, seed_staff, sub_admin_token, token_for
from app.tests.payroll_support import person, unique_month
from app.tests.test_admin_hierarchy_api import _additional_admin, _grant_powers, _primary_admin
from app.tests.test_team_manager_api import _seed_lead, _seed_task

URL = "/api/v1/admin/staff/{}/overview"
FINANCE = "/api/v1/finance"
RAW_PAN = "ABCDE1234F"
RAW_ACCOUNT = "50100123456789"


def _today() -> date:
    return attendance.work_date(attendance.utc_now())


async def _main_admin(client: AsyncClient):
    token, user_id, staff_id = await _primary_admin(client)
    async with database.AsyncSessionLocal() as db:
        from app.models.profile import StaffProfile
        from app.models.user import User

        user = await db.get(User, user_id)
        staff = await db.get(StaffProfile, staff_id)
    return token, user, staff


async def _active_delegate(client: AsyncClient):
    """The shared Additional Admin, signed in. A freshly created Admin waits
    for a password change, and the finance checks behind the attendance and
    payroll reads (``finance_access``) admit only active accounts, so the
    tests no longer depend on another suite having activated it."""
    token, user_id, staff_id = await _additional_admin(client)
    async with database.AsyncSessionLocal() as db, db.begin():
        from app.models.user import User, UserStatus

        user = await db.get(User, user_id)
        user.status = UserStatus.ACTIVE
    return token, user_id, staff_id


async def _employ(staff_id: uuid.UUID, line: str = "loans") -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            AttendanceEmployment(
                staff_profile_id=staff_id,
                start_day=_today() - timedelta(days=60),
                end_day=None,
                business_line=line,
                version=1,
            )
        )


async def _payroll_records(
    client, main_token, main_user, main_staff, tele_user, tele_staff, *, month_base=1600
):
    """Statutory details, salary, a verified bank destination, an advance and
    an issued payslip for the Telecaller, through the real paths where the
    value matters (PAN encryption, destination masking)."""
    saved = await client.put(
        f"{FINANCE}/employees/{tele_staff.id}/statutory?line=loans",
        json={"pan": RAW_PAN, "aadhaar_last_four": "0123", "uan": "100200300400"},
        headers=headers(main_token),
    )
    assert saved.status_code == 200, saved.text
    today = _today()
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            SalaryStructure(
                staff_id=tele_staff.id,
                effective_from=today - timedelta(days=30),
                business_line="loans",
                components={"Basic": 2_500_000, "house_rent_allowance": 500_000},
                entered_by=main_user.id,
                provident_fund_paise=180_000,
                tds_bps=500,
            )
        )
        db.add(
            SalaryAdvance(
                staff_profile_uuid=tele_staff.id,
                business_line="loans",
                amount_paise=600_000,
                paid_month=today.replace(day=1),
                recovery_start_month=(today.replace(day=1) + timedelta(days=32)).replace(day=1),
                installment_paise=200_000,
                outstanding_paise=600_000,
                status="scheduled",
                note="Festival advance",
                created_by=main_user.id,
            )
        )
        month = unique_month(base=month_base)
        run = PaymentRun(
            category="salary",
            business_line="loans",
            month=month,
            owner_id=main_user.id,
            state="approved",
            history=[{"action": "Approved for release", "at": datetime.now(UTC).isoformat()}],
        )
        db.add(run)
        await db.flush()
        db.add(
            PaymentRunItem(
                run_id=run.id,
                user_id=tele_user.id,
                source_key=f"overview:{uuid.uuid4()}",
                amount_paise=2_820_000,
                snapshot={
                    "fixed": {"Basic": 2_500_000, "house_rent_allowance": 500_000},
                    "incentives": {},
                    "earned_awards": {},
                    "deductions": {"provident_fund": 180_000},
                },
            )
        )
    data = BeneficiaryInput.model_validate(
        {
            "method": "bank_account",
            "destination": {"account_number": RAW_ACCOUNT, "ifsc": "HDFC0001234"},
        }
    )
    tele = person(tele_user, tele_staff)
    async with database.AsyncSessionLocal() as db, db.begin():
        await payment_setup.save_destination(db, tele, "loans", data)
    async with database.AsyncSessionLocal() as db, db.begin():
        row = await db.get(PaymentDestination, (tele_user.id, "loans"))
        await payment_setup.verify_destination(
            db, person(main_user, main_staff), "loans", tele_user.id, row.version, data
        )
    return run.id


async def _audits(staff_id: uuid.UUID) -> list[AuditLog]:
    async with database.AsyncSessionLocal() as db:
        return list(
            await db.scalars(
                select(AuditLog)
                .where(
                    AuditLog.entity_uuid == staff_id,
                    AuditLog.action == AuditAction.STAFF_OVERVIEW_VIEWED,
                )
                .order_by(AuditLog.created_at)
            )
        )


@pytest.mark.asyncio
async def test_admin_reads_every_section_masked_and_audited(client: AsyncClient) -> None:
    main_token, main_user, main_staff = await _main_admin(client)
    manager_user, manager = await seed_staff(StaffRole.SUB_ADMIN, first_name="Mira")
    tele_user, tele = await seed_staff(
        StaffRole.TELECALLER, business_line="loans", first_name="Tara"
    )
    from app.tests.contest_support import seed_team

    team = await seed_team(manager, "loans", "telecaller", [tele])
    await _employ(tele.id)
    run_id = await _payroll_records(client, main_token, main_user, main_staff, tele_user, tele)
    await _seed_lead(tele.id, status="assigned")
    await _seed_lead(tele.id, status="working")
    await _seed_lead(tele.id, status="closed")

    res = await client.get(URL.format(tele.id), headers=headers(main_token))
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "private, no-store"
    assert RAW_PAN not in res.text and RAW_ACCOUNT not in res.text
    body = res.json()

    profile = body["profile"]
    assert profile["staff_id"] == str(tele.id) and profile["user_id"] == str(tele_user.id)
    assert (profile["first_name"], profile["role"], profile["role_label"]) == (
        "Tara",
        "telecaller",
        "Telecaller",
    )
    assert profile["staff_code"] == tele.staff_code
    assert profile["mobile"] == tele_user.mobile and profile["email"] == tele_user.email
    assert profile["contact_hidden"] is False
    assert profile["business_line"] == "loans" and profile["payroll_department"] == "loans"
    assert profile["date_of_joining"] == (_today() - timedelta(days=60)).isoformat()
    assert profile["profile_status"] == "active" and profile["account_status"] == "active"

    [listed_team] = body["teams"]
    assert listed_team["name"] == team.name
    assert listed_team["manager_staff_profile_uuid"] == str(manager.id)
    assert listed_team["manager_name"].startswith("Mira")
    [department] = body["hierarchy"]["departments"]
    assert department["department"] == "loans" and department["team"] == team.name
    assert department["chain"][0]["relation"] == "Team Manager"
    assert department["chain"][-1]["relation"] == "Main Admin"
    assert body["hierarchy"]["me"]["code"] == tele.staff_code

    statutory = body["statutory"]
    assert statutory["pan_masked"] == "ABCDE****F"
    assert statutory["aadhaar_last_four"] == "0123" and statutory["uan"] == "100200300400"

    salary = body["salary"]
    assert salary["monthly_gross_paise"] == 3_000_000
    assert {(c["key"], c["label"]) for c in salary["components"]} == {
        ("Basic", "Basic"),
        ("house_rent_allowance", "House Rent Allowance"),
    }
    assert (salary["provident_fund_paise"], salary["tds_bps"]) == (180_000, 500)

    assert body["destination"] == {
        "business_line": "loans",
        "method": "bank_account",
        "hint": "HDFC ****6789",
        "verified": True,
    }
    [advance] = body["advances"]
    assert (advance["amount_paise"], advance["status"]) == (600_000, "scheduled")
    [payslip] = body["payslips"]
    assert payslip["run_id"] == str(run_id)
    assert (payslip["net_paise"], payslip["gross_paise"], payslip["deductions_paise"]) == (
        2_820_000,
        3_000_000,
        180_000,
    )
    assert payslip["status"] == "zero_net"
    assert body["work"] == {
        "kind": "leads",
        "total": 2,
        "by_department": [{"business_line": "loans", "count": 2}],
    }
    assert body["attendance"]["month"] == _today().replace(day=1).isoformat()
    assert body["attendance"]["business_line"] == "loans"
    # An unrestricted Admin never has a payroll section withheld.
    assert body["payroll_hidden"] is False and body["payroll_hidden_sections"] == []

    [entry] = await _audits(tele.id)
    assert entry.actor_uuid == main_user.id and entry.actor_role == "admin"
    assert entry.business_line == "loans"
    detail = json.dumps(entry.detail)
    assert {"statutory", "salary", "destination", "payslips", "work"} <= set(
        entry.detail["sections"]
    )
    for value in (RAW_PAN, "ABCDE****F", tele_user.mobile, tele_user.email, "6789"):
        assert value not in detail

    # Unknown id: 404, no audit entry.
    unknown = uuid.uuid4()
    missing = await client.get(URL.format(unknown), headers=headers(main_token))
    assert missing.status_code == 404
    assert await _audits(unknown) == []

    # Sub Admins (even the team's own manager) and line staff are refused.
    sub_token, *_ = await sub_admin_token()
    manager_token = token_for(
        manager_user, "sub_admin", platform_scope="true", staff_profile=manager
    )
    tele_token = token_for(tele_user, "telecaller", business_line="loans", staff_profile=tele)
    for token in (sub_token, manager_token, tele_token):
        refused = await client.get(URL.format(tele.id), headers=headers(token))
        assert refused.status_code == 403, refused.text
    assert len(await _audits(tele.id)) == 1


@pytest.mark.asyncio
async def test_sections_follow_the_role(client: AsyncClient) -> None:
    main_token, *_ = await _main_admin(client)
    _, _, admin_staff_id = await _additional_admin(client)
    _, raiser = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    _, officer = await seed_staff(StaffRole.EMPLOYEE, business_line="loans", first_name="Omar")
    await _seed_task(officer.id, raiser.id, status="in_progress")
    await _seed_task(officer.id, raiser.id, status="completed")

    admin = (await client.get(URL.format(admin_staff_id), headers=headers(main_token))).json()
    assert admin["profile"]["role_label"] == "Admin"
    assert admin["profile"]["business_line"] is None
    for empty in ("statutory", "salary", "destination", "attendance", "work"):
        assert admin[empty] is None
    assert admin["advances"] == [] and admin["payslips"] == [] and admin["leave"] == []
    assert admin["hierarchy"]["me"]["role_label"] == "Admin"

    # Not on payroll yet: payroll sections are empty, work still shows.
    res = await client.get(URL.format(officer.id), headers=headers(main_token))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["profile"]["role_label"] == "Officer"
    assert body["profile"]["payroll_department"] is None
    assert body["statutory"] is None and body["salary"] is None and body["attendance"] is None
    assert body["work"]["kind"] == "tasks" and body["work"]["total"] == 1


@pytest.mark.asyncio
async def test_delegated_admin_needs_the_grant_and_stays_in_its_departments(
    client: AsyncClient,
) -> None:
    main_token, main_user, main_staff = await _main_admin(client)
    delegate_token, delegate_user_id, delegate = await _active_delegate(client)
    _, loans_caller = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    # On Loans payroll, so the delegate also reaches the payroll-backed reads.
    await _employ(loans_caller.id)
    _, estate_officer = await seed_staff(StaffRole.EMPLOYEE, business_line="real_estate")
    _, dual_caller = await seed_staff(StaffRole.TELECALLER, business_line="both")
    _, sub_admin = await seed_staff(StaffRole.SUB_ADMIN)
    # Employed in Real Estate: a Loans-only delegate cannot reach them either.
    _, moved_caller = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    await _employ(moved_caller.id, "real_estate")
    main, mine = headers(main_token), headers(delegate_token)

    async def status(staff_id) -> int:
        return (await client.get(URL.format(staff_id), headers=mine)).status_code

    await _grant_powers(
        client, main, delegate, [{"action": "admin.list_users", "scope": "platform"}]
    )
    assert await status(loans_caller.id) == 403

    await _grant_powers(
        client, main, delegate, [{"action": "admin.staff_overview", "scope": "loans"}]
    )
    res = await client.get(URL.format(loans_caller.id), headers=mine)
    assert res.status_code == 200, res.text
    profile = res.json()["profile"]
    assert profile["mobile"] is None and profile["email"] is None
    assert profile["contact_hidden"] is True
    # The finance checks behind the attendance read accept the overview grant.
    assert res.json()["attendance"] is not None
    assert res.json()["attendance"]["business_line"] == "loans"
    for outside in (estate_officer.id, dual_caller.id, sub_admin.id, moved_caller.id):
        assert await status(outside) == 404
    assert await status(main_staff.id) == 404
    [entry] = await _audits(loans_caller.id)
    assert entry.actor_uuid == delegate_user_id
    assert await _audits(estate_officer.id) == []

    await _grant_powers(
        client,
        main,
        delegate,
        [
            {"action": "admin.staff_overview", "scope": "loans"},
            {"action": "admin.staff_overview", "scope": "real_estate"},
        ],
    )
    for inside in (estate_officer.id, dual_caller.id, moved_caller.id):
        assert await status(inside) == 200
    # Platform staff stay with an unrestricted Admin.
    assert await status(sub_admin.id) == 404
    assert (await client.get(URL.format(sub_admin.id), headers=main)).status_code == 200
    await _grant_powers(client, main, delegate, [])


PAYROLL_SECTIONS = ["statutory", "salary", "destination", "advances", "payslips"]
PAYROLL_ACTIONS = (
    "payment_runs.read_statutory_profile",
    "payment_runs.salary",
    "payment_runs.beneficiaries",
    "payment_runs.list_salary_advances",
    "payment_runs.read_run",
)


@pytest.mark.asyncio
async def test_payroll_sections_also_need_the_payroll_pages_grants(client: AsyncClient) -> None:
    """Round 6 S6 (user decision): a delegated Admin with only the overview
    grant gets no payroll section; each section needs the grant its payroll
    page needs, for the person's departments. The audit names only what was
    returned."""
    main_token, main_user, main_staff = await _main_admin(client)
    delegate_token, _, delegate = await _active_delegate(client)
    tele_user, tele = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    await _employ(tele.id)
    await _payroll_records(client, main_token, main_user, main_staff, tele_user, tele)
    dual_user, dual = await seed_staff(StaffRole.TELECALLER, business_line="both")
    await _employ(dual.id)
    await _payroll_records(
        client, main_token, main_user, main_staff, dual_user, dual, month_base=2200
    )
    main, mine = headers(main_token), headers(delegate_token)
    overview = [{"action": "admin.staff_overview", "scope": "loans"}]
    loans_payroll = [{"action": action, "scope": "loans"} for action in PAYROLL_ACTIONS]

    async def read(staff_id) -> dict:
        res = await client.get(URL.format(staff_id), headers=mine)
        assert res.status_code == 200, res.text
        return res.json()

    async def audited(staff_id) -> set[str]:
        return set((await _audits(staff_id))[-1].detail["sections"])

    try:
        # The overview grant alone: every payroll section is withheld.
        await _grant_powers(client, main, delegate, overview)
        body = await read(tele.id)
        assert body["payroll_hidden"] is True
        assert body["payroll_hidden_sections"] == PAYROLL_SECTIONS
        assert (body["statutory"], body["salary"], body["destination"]) == (None, None, None)
        assert (body["advances"], body["payslips"]) == ([], [])
        text = json.dumps(body)
        assert "ABCDE****F" not in text and "6789" not in text and "100200300400" not in text
        # The rest of the overview is unchanged.
        assert body["profile"]["staff_code"] == tele.staff_code
        assert body["attendance"] is not None and body["work"] is not None
        assert (await audited(tele.id)).isdisjoint(PAYROLL_SECTIONS)

        # With the payroll pages' grants for the department: all visible.
        await _grant_powers(client, main, delegate, overview + loans_payroll)
        body = await read(tele.id)
        assert body["payroll_hidden"] is False and body["payroll_hidden_sections"] == []
        assert body["statutory"]["pan_masked"] == "ABCDE****F"
        assert body["salary"]["monthly_gross_paise"] == 3_000_000
        assert body["destination"]["hint"] == "HDFC ****6789"
        assert len(body["advances"]) == 1 and len(body["payslips"]) == 1
        assert set(PAYROLL_SECTIONS) <= await audited(tele.id)

        # Each section follows its own page's grant, in the person's
        # department only: a Real Estate run grant does not show Loans payslips.
        await _grant_powers(
            client,
            main,
            delegate,
            overview
            + [
                {"action": "payment_runs.read_statutory_profile", "scope": "loans"},
                {"action": "payment_runs.read_run", "scope": "real_estate"},
            ],
        )
        body = await read(tele.id)
        assert body["payroll_hidden_sections"] == PAYROLL_SECTIONS[1:]
        assert body["statutory"] is not None
        assert (body["salary"], body["destination"], body["payslips"]) == (None, None, [])
        sections = await audited(tele.id)
        assert "statutory" in sections and sections.isdisjoint(PAYROLL_SECTIONS[1:])

        # A dual-line person with Loans payroll grants only: the Loans entries
        # show, and advances and payslips are marked as partly withheld.
        both = overview + [{"action": "admin.staff_overview", "scope": "real_estate"}]
        await _grant_powers(client, main, delegate, both + loans_payroll)
        body = await read(dual.id)
        assert body["payroll_hidden"] is True
        assert body["payroll_hidden_sections"] == ["advances", "payslips"]
        assert body["statutory"] is not None and body["salary"] is not None
        assert body["destination"] is not None
        assert len(body["advances"]) == 1 and len(body["payslips"]) == 1
    finally:
        await _grant_powers(client, main, delegate, [])

    # An unrestricted Admin is unaffected.
    body = (await client.get(URL.format(tele.id), headers=main)).json()
    assert body["payroll_hidden"] is False and body["statutory"] is not None
    assert len(body["advances"]) == 1 and len(body["payslips"]) == 1


@pytest.mark.asyncio
async def test_attendance_and_leave_follow_this_months_records(client: AsyncClient) -> None:
    """Runs the service in a transaction that is rolled back, so the policy it
    adds for today never reaches other tests."""
    main_token, main_user, main_staff = await _main_admin(client)
    _, tele = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    await _employ(tele.id)
    today = _today()
    first = today.replace(day=1)
    async with database.AsyncSessionLocal() as db:
        await db.begin()
        version = (await db.scalar(select(func.max(AttendancePolicy.version))) or 0) + 1
        db.add(
            AttendancePolicy(
                version=version,
                effective_from=today,
                shift_start_minute=570,
                shift_minutes=540,
                grace_minutes=15,
                half_day_minutes=240,
                full_day_minutes=480,
                weekly_off=[6],
                leave_quotas={"casual": 24},
                session_clock=True,
                monthly_leave_rules={},
            )
        )
        await db.flush()
        day = first
        while day <= today:
            db.add(
                AttendanceDay(
                    staff_profile_id=tele.id,
                    day=day,
                    policy_version=version,
                    status="week_off" if day.weekday() == 6 else "present",
                    source="clock",
                    business_line="loans",
                    lop_units=0,
                )
            )
            day += timedelta(days=1)
        await db.flush()
        result = await service.overview(db, person(main_user, main_staff), tele.id)
        await db.rollback()

    month = result.attendance
    assert month is not None and month.month == first and month.business_line == "loans"
    assert month.lop_days == 0
    codes = {code.code: code for code in month.codes}
    if any(d.weekday() != 6 for d in (first + timedelta(n) for n in range(today.day))):
        assert codes["P"].used >= 1
    assert all(code.used or code.lop_units for code in month.codes)
    leave = {balance.leave_type: balance for balance in result.leave}
    assert leave["casual"].allocated_units == 24 and leave["casual"].used_units == 0
    assert leave["lop"].paid is False


@pytest.mark.asyncio
async def test_the_supervision_roster_follows_admin_supervision(client: AsyncClient) -> None:
    """An Admin target's supervised Sub Admins follow the Admin supervision
    roster rule: the Main Admin, or an Admin on reviewed grants with roster
    viewing; never an unrestricted legacy Admin."""
    _, main_user, main_staff = await _main_admin(client)

    def actor(staff_id, grants=None) -> CurrentUser:
        return CurrentUser(
            id=uuid.uuid4(),
            role="admin",
            mobile="",
            jti="",
            exp=0,
            staff_profile_uuid=staff_id,
            admin_grants=None if grants is None else frozenset(grants),
        )

    async with database.AsyncSessionLocal() as db:
        assert await service._sees_roster(db, actor(main_staff.id)) is True
        # Legacy Admins have no grant list (unrestricted) but are not the Main Admin.
        assert await service._sees_roster(db, actor(uuid.uuid4())) is False
        assert await service._sees_roster(db, actor(uuid.uuid4(), [])) is False
        assert (
            await service._sees_roster(
                db, actor(uuid.uuid4(), [Grant(action="staff.view", scope="platform")])
            )
            is True
        )
        assert (
            await service._sees_roster(
                db, actor(uuid.uuid4(), [Grant(action="admin.staff_overview", scope="loans")])
            )
            is False
        )
