"""Payroll rules (CS-031): Sub Admins on payroll, structured pay, standing deductions."""

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import settings
from app.db import session as database
from app.models.audit_log import AuditLog
from app.models.profile import StaffProfile, StaffRole
from app.schemas.payment_runs import RunAction, RunPeriod, RunSelection, SalaryInput
from app.services import payment_runs as runs
from app.services import payment_setup
from app.services.pay_documents import personal_documents
from app.services.payment_candidates import candidates
from app.tests.payroll_support import attendance_policy, close_month, enroll, unique_month
from app.tests.test_payment_runs import actor


async def attempt(manager, run_id, rows):
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, run_id, manager, prepare=True)
        return await runs.save(db, run, manager, RunSelection(version=run.version, rows=rows))


@pytest.mark.asyncio
async def test_sub_admins_structured_pay_standing_deductions_and_payslip(monkeypatch):
    monkeypatch.setattr(settings, "PAYOUT_GATEWAY_SIMULATOR", True)
    manager, checker = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    month = unique_month()
    policy = await attendance_policy(month)
    common = {"entered_by": checker}
    team_manager = await enroll(
        StaffRole.SUB_ADMIN,
        month,
        policy,
        checker,
        components={"Basic": 4_000_000},
        standing={
            "provident_fund_paise": 180_000,
            "professional_tax_paise": 20_000,
            "tds_bps": 1_000,
        },
        **common,
    )
    officer = await enroll(
        StaffRole.EMPLOYEE, month, policy, checker, components={"Basic": 2_000_000}, **common
    )
    telecaller = await enroll(
        StaffRole.TELECALLER,
        month,
        policy,
        checker,
        components={"Basic": 1_000_000},
        standing={"provident_fund_paise": 3_000_000},
        **common,
    )
    # The preparing Account Manager is on payroll too, but never prepares their own pay.
    await enroll(
        StaffRole.SUB_ADMIN,
        month,
        policy,
        checker,
        components={"Basic": 5_000_000},
        existing=manager,
        **common,
    )
    await close_month(month)

    async with database.AsyncSessionLocal() as db, db.begin():
        await payment_setup.set_designation(
            db, checker, "loans", officer.staff_profile_uuid, "Senior Loan Officer"
        )
        await db.flush()
        audit = await db.scalar(
            select(AuditLog).where(AuditLog.entity_uuid == officer.staff_profile_uuid)
        )
        assert audit.detail == {"before": None, "after": "Senior Loan Officer"}
    with pytest.raises(HTTPException) as own:
        async with database.AsyncSessionLocal() as db, db.begin():
            await payment_setup.set_designation(
                db, manager, "loans", manager.staff_profile_uuid, "Account Manager"
            )
    assert own.value.status_code == 403
    with pytest.raises(HTTPException) as own_salary:
        async with database.AsyncSessionLocal() as db, db.begin():
            await payment_setup.add_salary(
                db,
                manager,
                "loans",
                SalaryInput(
                    staff_id=manager.staff_profile_uuid,
                    effective_from=month.replace(day=2),
                    components={"Basic": 9_000_000},
                ),
            )
    assert own_salary.value.status_code == 403

    async with database.AsyncSessionLocal() as db, db.begin():
        start = await runs.claim(
            db, manager, RunPeriod(month=month, category="salary", business_line="loans")
        )
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        found = {c.recipient_id: c for c in await candidates(db, run)}
    assert found[manager.id].issue == "The owner's payment requires a different preparer."
    tm = found[team_manager.id]
    assert tm.role == "sub_admin" and tm.fixed == {"Basic": 4_000_000} and not tm.issue
    assert tm.standard_deductions == {"provident_fund": 180_000, "professional_tax": 20_000}
    assert tm.standard_tds_bps == 1_000 and tm.gross_paise == 4_000_000
    assert tm.deductions == {"provident_fund": 180_000, "professional_tax": 20_000, "tds": 400_000}
    assert tm.amount_paise == 3_400_000
    assert found[officer.id].designation == "Senior Loan Officer"
    assert found[telecaller.id].amount_paise == -2_000_000

    tm_row = {"key": tm.key}
    officer_row = {
        "key": found[officer.id].key,
        "incentives": {"performance_bonus": 100_000, "petrol_allowance": 50_000},
        "reason": "August review",
    }
    tele_key = found[telecaller.id].key
    refusals = [
        ([{"key": tele_key, "incentives": {"petrol_allowance": 1}, "reason": "x"}], "Officers"),
        ([{"key": tele_key, "incentives": {"Petrol allowance": 1}, "reason": "x"}], "named"),
        ([{"key": tele_key, "deductions": {"tds": 1}, "reason": "x"}], "TDS rate"),
        ([{"key": tele_key, "incentives": {"gratuity": 1}, "reason": "x"}], "own section"),
        ([{"key": tele_key}], "below zero"),
        ([{"key": tele_key, "deductions": {"provident_fund": 100_000}}], "reason"),
        ([{"key": found[manager.id].key}], "different preparer"),
    ]
    for rows, message in refusals:
        with pytest.raises(HTTPException) as refused:
            await attempt(manager, start.run.id, rows)
        assert refused.value.status_code == 409 and message in refused.value.detail
    tele_row = {
        "key": tele_key,
        "deductions": {"provident_fund": 100_000},
        "tds_bps": 500,
        "reason": "PF capped for August",
    }
    saved = await attempt(manager, start.run.id, [tm_row, officer_row, tele_row])
    by_recipient = {i.recipient_id: i for i in saved.items}
    assert by_recipient[officer.id].amount_paise == 2_150_000
    # 5% TDS on ₹10,000 gross is ₹500; PF ₹1,000 as entered with a reason.
    assert by_recipient[telecaller.id].deductions == {"provident_fund": 100_000, "tds": 50_000}
    assert saved.run.total_paise == 3_400_000 + 2_150_000 + 850_000

    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        await runs.change(db, run, manager, "submit", RunAction(version=run.version))
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, checker, admin_only=True)
        await runs.change(db, run, checker, "approve", RunAction(version=run.version))

    async with database.AsyncSessionLocal() as db:
        (slip,) = await personal_documents(db, team_manager)
        staff = await db.get(StaffProfile, officer.staff_profile_uuid)
        (officer_slip,) = await personal_documents(db, officer)
    assert slip.gross_paise == 4_000_000 and slip.deductions_paise == 600_000
    assert slip.amount_paise == 3_400_000 and slip.tds_bps == 1_000
    assert [(x.label, x.paid) for x in slip.deduction_lines] == [
        ("Provident Fund", 180_000),
        ("Professional Tax", 20_000),
        ("TDS (10%)", 400_000),
    ]
    assert slip.payable_days == slip.working_days and slip.date_joined == month
    assert officer_slip.designation == "Senior Loan Officer"
    assert officer_slip.employee_code == staff.staff_code
    assert [(x.label, x.paid, x.actual) for x in officer_slip.earning_lines] == [
        ("Basic", 2_000_000, 2_000_000),
        ("Performance Bonus", 100_000, None),
        ("Petrol Allowance", 50_000, None),
    ]
    assert officer_slip.payment_mode == "UPI" and not officer_slip.ifsc
