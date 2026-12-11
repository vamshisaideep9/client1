"""Generated payroll drafts and Account Manager month close (CS-032). Fictional data only."""

import asyncio
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.security import create_access_token
from app.db import session as database
from app.models.notification import Notification
from app.models.payment_run import PaymentRun, PaymentRunItem
from app.models.profile import StaffRole, SubAdminAccessProfile
from app.scheduler.main import build_scheduler
from app.schemas.payment_runs import RunPeriod
from app.services import attendance_month_close, payroll_drafts
from app.services import payment_runs as runs
from app.tests.contest_support import headers
from app.tests.payroll_support import (
    attendance_policy,
    close_month,
    enroll,
    unique_month,
)
from app.tests.test_payment_runs import actor


def bearer(who) -> dict[str, str]:
    return headers(
        create_access_token(
            {
                "sub": str(who.id),
                "role": who.role,
                "business_line": "",
                "platform_scope": "true",
                "staff_profile_uuid": str(who.staff_profile_uuid),
            }
        )
    )


async def grant_both_lines(manager) -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        access = await db.get(SubAdminAccessProfile, manager.staff_profile_uuid)
        access.grants = [
            {
                "assignment": "account_manager",
                "business_line": line,
                "actions": ["payroll", "prepare", "view"],
            }
            for line in ("loans", "real_estate")
        ]


@pytest.mark.asyncio
async def test_generation_is_idempotent_and_the_first_claim_takes_ownership():
    manager, checker = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    month = unique_month(month=9)
    policy = await attendance_policy(month)
    officer = await enroll(
        StaffRole.EMPLOYEE,
        month,
        policy,
        checker,
        components={"Basic": 2_000_000},
        entered_by=checker,
    )
    await enroll(
        StaffRole.SUB_ADMIN,
        month,
        policy,
        checker,
        components={"Basic": 3_000_000},
        entered_by=checker,
        existing=manager,
    )
    await close_month(month)

    async def draft():
        async with database.AsyncSessionLocal() as db, db.begin():
            return await payroll_drafts.draft_line(db, "loans", month, "Test schedule")

    outcomes = sorted(o for o, _ in await asyncio.gather(draft(), draft()))
    assert outcomes == ["created", "exists"]
    assert await payroll_drafts.generate(month, note="Rest") == {
        "loans": "exists",
        "real_estate": "created",
    }
    assert await payroll_drafts.generate(month, note="Again") == {
        "loans": "exists",
        "real_estate": "exists",
    }
    async with database.AsyncSessionLocal() as db:
        run = await db.scalar(
            select(PaymentRun).where(
                PaymentRun.month == month,
                PaymentRun.business_line == "loans",
                PaymentRun.category == "salary",
            )
        )
        recipients = set(
            await db.scalars(select(PaymentRunItem.user_id).where(PaymentRunItem.run_id == run.id))
        )
    assert run.owner_id is None and run.state == "draft"
    assert recipients == {officer.id, manager.id}

    async with database.AsyncSessionLocal() as db, db.begin():
        listed = await runs.summary(db, run, checker)
        assert listed.owner_name == "Unassigned" and listed.generated and not listed.mine
        claimed = await runs.claim(
            db, manager, RunPeriod(month=month, category="salary", business_line="loans")
        )
    assert claimed.run.owner_id == manager.id and claimed.run.mine
    assert [i.recipient_id for i in claimed.items] == [officer.id]
    assert [(e.action, e.actor_name) for e in claimed.history][0] == ("Generated", "System")
    assert claimed.history[-1].note == "Your own payment was removed for another preparer."
    async with database.AsyncSessionLocal() as db, db.begin():
        again = await runs.claim(
            db, checker, RunPeriod(month=month, category="salary", business_line="loans")
        )
    assert again.run.owner_id == manager.id  # a claimed draft keeps its owner


