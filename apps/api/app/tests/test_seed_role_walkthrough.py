"""The role walkthrough seed: roster shape, guards and (on PostgreSQL) idempotency."""

import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.db import session as database
from app.models.attendance import AttendanceDay, AttendanceRequest
from app.models.fee_cashback import FeeCashback
from app.models.lead import Lead
from app.models.payment_run import PaymentDestination, PaymentRun, PaymentRunItem, SalaryStructure
from app.models.payout import Payout
from app.models.profile import StaffProfile, SubAdminAccessProfile
from app.models.staff_team import StaffTeamMember
from app.models.user import User
from app.schemas.payment_runs import RunPeriod, RunSelection, SalaryInput
from app.schemas.payroll_components import StatutoryProfileInput
from app.schemas.sub_admin_access import SubAdminAccessUpdate
from app.scripts import seed_role_walkthrough as walk
from app.scripts.role_walkthrough_roster import (
    ACCOUNT_RANGE,
    INDIAN_MOBILE,
    LINES,
    PAY_MONTHS,
    PAYROLL_STAFF,
    PROSPECT_RANGE,
    ROSTER,
    SUB_ADMIN_KEYS,
    grants_for,
    prospect_mobile,
    wt_uuid,
)

SCRIPTS = Path(walk.__file__).parent
OURS = {"role_walkthrough_roster.py", "seed_role_walkthrough.py"}


def _provider_free(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")
    monkeypatch.setattr(settings, "FINANCE_RUNS_LIVE_RELEASE", False)
    # quiet_providers() switches these off for the process; restore them afterwards.
    for name in ("NOTIFICATION_EMAIL_ENABLED", "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY"):
        monkeypatch.setattr(settings, name, getattr(settings, name))
    monkeypatch.setattr(settings, "VAPID_SUBJECT", settings.VAPID_SUBJECT)


def _prospect_numbers() -> set[str]:
    numbers = {prospect_mobile(210 + (0 if line == "loans" else 100)) for line in LINES}
    numbers |= {
        prospect_mobile(p.number) for line in LINES for p in walk.lead_plans(line) if p.number
    }
    numbers |= {
        prospect_mobile(350 + int(e.key[1:]))
        for e in walk.EARNINGS
        if e.category == "referral_bonus"
    }
    return numbers


def test_roster_identities_are_unique_and_valid():
    assert len({p.key for p in ROSTER}) == len(ROSTER) == 26
    assert len({p.mobile for p in ROSTER}) == len(ROSTER)
    assert len({p.code for p in ROSTER}) == len(ROSTER)
    assert len({p.email.lower() for p in ROSTER}) == len(ROSTER)
    for person in ROSTER:
        assert INDIAN_MOBILE.match(person.mobile)
        assert ACCOUNT_RANGE[0] <= person.mobile <= ACCOUNT_RANGE[1]
        assert person.email.endswith("@example.com")
    prospects = _prospect_numbers()
    assert all(INDIAN_MOBILE.match(m) for m in prospects)
    assert all(PROSPECT_RANGE[0] <= m <= PROSPECT_RANGE[1] for m in prospects)
    assert not prospects & {p.mobile for p in ROSTER}
    assert len({wt_uuid("user:" + p.key) for p in ROSTER}) == len(ROSTER)
    # One Admin who is never the Main Admin, one all-access Sub Admin, and per line
    # three Sub Admins, two Telecallers, two Officers, two Agents and three Clients.
    roles = [p.role for p in ROSTER]
    assert roles.count("admin") == 1 and roles.count("sub_admin") == 7
    for line in LINES:
        here = [p.role for p in ROSTER if p.line == line]
        assert (here.count("telecaller"), here.count("employee")) == (2, 2)
        assert (here.count("agent"), here.count("client")) == (2, 3)


def test_mobile_range_is_used_by_no_other_seeder_or_test():
    literal = re.compile(r"\+91\d{10}")
    sources = [p for p in SCRIPTS.glob("*.py") if p.name not in OURS]
    sources += [p for p in Path(__file__).parent.glob("*.py") if p.name != Path(__file__).name]
    taken = {m for path in sources for m in literal.findall(path.read_text(encoding="utf-8"))}
    assert not {m for m in taken if m.startswith("+919300000")}


def test_grants_have_valid_shapes():
    agents = {f"ag-{line}-{n}": wt_uuid(f"agent-test:{line}:{n}") for line in LINES for n in (1, 2)}
    for key in SUB_ADMIN_KEYS:
        grants = grants_for(key, agents)
        SubAdminAccessUpdate(status="active", grants=grants, expected_version=0)
        assert all("view" in grant.actions for grant in grants)
    full = grants_for("all-access")
    assert {(g.assignment, g.business_line) for g in full} == {
        (assignment, line)
        for assignment in ("team_manager", "account_manager", "relationship_manager")
        for line in LINES
    }
    for line in LINES:
        (rm,) = grants_for(f"rm-{line}", agents)
        assert sorted(rm.agent_profile_ids) == sorted(agents[f"ag-{line}-{n}"] for n in (1, 2))
        (am,) = grants_for(f"am-{line}")
        assert am.assignment == "account_manager" and set(am.actions) == {
            "view",
            "prepare",
            "payroll",
        }
        (tm,) = grants_for(f"tm-{line}")
        assert tm.assignment == "team_manager" and "review" in tm.actions


def test_payroll_inputs_pass_the_product_validators():
    for person in PAYROLL_STAFF:
        spec = {**walk.STRUCTURES[person.role], **walk.OVERRIDES.get(person.key, {})}
        SalaryInput(staff_id=wt_uuid(person.key), effective_from=PAY_MONTHS[0], **spec)
        walk.destination_input(person.key)
    for key, (pan, uan, pf, born) in walk.STATUTORY.items():
        StatutoryProfileInput(
            pan=pan,
            uan=uan,
            pf_number=pf,
            date_of_birth=born,
            gender=walk.GENDERS[key],
            work_location="Hyderabad",
        )
    # One Telecaller keeps an incomplete statutory profile on purpose.
    assert {p.key for p in PAYROLL_STAFF} - set(walk.STATUTORY) == {"tc-real_estate-2"}


def test_every_planned_month_has_a_late_login():
    weekly_off = [6]
    for person in PAYROLL_STAFF:
        for month in PAY_MONTHS:
            plan = walk.day_plan(person.key, month, weekly_off)
            assert all(day.month == month.month for day in plan)
            assert "LT" in plan.values()


def test_guards_refuse_outside_development_and_with_provider_keys(monkeypatch):
    _provider_free(monkeypatch)
    walk.dev_only()
    monkeypatch.setattr(settings, "ENV", "production")
    with pytest.raises(RuntimeError):
        walk.dev_only()
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_x")
    with pytest.raises(RuntimeError):
        walk.dev_only()
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "FINANCE_RUNS_LIVE_RELEASE", True)
    with pytest.raises(RuntimeError):
        walk.dev_only()
    with pytest.raises(RuntimeError):
        walk.calendar_ready(date(2026, 11, 30))
    walk.calendar_ready(date(2026, 12, 1))


