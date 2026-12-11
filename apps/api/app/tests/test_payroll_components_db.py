"""Round 4 payroll components on PostgreSQL: salary advances, statutory details and
the attendance calculation. Fictional data only.

``audit_log.actor_uuid`` references ``auth_users``: every audit-writing call here
runs as a seeded account (``seed_staff`` through ``actor`` / ``enroll``).
"""

import json
from datetime import date, timedelta
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core import field_crypto
from app.core.security import create_access_token
from app.db import session as database
from app.models.attendance import AttendanceDay, AttendanceEmployment, AttendanceRolloverState
from app.models.audit_log import AuditAction, AuditLog
from app.models.payment_run import PaymentRun, PaymentRunItem
from app.models.profile import StaffRole, SubAdminAccessProfile
from app.models.salary_advance import SalaryAdvance, SalaryAdvanceRecovery
from app.models.statutory_profile import StaffStatutoryProfile
from app.schemas.payment_runs import RunAction, RunPeriod, RunSelection
from app.services import attendance_breakdown, salary_advances
from app.services import payment_runs as runs
from app.services.pay_documents import personal_documents
from app.services.payment_candidates import candidates
from app.services.payroll_calculation import calculate_month, rate_amount, working_days
from app.services.statutory_profiles import pan_associated_data
from app.tests.contest_support import as_role, headers, seed_staff, token_for
from app.tests.payroll_support import (
    attendance_policy,
    close_month,
    enroll,
    last_day,
    person,
    unique_month,
)
from app.tests.test_payment_runs import actor

FINANCE = "/api/v1/finance"
STRUCTURE = {"Basic": 2_000_000, "house_rent_allowance": 500_000}


async def account_manager(line: str):
    """A seeded Sub Admin with the Account Manager payroll grant for one department."""
    user, staff = await seed_staff(StaffRole.SUB_ADMIN, first_name="Payroll")
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            SubAdminAccessProfile(
                staff_profile_uuid=staff.id,
                status="active",
                version=1,
                grants=[
                    {
                        "assignment": "account_manager",
                        "business_line": line,
                        "actions": ["view", "prepare", "payroll"],
                    }
                ],
            )
        )
    return person(user, staff), token_for(
        user, "sub_admin", platform_scope="true", staff_profile=staff
    )


def staff_token(who) -> str:
    return create_access_token(
        {
            "sub": str(who.id),
            "role": who.role,
            "business_line": "loans",
            "platform_scope": "line",
            "staff_profile_uuid": str(who.staff_profile_uuid),
        }
    )


async def employ_through(who, month: date, policy: int) -> None:
    """Extend a fictional enrolment (bounded to its first month) through ``month``."""
    end = last_day(month)
    async with database.AsyncSessionLocal() as db, db.begin():
        employment = await db.get(AttendanceEmployment, who.staff_profile_uuid)
        day = employment.end_day + timedelta(days=1)
        employment.end_day = end
        employment.version += 1
        rollover = await db.get(AttendanceRolloverState, who.staff_profile_uuid)
        rollover.through_day = end
        while day <= end:
            db.add(
                AttendanceDay(
                    staff_profile_id=who.staff_profile_uuid,
                    day=day,
                    policy_version=policy,
                    status="week_off" if day.weekday() == 6 else "present",
                    source="clock",
                    business_line="loans",
                    lop_units=0,
                )
            )
            day += timedelta(days=1)


def first_monday(month: date) -> date:
    return month + timedelta(days=(7 - month.weekday()) % 7)


async def approve(manager, checker, month: date, key: str):
    async with database.AsyncSessionLocal() as db, db.begin():
        start = await runs.claim(
            db, manager, RunPeriod(month=month, category="salary", business_line="loans")
        )
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        await runs.save(db, run, manager, RunSelection(version=run.version, rows=[{"key": key}]))
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        await runs.change(db, run, manager, "submit", RunAction(version=run.version))
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, checker, admin_only=True)
        await runs.change(db, run, checker, "approve", RunAction(version=run.version))
    return start.run.id