@pytest.mark.asyncio
async def test_open_attendance_skips_generation_and_reminds_finance():
    manager = await actor(StaffRole.SUB_ADMIN)
    month = unique_month(month=10)
    outcome = await payroll_drafts.generate(month, note="Monthly schedule", remind=True)
    assert outcome == {"loans": "attendance_open", "real_estate": "attendance_open"}
    async with database.AsyncSessionLocal() as db:
        reminders = (
            await db.scalars(
                select(Notification).where(
                    Notification.user_uuid == manager.id,
                    Notification.type == "payroll_updated",
                )
            )
        ).all()
        created = await db.scalar(select(PaymentRun.id).where(PaymentRun.month == month))
    assert created is None
    assert any("attendance is still open" in n.body for n in reminders)


def test_scheduler_drafts_the_previous_month_on_the_first_in_india():
    job = build_scheduler().get_job("payroll_autodraft")
    fields = {f.name: str(f) for f in job.trigger.fields}
    assert (fields["day"], fields["hour"], fields["minute"]) == ("1", "6", "0")
    assert str(job.trigger.timezone) == "Asia/Kolkata" and job.max_instances == 1
    # 20:30 UTC on 30 November is 02:00 IST on 1 December.
    assert payroll_drafts.scheduled_month(datetime(2026, 11, 30, 20, 30, tzinfo=UTC)) == date(
        2026, 11, 1
    )
    assert payroll_drafts.scheduled_month(datetime(2026, 1, 1, 0, 30, tzinfo=UTC)) == date(
        2025, 12, 1
    )


@pytest.mark.asyncio
async def test_account_manager_month_close_is_scoped_and_reopen_is_guarded(client, monkeypatch):
    # Readiness (pending requests, open shifts, rollover) is covered by the month-close
    # suite; other suites' backdated staff must not block this authorization test.
    async def ready(*_args):
        return None

    monkeypatch.setattr(attendance_month_close, "_check_ready", ready)
    loans_only, admin = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    both = await actor(StaffRole.SUB_ADMIN)
    await grant_both_lines(both)
    # Attendance months start in 2000; this stays before every other suite's policy.
    month = unique_month(base=2000, span=1, month=2 + uuid4().int % 11)
    policy = await attendance_policy(month)
    for role, line in ((StaffRole.EMPLOYEE, "loans"), (StaffRole.TELECALLER, "real_estate")):
        await enroll(
            role,
            month,
            policy,
            admin,
            components={"Basic": 1_000_000},
            entered_by=admin,
            line=line,
        )

    endpoint = f"/api/v1/attendance/months/{month}"
    note = {"expected_version": 0, "note": "Checked the month"}
    view = await client.get(endpoint, headers=bearer(loans_only))
    assert view.status_code == 200, view.text
    assert not view.json()["can_close"] and "Real Estate" in view.json()["close_blocker"]
    assert {t["business_line"] for t in view.json()["totals"]} <= {"loans"}
    refused = await client.post(f"{endpoint}/close", headers=bearer(loans_only), json=note)
    assert refused.status_code == 403 and "Real Estate" in refused.text

    closed = await client.post(f"{endpoint}/close", headers=bearer(both), json=note)
    assert closed.status_code == 200, closed.text
    async with database.AsyncSessionLocal() as db:
        drafts = (
            await db.scalars(
                select(PaymentRun).where(PaymentRun.month == month, PaymentRun.category == "salary")
            )
        ).all()
    assert {r.business_line for r in drafts} == {"loans", "real_estate"}
    assert all(r.owner_id is None and r.history[0]["action"] == "Generated" for r in drafts)

    async with database.AsyncSessionLocal() as db, db.begin():
        run = await db.get(PaymentRun, drafts[0].id)
        run.owner_id, run.state = both.id, "submitted"
    note["expected_version"] = 1
    guarded = await client.post(f"{endpoint}/reopen", headers=bearer(both), json=note)
    assert guarded.status_code == 409 and "submitted or approved" in guarded.text
    outside = await client.post(f"{endpoint}/reopen", headers=bearer(loans_only), json=note)
    assert outside.status_code == 403
    reopened = await client.post(f"{endpoint}/reopen", headers=bearer(admin), json=note)
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["revisions"][0]["reopened_at"]
