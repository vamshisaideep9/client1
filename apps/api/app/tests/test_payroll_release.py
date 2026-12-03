from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.core.deps import CurrentUser
from app.db import session as database
from app.jobs.dispatch_payment_runs import dispatch_payment_runs
from app.models.attendance import (
    AttendanceDay,
    AttendanceEmployment,
    AttendanceMonthRevision,
    AttendancePolicy,
)
from app.models.payment_run import SalaryStructure
from app.models.profile import StaffRole
from app.schemas.payment_runs import BeneficiaryInput, RunAction, RunPeriod, RunSelection
from app.services import payment_runs as runs
from app.services import payment_setup, payments
from app.services.pay_documents import personal_documents
from app.services.payment_candidates import candidates
from app.services.payroll_calculation import working_days
from app.tests.contest_support import seed_staff
from app.tests.test_payment_runs import actor


@pytest.mark.asyncio
async def test_salary_approval_failure_retry_settlement_and_document_privacy(monkeypatch):
    monkeypatch.setattr(settings, "PAYOUT_GATEWAY_SIMULATOR", True)
    manager, checker = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    employee, staff = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    person = CurrentUser(
        id=employee.id,
        role="telecaller",
        staff_profile_uuid=staff.id,
        mobile="",
        jti="synthetic",
        exp=0,
    )
    month = date(1200 + uuid4().int % 700, 4, 1)
    while date(month.year, 4, 30).weekday() == 6:  # keep the joining day a working day
        month = month.replace(year=month.year + 1)
    last = month.replace(day=30)
    # One working day with one lost quarter at the working-day rate (CS-031).
    base = (3000000 * 3 + 2 * working_days(month)) // (4 * working_days(month))
    async with database.AsyncSessionLocal() as db, db.begin():
        policy = AttendancePolicy(
            version=month.year,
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
        db.add(policy)
        await db.flush()
        db.add_all(
            [
                AttendanceEmployment(
                    staff_profile_id=staff.id,
                    start_day=last,
                    end_day=last,
                    version=1,
                    business_line="loans",
                ),
                AttendanceDay(
                    staff_profile_id=staff.id,
                    day=last,
                    policy_version=policy.version,
                    status="present",
                    source="clock",
                    business_line="loans",
                    lop_units=1,
                ),
                AttendanceMonthRevision(
                    month=month, version=1, totals=[], closed_at=datetime.now(UTC)
                ),
                SalaryStructure(
                    staff_id=staff.id,
                    effective_from=last,
                    business_line="loans",
                    components={"Basic": 3000000},
                    entered_by=manager.id,
                ),
            ]
        )
        await payment_setup.save_destination(
            db,
            person,
            "loans",
            BeneficiaryInput.model_validate(
                {"method": "vpa", "destination": {"vpa": "fictional@demo"}}
            ),
        )
    async with database.AsyncSessionLocal() as db, db.begin():
        dest = (await payment_setup.beneficiaries(db, "loans", person.id))[0]
        await payment_setup.verify_destination(
            db,
            checker,
            "loans",
            person.id,
            dest.version,
            BeneficiaryInput.model_validate(
                {"method": "vpa", "destination": {"vpa": "fictional@demo"}}
            ),
        )
        start = await runs.claim(
            db, manager, RunPeriod(month=month, category="salary", business_line="loans")
        )
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        eligible = next(x for x in await candidates(db, run) if x.recipient_id == person.id)
        assert not eligible.issue and eligible.amount_paise == base
        assert eligible.working_days == working_days(month) and eligible.payable_days == 1
        saved = await runs.save(
            db,
            run,
            manager,
            RunSelection(
                version=run.version,
                rows=[
                    {
                        "key": eligible.key,
                        "incentives": {"Performance": 5000},
                        "deductions": {"Reviewed deduction": 1000},
                        "reason": "Monthly review",
                    }
                ],
            ),
        )
        assert saved.run.total_paise == base + 4000
        await runs.change(db, run, manager, "submit", RunAction(version=run.version))
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, checker, admin_only=True)
        with pytest.raises(HTTPException):
            await runs.change(db, run, manager, "approve", RunAction(version=run.version))
        assert not await personal_documents(db, person)
        released = await runs.change(db, run, checker, "approve", RunAction(version=run.version))
        payout_id = released.items[0].payout_id
    await dispatch_payment_runs()
    async with database.AsyncSessionLocal() as db:
        (slip,) = await personal_documents(db, person)
        assert slip.amount_paise == base + 4000 and slip.status == "initiated"
        assert not await personal_documents(db, manager)
        assert slip.ytd_earnings == base + 5000 and slip.ytd_deductions == 1000
        assert slip.gross_paise == base + 5000 and slip.deductions_paise == 1000
        assert slip.working_days == working_days(month) and slip.payable_days == 1
        assert slip.payment_mode == "UPI" and slip.bank_account
        original_id = slip.id
    await payments.simulate_gateway_event(
        payout_id=payout_id, event="payout.failed", actor_user_uuid=checker.id
    )
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, checker, admin_only=True)
        retried = await runs.retry(db, run, checker, payout_id, run.version)
        new_id = retried.items[0].payout_id
        assert new_id != payout_id
    await dispatch_payment_runs()
    await payments.simulate_gateway_event(
        payout_id=new_id, event="payout.processed", actor_user_uuid=checker.id
    )
    async with database.AsyncSessionLocal() as db:
        docs = await personal_documents(db, person)
        assert {x.kind for x in docs} == {"payslip", "receipt"}
        assert all(x.amount_paise == base + 4000 and x.status == "paid" for x in docs)
        receipt = next(x for x in docs if x.kind == "receipt")
        assert receipt.related_payslip == original_id and receipt.demo
    async with database.AsyncSessionLocal() as db, db.begin():
        adjustment = await runs.claim(
            db,
            manager,
            RunPeriod(month=month, category="salary", business_line="loans", supplemental=True),
        )
        run = await runs.locked(db, adjustment.run.id, manager, prepare=True)
        correction = next(x for x in await candidates(db, run) if x.recipient_id == person.id)
        assert correction.corrects_payslip == original_id and correction.fixed == {}
        await runs.save(
            db,
            run,
            manager,
            RunSelection(
                version=run.version,
                rows=[
                    {"key": correction.key, "incentives": {"Arrears": 2000}, "reason": "Correction"}
                ],
            ),
        )
        await runs.change(db, run, manager, "submit", RunAction(version=run.version))
        await runs.change(db, run, checker, "approve", RunAction(version=run.version))
        by_id = {x.id: x for x in await personal_documents(db, person)}
        assert by_id[original_id].ytd_earnings == base + 5000
        updated = next(x for x in by_id.values() if x.kind == "payslip" and x.id != original_id)
        assert updated.ytd_earnings == base + 7000 and updated.related_payslip == original_id