async def draft_candidate(manager, month: date, recipient: UUID):
    """Claim (or reopen) the month's draft and derive the candidate twice."""
    async with database.AsyncSessionLocal() as db, db.begin():
        start = await runs.claim(
            db, manager, RunPeriod(month=month, category="salary", business_line="loans")
        )
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        first = {c.recipient_id: c for c in await candidates(db, run)}[recipient]
        again = {c.recipient_id: c for c in await candidates(db, run)}[recipient]
    return first, again


@pytest.mark.asyncio
async def test_statutory_details_are_encrypted_masked_and_audited_without_values(client):
    month = unique_month(base=1200, month=3)
    policy = await attendance_policy(month)
    checker = await actor(StaffRole.ADMIN)
    manager, manager_token = await account_manager("loans")
    _, other_token = await account_manager("real_estate")
    common = {"entered_by": checker, "components": {"Basic": 1_000_000}}
    tele = await enroll(StaffRole.TELECALLER, month, policy, checker, **common)
    officer = await enroll(StaffRole.EMPLOYEE, month, policy, checker, **common)
    # The Account Manager is on the department's payroll too.
    await enroll(StaffRole.SUB_ADMIN, month, policy, checker, existing=manager, **common)
    path = f"{FINANCE}/employees/{tele.staff_profile_uuid}/statutory?line=loans"
    body = {
        "pan": " abcde1234f ",
        "aadhaar_last_four": "0123",
        "uan": "100200300400",
        "pf_number": "dm/demo/0012345",
        "date_of_birth": "1990-05-17",
        "gender": "female",
        "work_location": "Demo City",
    }

    # Denials: another department's manager, a non-manager, the person themself,
    # and the manager editing their own record.
    own_path = f"{FINANCE}/employees/{manager.staff_profile_uuid}/statutory?line=loans"
    for url, token, code in (
        (path, other_token, 403),
        (path, staff_token(officer), 403),
        (path, staff_token(tele), 403),
        (own_path, manager_token, 403),
    ):
        refused = await client.put(url, json=body, headers=headers(token))
        assert refused.status_code == code, refused.text
    assert (await client.get(path, headers=headers(staff_token(officer)))).status_code == 403

    saved = await client.put(path, json=body, headers=headers(manager_token))
    assert saved.status_code == 200, saved.text
    data = saved.json()
    assert "ABCDE1234F" not in saved.text and "pan" not in data
    assert data["pan_masked"] == "ABCDE****F"
    assert data["aadhaar_last_four"] == "0123"
    assert (data["uan"], data["pf_number"]) == ("100200300400", "DM/DEMO/0012345")
    assert (data["gender"], data["gender_label"]) == ("female", "Female")
    assert data["date_of_birth"] == "1990-05-17" and data["work_location"] == "Demo City"

    async with database.AsyncSessionLocal() as db:
        row = await db.get(StaffStatutoryProfile, tele.staff_profile_uuid)
        first_version = row.pan_version
        assert b"ABCDE1234F" not in row.pan_encrypted and row.pan_masked == "ABCDE****F"
        assert (
            field_crypto.decrypt(
                row.pan_encrypted,
                associated_data=pan_associated_data(tele.staff_profile_uuid, row.pan_version),
            )
            == "ABCDE1234F"
        )

    # A partial update keeps the PAN; a new PAN replaces it with a new version.
    partial = await client.put(
        path, json={"work_location": "Other Demo City"}, headers=headers(manager_token)
    )
    assert partial.json()["pan_masked"] == "ABCDE****F"
    replaced = await client.put(path, json={"pan": "ZYXWV9876K"}, headers=headers(manager_token))
    assert replaced.json()["pan_masked"] == "ZYXWV****K"
    async with database.AsyncSessionLocal() as db:
        row = await db.get(StaffStatutoryProfile, tele.staff_profile_uuid)
        assert row.pan_version != first_version
        audits = (
            await db.scalars(
                select(AuditLog)
                .where(
                    AuditLog.entity_uuid == tele.staff_profile_uuid,
                    AuditLog.action == AuditAction.STAFF_STATUTORY_UPDATED,
                )
                .order_by(AuditLog.created_at)
            )
        ).all()
    assert [a.detail for a in audits] == [
        {
            "fields": [
                "aadhaar_last_four",
                "date_of_birth",
                "gender",
                "pan",
                "pf_number",
                "uan",
                "work_location",
            ]
        },
        {"fields": ["work_location"]},
        {"fields": ["pan"]},
    ]
    assert all(a.actor_uuid == manager.id for a in audits)
    logged = json.dumps([a.detail for a in audits])
    for value in ("ABCDE", "ZYXWV", "100200300400", "0012345", "1990", "Demo City"):
        assert value not in logged

    # The person reads their own details, PAN masked; nobody reads the table directly.
    mine = await client.get(f"{FINANCE}/me/statutory", headers=headers(staff_token(tele)))
    assert mine.status_code == 200 and mine.json()["pan_masked"] == "ZYXWV****K"
    assert "ZYXWV9876K" not in mine.text
    profile = await client.get(f"{FINANCE}/me/profile", headers=headers(staff_token(tele)))
    assert profile.status_code == 200, profile.text
    info = profile.json()
    assert info["statutory"]["aadhaar_last_four"] == "0123"
    assert info["statutory"]["pan_masked"] == "ZYXWV****K"
    assert info["date_of_joining"] == month.isoformat()
    assert info["departments"][0]["payment_hint"]
    assert "ZYXWV9876K" not in profile.text
    other = await client.get(f"{FINANCE}/me/profile", headers=headers(other_token))
    assert other.status_code == 200
    assert [d["department"] for d in other.json()["departments"]] == ["real_estate"]
    with pytest.raises(Exception, match="permission denied"):
        await as_role(
            "SELECT pan_encrypted FROM staff_statutory_profiles",
            user_uuid=checker.id,
            role="admin",
            platform_scope="true",
            staff_profile_uuid=checker.staff_profile_uuid,
        )