def test_credentials_without_a_run_show_no_password():
    table = walk.credentials_table(None)
    assert table.count("(not shown: printed once when created)") == len(ROSTER)


async def _snapshot() -> dict[str, int]:
    users = [wt_uuid("user:" + p.key) for p in ROSTER]
    staff = [wt_uuid(f"{p.role}:{p.key}") for p in PAYROLL_STAFF]
    async with database.AsyncSessionLocal() as db:

        async def count(stmt) -> int:
            return int(await db.scalar(select(func.count()).select_from(stmt.subquery())))

        return {
            "users": await count(select(User.id).where(User.id.in_(users))),
            "days": await count(
                select(AttendanceDay.day).where(AttendanceDay.staff_profile_id.in_(staff))
            ),
            "requests": await count(
                select(AttendanceRequest.id).where(AttendanceRequest.staff_profile_id.in_(staff))
            ),
            "team_requests": await count(
                select(walk.PayrollRequest.id).where(
                    walk.PayrollRequest.staff_profile_uuid.in_(staff)
                )
            ),
            "runs": await count(select(PaymentRun.id).where(PaymentRun.owner_id.in_(users))),
            "items": await count(
                select(PaymentRunItem.id).where(PaymentRunItem.user_id.in_(users))
            ),
            "payouts": await count(
                select(Payout.id)
                .join(PaymentRunItem, PaymentRunItem.payout_id == Payout.id)
                .where(PaymentRunItem.user_id.in_(users))
            ),
            "leads": await count(select(Lead.id).where(Lead.mobile.like("+919300000%"))),
            "structures": await count(
                select(SalaryStructure.staff_id).where(SalaryStructure.staff_id.in_(staff))
            ),
            "destinations": await count(
                select(PaymentDestination.user_id).where(PaymentDestination.user_id.in_(users))
            ),
            "members": await count(
                select(StaffTeamMember.staff_profile_uuid).where(
                    StaffTeamMember.staff_profile_uuid.in_(staff)
                )
            ),
        }


async def _ensure_primary_admin():
    from app.scripts.seed_demo import seed_demo

    async with database.AsyncSessionLocal() as db:
        primary = await db.scalar(
            select(StaffProfile.id).where(StaffProfile.is_primary_admin.is_(True))
        )
    if primary is None:
        await seed_demo(include_media=False)


@pytest.mark.asyncio
async def test_walkthrough_seeds_once_and_repeats_as_a_no_op(live_app, monkeypatch):
    _provider_free(monkeypatch)
    await _ensure_primary_admin()
    first = await walk.walkthrough()
    done = {scenario for scenario, _ in first.report.done}
    assert "Accounts" in done
    after_first = await _snapshot()
    assert after_first["users"] == len(ROSTER)
    from app.services.pay_documents import personal_documents

    async with walk.owner_session() as db:
        for line in LINES:
            run = await db.get(PaymentRun, wt_uuid(f"approval-queue:{line}"))
            assert run and run.state == "submitted" and run.owner_id == first[f"am-{line}"].user_id
            assert await db.scalar(
                select(walk.PayrollRequest.id).where(
                    walk.PayrollRequest.staff_profile_uuid == first[f"of-{line}-2"].profile_id,
                    walk.PayrollRequest.status == "pending",
                )
            )
        docs = await personal_documents(db, first["of-loans-1"].actor)
        payslips = {doc.id for doc in docs if doc.kind == "payslip"}
        assert any(doc.kind == "receipt" and doc.related_payslip in payslips for doc in docs)

    async with database.AsyncSessionLocal() as db:
        for key in SUB_ADMIN_KEYS:
            access = await db.get(SubAdminAccessProfile, wt_uuid(f"sub_admin:{key}"))
            assert access is not None and access.status == "active" and access.grants
        admin = await db.get(StaffProfile, wt_uuid("admin:admin"))
        assert admin.is_primary_admin is False
    assert after_first["members"] == len(PAYROLL_STAFF)
    if any(s.startswith("Payroll Loans September") for s in done):
        assert after_first["payouts"] > 0
        async with database.AsyncSessionLocal() as db:
            gateway_ids = await db.scalars(
                select(Payout.gateway_payout_id)
                .join(PaymentRunItem, PaymentRunItem.payout_id == Payout.id)
                .join(PaymentRun, PaymentRun.id == PaymentRunItem.run_id)
                .where(PaymentRun.category == "salary", Payout.gateway_payout_id.is_not(None))
                .where(PaymentRunItem.user_id.in_([wt_uuid("user:" + p.key) for p in ROSTER]))
            )
            assert all(g.startswith(walk.TRAINING_GATEWAY_PREFIX) for g in gateway_ids)
    if any(s.startswith("Attendance days") for s in done):
        assert after_first["days"] > 0

    second = await walk.walkthrough()
    # Existing accounts keep their passwords; a rerun prints none and inserts nothing.
    assert all(password is None for password in second.passwords.values())
    assert walk.credentials_table(second).count("(unchanged)") == len(ROSTER)
    assert await _snapshot() == after_first


@pytest.mark.asyncio
async def test_walkthrough_cashback_can_be_reserved_once_across_months(live_app, monkeypatch):
    _provider_free(monkeypatch)
    walk.quiet_providers()
    await _ensure_primary_admin()
    ctx = walk.Ctx(report=walk.Report())
    async with walk.owner_session() as db:
        await walk.ensure_accounts(db, ctx, reset=False)
    await walk.seed_access(ctx)
    await walk.seed_recipient_destinations(ctx)
    await walk.seed_open_cashback(ctx)
    await walk.seed_open_cashback(ctx)
    assert not [
        why
        for scenario, why in ctx.report.skipped
        if scenario == "Fee cashback for manual selection"
    ]

    actor = ctx["admin"].actor
    async with database.AsyncSessionLocal() as db:
        cashback = (
            await db.scalars(
                select(FeeCashback).where(
                    FeeCashback.loan_application_uuid == walk.OPEN_CASHBACK_LOAN_ID
                )
            )
        ).one()
        key = f"cashback:{cashback.id}"
        drafts = []
        for month in (date(2026, 9, 1), date(2026, 10, 1)):
            detail = await walk.runs.claim(
                db, actor, RunPeriod(category="cashback", business_line="loans", month=month)
            )
            draft = await db.get(PaymentRun, detail.run.id)
            item = next(c for c in await walk.candidates(db, draft) if c.key == key)
            assert not item.issue and item.destination_version and item.amount_paise > 0
            drafts.append(draft)
        saved = await walk.runs.save(
            db, drafts[0], actor, RunSelection(version=drafts[0].version, rows=[{"key": key}])
        )
        assert [item.key for item in saved.items] == [key]
        held = next(c for c in await walk.candidates(db, drafts[1]) if c.key == key)
        assert held.issue == f"Reserved by payment run {drafts[0].id}."