@pytest.mark.asyncio
async def test_advance_is_paid_recovered_once_and_explained(client, monkeypatch):
    # May and June share a financial year, so June's YTD includes May's advance.
    paid = unique_month(base=1200, month=5)
    due = paid.replace(month=6)
    monkeypatch.setattr(salary_advances, "open_months", lambda now=None: (paid, due))
    policy = await attendance_policy(paid)
    checker = await actor(StaffRole.ADMIN)
    manager, manager_token = await account_manager("loans")
    other_line, other_token = await account_manager("real_estate")
    monday = first_monday(paid)
    loss = {monday: 4, monday + timedelta(days=1): 1}
    tele = await enroll(
        StaffRole.TELECALLER,
        paid,
        policy,
        checker,
        entered_by=checker,
        components=STRUCTURE,
        standing={"provident_fund_paise": 100_000, "esi_bps": 75},
        loss=loss,
    )
    officer = await enroll(
        StaffRole.EMPLOYEE, paid, policy, checker, entered_by=checker, components={"Basic": 1}
    )
    await employ_through(tele, due, policy)
    tele_token, officer_token = staff_token(tele), staff_token(officer)
    url = f"{FINANCE}/advances?line=loans"
    body = {
        "staff_id": str(tele.staff_profile_uuid),
        "amount_paise": 1_000_000,
        "paid_month": paid.isoformat(),
        "recovery_start_month": due.isoformat(),
        "installment_paise": 600_000,
        "note": "Synthetic medical advance",
    }

    for token in (other_token, officer_token, tele_token):
        assert (await client.post(url, json=body, headers=headers(token))).status_code == 403
    created = await client.post(url, json=body, headers=headers(manager_token))
    assert created.status_code == 201, created.text
    advance = created.json()
    advance_id = advance["id"]
    assert (advance["status"], advance["outstanding_paise"], advance["installments"]) == (
        "scheduled",
        1_000_000,
        2,
    )
    extra = await client.post(
        url,
        json={**body, "amount_paise": 50_000, "installment_paise": 50_000},
        headers=headers(manager_token),
    )
    cancel_extra = f"{FINANCE}/advances/{extra.json()['id']}/cancel"
    assert (
        await client.post(cancel_extra, json={"note": "x"}, headers=headers(other_token))
    ).status_code == 403
    cancelled = await client.post(
        cancel_extra, json={"note": "Recorded twice"}, headers=headers(manager_token)
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    again = await client.post(cancel_extra, json={"note": "Again"}, headers=headers(manager_token))
    assert again.status_code == 409

    mine = await client.get(f"{FINANCE}/me/advances", headers=headers(tele_token))
    assert {a["id"] for a in mine.json()} == {advance_id, extra.json()["id"]}
    assert (await client.get(f"{FINANCE}/me/advances", headers=headers(officer_token))).json() == []
    assert (await client.get(url, headers=headers(officer_token))).status_code == 403
    listed = await client.get(
        url + f"&staff_id={tele.staff_profile_uuid}&status=scheduled",
        headers=headers(manager_token),
    )
    assert [a["id"] for a in listed.json()] == [advance_id]

    # RLS: Admin, the department's payroll manager and the person only.
    sql = "SELECT id FROM salary_advances WHERE id = CAST(:id AS uuid)"

    async def visible(who, role, scope="false"):
        rows = await as_role(
            sql,
            user_uuid=who.id,
            role=role,
            platform_scope=scope,
            staff_profile_uuid=who.staff_profile_uuid,
            params={"id": advance_id},
        )
        return len(rows)

    assert await visible(tele, "telecaller") == 1
    assert await visible(officer, "employee") == 0
    assert await visible(manager, "sub_admin", "true") == 1
    assert await visible(other_line, "sub_admin", "true") == 0
    assert await visible(checker, "admin", "true") == 1

    # The payslip shows the statutory details entered by payroll.
    statutory = await client.put(
        f"{FINANCE}/employees/{tele.staff_profile_uuid}/statutory?line=loans",
        json={
            "pan": "ABCDE1234F",
            "uan": "100200300400",
            "pf_number": "DM/DEMO/0012345",
            "date_of_birth": "1990-05-17",
            "gender": "female",
            "work_location": "Demo City",
        },
        headers=headers(manager_token),
    )
    assert statutory.status_code == 200, statutory.text

    # Month 1: the advance is an earning, never taxed, the same on every regeneration.
    await close_month(paid)
    item, regenerated = await draft_candidate(manager, paid, tele.id)
    expected = calculate_month(paid, paid, last_day(paid), {paid: STRUCTURE}, loss)
    base = sum(expected.values())
    esi = rate_amount(base, 75)
    assert item.fixed == expected and item.issue == ""
    assert item.advances == regenerated.advances == {advance_id: 1_000_000}
    assert item.recoveries == {}
    assert item.gross_paise == base + 1_000_000
    assert item.deductions == {"provident_fund": 100_000, "esi": esi}
    assert item.amount_paise == item.gross_paise - 100_000 - esi

    async with database.AsyncSessionLocal() as db, db.begin():
        start = await runs.claim(
            db, manager, RunPeriod(month=paid, category="salary", business_line="loans")
        )
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        saved = await runs.save(
            db, run, manager, RunSelection(version=run.version, rows=[{"key": item.key}])
        )
        assert saved.items[0].advances == {advance_id: 1_000_000}
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        await runs.change(db, run, manager, "submit", RunAction(version=run.version))
    # While submitted, the month's advances are fixed.
    assert (await client.post(url, json=body, headers=headers(manager_token))).status_code == 409
    locked = await client.post(
        f"{FINANCE}/advances/{advance_id}/cancel",
        json={"note": "Too late"},
        headers=headers(manager_token),
    )
    assert locked.status_code == 409
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, checker, admin_only=True)
        await runs.change(db, run, checker, "approve", RunAction(version=run.version))

    async with database.AsyncSessionLocal() as db:
        row = await db.get(SalaryAdvance, UUID(advance_id))
        paid_item = await db.scalar(
            select(PaymentRunItem).where(
                PaymentRunItem.run_id == start.run.id, PaymentRunItem.user_id == tele.id
            )
        )
        settled = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.entity_uuid == row.id,
                    AuditLog.action == AuditAction.SALARY_ADVANCE_SETTLED,
                )
            )
        ).all()
        (slip,) = await personal_documents(db, tele)
    assert (row.status, row.outstanding_paise, row.paid_item_id) == (
        "recovering",
        1_000_000,
        paid_item.id,
    )
    assert [(a.detail["event"], a.actor_uuid) for a in settled] == [("paid", checker.id)]
    assert ("advance", "Advance", 1_000_000) in [
        (x.key, x.label, x.paid) for x in slip.earning_lines
    ]
    assert ("house_rent_allowance", "special_allowance") in [
        (x.key, x.group) for x in slip.earning_lines
    ]
    assert [x.label for x in slip.deduction_lines] == ["Provident Fund", "ESI (0.75%)"]
    assert slip.gross_paise == item.gross_paise and slip.amount_paise == item.amount_paise
    assert (slip.lop_days, slip.working_days) == (1.25, working_days(paid))
    assert slip.paid_days == slip.payable_days - 1.25
    assert (slip.pan_masked, slip.uan, slip.pf_number) == (
        "ABCDE****F",
        "100200300400",
        "DM/DEMO/0012345",
    )
    assert (slip.gender, slip.date_of_birth, slip.work_location) == (
        "Female",
        date(1990, 5, 17),
        "Demo City",
    )
    paid_cancel = await client.post(
        f"{FINANCE}/advances/{advance_id}/cancel",
        json={"note": "Too late"},
        headers=headers(manager_token),
    )
    assert paid_cancel.status_code == 409

    # The attendance calculation matches the payroll item: own view and the manager's.
    month_query = f"{FINANCE}/attendance-breakdown?line=loans&month={paid.isoformat()}"
    own = await client.get(month_query, headers=headers(tele_token))
    assert own.status_code == 200, own.text
    explained = own.json()
    assert {c["key"]: c["paid_paise"] for c in explained["components"]} == item.fixed
    assert {c["key"]: c["monthly_paise"] for c in explained["components"]} == STRUCTURE
    assert (explained["lop_units"], explained["lop_days"]) == (5, 1.25)
    assert explained["working_days"] == working_days(paid)
    assert explained["payable_days"] == slip.payable_days
    assert explained["paid_days"] == slip.paid_days
    assert len(explained["days"]) == last_day(paid).day
    assert [d["lop_units"] for d in explained["days"] if d["day"] == monday.isoformat()] == [4]
    theirs = await client.get(month_query + f"&user_id={tele.id}", headers=headers(manager_token))
    assert theirs.status_code == 200 and theirs.json() == explained
    for token in (officer_token, other_token):
        hidden = await client.get(month_query + f"&user_id={tele.id}", headers=headers(token))
        assert hidden.status_code == 404

    issued_query = f"{month_query}&payslip_id={slip.id}"
    issued = await client.get(issued_query, headers=headers(tele_token))
    assert issued.status_code == 200, issued.text
    assert issued.json() == {**explained, "payslip_id": str(slip.id)}
    denied = await client.get(issued_query, headers=headers(officer_token))
    assert denied.status_code == 404
    wrong_line = await client.get(
        issued_query.replace("line=loans", "line=real_estate"), headers=headers(tele_token)
    )
    assert wrong_line.status_code == 404

    # Compare a changed attendance source with the issued and legacy payslips.
    # This session rolls back its synthetic changes at exit.
    async with database.AsyncSessionLocal() as db:
        day = await db.get(AttendanceDay, (tele.staff_profile_uuid, monday))
        day.lop_units = 2
        await db.flush()
        current_month = await attendance_breakdown.breakdown(db, tele, "loans", paid)
        frozen = await attendance_breakdown.issued_breakdown(db, tele, "loans", paid, None, slip.id)
        assert current_month.lop_units == 3 and frozen.lop_units == 5
        assert [d.lop_units for d in frozen.days if d.day == monday] == [4]
        assert {c.key: c.paid_paise for c in frozen.components} == item.fixed
        assert {c.key: c.paid_paise for c in current_month.components} != item.fixed
        legacy = await db.get(PaymentRunItem, slip.id)
        legacy.snapshot = {
            key: val for key, val in legacy.snapshot.items() if key != "attendance_breakdown"
        }
        historical = await attendance_breakdown.issued_breakdown(
            db, tele, "loans", paid, None, slip.id
        )
        assert not historical.days and historical.lop_units == 5
        assert "Only the totals saved" in historical.issue
        legacy.snapshot = {**legacy.snapshot, "fixed": {}, "corrects_payslip": str(slip.id)}
        correction = await attendance_breakdown.issued_breakdown(
            db, tele, "loans", paid, None, slip.id
        )
        assert not correction.components and not correction.days
        assert "Supplemental correction" in correction.issue

    # Month 2: one installment, the same on regeneration, settled once at approval.
    await close_month(due)
    current, regenerated = await draft_candidate(manager, due, tele.id)
    assert current.advances == {}
    assert current.recoveries == regenerated.recoveries == {advance_id: 600_000}
    assert current.deductions["advance_recovery"] == 600_000
    second_run = await approve(manager, checker, due, current.key)
    async with database.AsyncSessionLocal() as db:
        row = await db.get(SalaryAdvance, UUID(advance_id))
        recovered = (
            await db.scalars(
                select(SalaryAdvanceRecovery).where(SalaryAdvanceRecovery.advance_id == row.id)
            )
        ).all()
        _, approved_month = await salary_advances.scheduled_for_month(
            db, "loans", due, [tele.staff_profile_uuid]
        )
        _, next_month = await salary_advances.scheduled_for_month(
            db, "loans", due.replace(month=7), [tele.staff_profile_uuid]
        )
        slips = await personal_documents(db, tele)
    assert (row.status, row.outstanding_paise) == ("recovering", 400_000)
    assert [(r.month, r.amount_paise) for r in recovered] == [(due, 600_000)]
    assert approved_month == {}  # the approved month never recovers again
    # The last installment is only what is still outstanding.
    assert next_month == {tele.staff_profile_uuid: {advance_id: 400_000}}
    # personal_documents lists the newest document first; pick June's payslip.
    (june,) = [d for d in slips if d.kind == "payslip" and d.month == due]
    assert ("advance_recovery", "Advance Recovery", 600_000) in [
        (x.key, x.label, x.paid) for x in june.deduction_lines
    ]
    assert june.ytd_earnings == item.gross_paise + current.gross_paise

    # Settling the approved item again is refused rather than double-counted.
    with pytest.raises(HTTPException) as twice:
        async with database.AsyncSessionLocal() as db, db.begin():
            run = await db.get(PaymentRun, second_run)
            again_item = await db.scalar(
                select(PaymentRunItem).where(
                    PaymentRunItem.run_id == second_run, PaymentRunItem.user_id == tele.id
                )
            )
            await salary_advances.settle_item(db, run, again_item, checker)
    assert twice.value.status_code == 409
