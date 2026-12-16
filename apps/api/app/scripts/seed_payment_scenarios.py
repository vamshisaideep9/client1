"""Insert a repeatable payment training dataset in development mock mode.

The fixtures (people, attendance, runs and approved transfers) are written in
one transaction. Approved bank transfers are then left in flight under
synthetic ``pout_training_`` gateway ids, which a real RazorpayX payout id
never matches. After that commit, each case's outcome (settled, failed,
reversed, retried) is applied as the matching RazorpayX webhook event through
``payments.settle_from_webhook``, so ledger rows settle exactly as in live
mode. The queued case stays in flight. Refused outside development and
whenever provider credentials or live release are configured.
"""

import argparse
import asyncio
import json
from datetime import UTC, datetime

from sqlalchemy import func, select, text

from app.core.config import settings
from app.core.deps import CurrentUser
from app.db import session as database
from app.models.attendance import ATTENDANCE_POLICY_LOCK
from app.models.contest import Contest, ContestResult
from app.models.payment_run import PaymentRun, PaymentRunItem
from app.models.payout import Payout, PayoutStatus
from app.models.profile import StaffProfile
from app.models.referral import Referral
from app.models.user import User
from app.schemas.payment_runs import RunAction, RunSelection
from app.scripts.demo_catalog import demo_uuid
from app.scripts.payment_demo_roster import (
    LAST,
    LINES,
    MONTH,
    ROSTER,
    as_staff,
    attendance,
    destination,
    directory,
    fixture_id,
    restrict_hosted_accounts,
)
from app.services import payment_runs as runs
from app.services import payments
from app.services.payment_candidates import candidates
from app.services.payments import TRAINING_GATEWAY_PREFIX
from app.services.payroll_calculation import totals

CASES = {
    "settled": "paid",
    "failed": "failed",
    "zero": "zero_net",
    "reversed": "reversed",
    "retried": "paid",
    "queued": "initiated",
    "cheque": "approved",
}
BULK = (
    ("cashback", "loans", "draft"),
    ("commission", "real_estate", "submitted"),
    ("referral_bonus", "loans", "returned"),
    ("contest_reward", "loans", "submitted"),
)
# Synthetic gateway ids start with payments.TRAINING_GATEWAY_PREFIX, which no
# RazorpayX payout id can match and the reconcile and drift sweeps never query.
# The RazorpayX webhook events each in-flight training transfer receives. The
# retried transfer fails first and an independent Admin retries it.
OUTCOMES = {
    "settled": ("payout.processed",),
    "failed": ("payout.failed",),
    "reversed": ("payout.processed", "payout.reversed"),
    "retried": ("payout.failed", "payout.processed"),
}


def dev_only():
    if (
        settings.ENV != "development"
        or settings.FINANCE_RUNS_LIVE_RELEASE
        or settings.RAZORPAY_KEY_ID
        or settings.RAZORPAY_KEY_SECRET
    ):
        raise RuntimeError(
            "Payment training is development-only and requires empty provider credentials."
        )


def salary_runs():
    return [fixture_id(f"run:salary:{line}") for line in LINES]


def hand_off(payout):
    """Leave an approved transfer in flight, as a RazorpayX hand-off does before its webhook."""
    payout.gateway_payout_id = TRAINING_GATEWAY_PREFIX + payout.id.hex[:14]
    payout.gateway_status = "queued"
    payout.status = PayoutStatus.INITIATED


async def start(db, category, line, maker, *, supplemental=False):
    run = PaymentRun(
        id=fixture_id(f"run:{category}:{line}" + (":supplemental" if supplemental else "")),
        supplemental=supplemental,
        category=category,
        business_line=line,
        month=MONTH,
        owner_id=maker.id,
        state="draft",
        attendance_revision=1 if category == "salary" else None,
    )
    runs.event(run, maker.id, "Claimed", "Synthetic payment training")
    db.add(run)
    await db.flush()
    return run


async def prepare(db, run, owner, rows):
    return await runs.save(db, run, owner, RunSelection(version=run.version, rows=rows))


async def action(db, run, actor, verb, **kwargs):
    return await runs.change(db, run, actor, verb, RunAction(version=run.version, **kwargs))


async def award(db, creator, checker, recipient, *, staff=False):
    now = datetime.now(UTC)
    key = "staff" if staff else "agent"
    contest = Contest(
        id=fixture_id("contest:" + key),
        title=f"Demo {key} payment award",
        business_line="loans",
        audience="employee" if staff else "agent",
        metric="cases",
        criteria={"version": 1, "loans": {"counted_stage": "disbursed", "count_at_least": 1}},
        win_mode="threshold",
        prize_paise=50000,
        starts_on=MONTH,
        ends_on=LAST,
        status="finalized",
        created_by_uuid=creator.id,
        checker_uuid=checker.id,
        reviewed_at=now,
        finalized_by_uuid=checker.id,
        finalized_at=now,
    )
    db.add(contest)
    await db.flush()
    result = ContestResult(
        id=fixture_id("award:" + key),
        contest_uuid=contest.id,
        business_line="loans",
        kind="individual",
        staff_profile_uuid=recipient.staff_profile_uuid if staff else None,
        agent_profile_uuid=None if staff else recipient.agent_profile_uuid,
        recipient_user_uuid=recipient.id,
        qualified=True,
        won=True,
        metric_value=1,
        prize_paise=50000,
        payment_status="unpaid",
    )
    db.add(result)
    await db.flush()
    return result


async def payroll(db, people, admin, checker):
    for line in LINES:
        run = await start(db, "salary", line, people["maker"])
        await action(
            db, run, admin, "handoff", owner_id=people["backup"].id, reason="Demo shift handoff"
        )
        options = {c.recipient_id: c for c in await candidates(db, run)}
        rows = []
        for key, _name, role, department in ROSTER:
            if department != line:
                continue
            candidate = options[people[key].id]
            if key == "blocked":
                if not candidate.issue:
                    raise RuntimeError("The unverified demo beneficiary should be blocked.")
                continue
            incentives = {"performance_bonus": 20000}
            if role == "employee":
                incentives["petrol_allowance"] = 15000
            standard = dict(candidate.standard_deductions)
            *_, net = totals(
                candidate.fixed,
                candidate.earned_awards,
                incentives,
                standard,
                candidate.standard_tds_bps,
            )
            rows.append(
                {
                    "key": candidate.key,
                    "incentives": incentives,
                    "deductions": {
                        **standard,
                        "Accountant deduction": net if key == "zero" else 10000,
                    },
                    "reason": "Approved training adjustment",
                }
            )
        await prepare(db, run, people["backup"], rows)
        await action(db, run, people["backup"], "submit")
        await action(db, run, checker, "approve")
        # Hand every bank transfer to the gateway before commit, so the scheduled
        # dispatcher never settles a training transfer itself. The cheque is
        # manual and the zero-net payslip has no transfer.
        for key, wanted in CASES.items():
            if people[key].id not in options or wanted == "zero_net" or key == "cheque":
                continue
            item = await db.scalar(
                select(PaymentRunItem).where(
                    PaymentRunItem.run_id == run.id, PaymentRunItem.user_id == people[key].id
                )
            )
            hand_off(await db.get(Payout, item.payout_id))
        await db.flush()


def next_step(key, payout):
    """The webhook event (or the retry) that moves a training transfer toward its case."""
    first, *later = OUTCOMES[key]
    # payment_runs.retry keys the replacement transfer "rty-<failed payout id>".
    retried = payout.idempotency_key.startswith("rty-")
    if payout.status == PayoutStatus.INITIATED:
        return later[0] if retried else first
    if payout.status == PayoutStatus.FAILED and key == "retried" and not retried:
        return "retry"
    if payout.status == PayoutStatus.PAID and key == "reversed":
        return later[0]
    return None


async def retry_transfer(run_id, payout_id):
    async with database.AsyncSessionLocal() as db, db.begin():
        checker = as_staff(
            await db.get(User, demo_uuid("user:admin_checker")),
            await db.get(StaffProfile, demo_uuid("staff:admin_checker")),
        )
        run = await db.get(PaymentRun, run_id, with_for_update=True)
        item = await db.scalar(select(PaymentRunItem).where(PaymentRunItem.payout_id == payout_id))
        if item is None:
            return  # a concurrent pass already retried it under the run lock
        # The retry points the same item at a newly approved transfer.
        await runs.retry(db, run, checker, payout_id, run.version)
        hand_off(await db.get(Payout, item.payout_id))


async def gateway_outcomes():
    """Deliver each training transfer's RazorpayX events through the webhook path.

    Runs after the fixtures commit, because settle_from_webhook settles on its
    own session. Each step first reads the transfer's current state, so a rerun
    completes an interrupted pass and otherwise changes nothing.
    """
    for key in OUTCOMES:
        for _attempt in range(len(OUTCOMES[key]) + 2):
            async with database.AsyncSessionLocal() as db:
                item = await db.scalar(
                    select(PaymentRunItem).where(
                        PaymentRunItem.run_id.in_(salary_runs()),
                        PaymentRunItem.user_id == fixture_id("user:" + key),
                    )
                )
                payout = await db.get(Payout, item.payout_id)
            step = next_step(key, payout)
            if step is None:
                break
            if step == "retry":
                await retry_transfer(item.run_id, payout.id)
                continue
            if not payout.gateway_payout_id.startswith(TRAINING_GATEWAY_PREFIX):
                raise RuntimeError("A training transfer is not on a synthetic gateway id.")
            await payments.settle_from_webhook(
                event=step, gateway_payout_id=payout.gateway_payout_id
            )
        else:
            raise RuntimeError(f"The {key} training transfer did not reach its outcome.")


async def bulk_sources(db, people, admin):
    """Give the training queue its own earnings even if prior demo payments were settled."""
    from app.models.commission import Commission
    from app.models.fee_cashback import FeeCashback
    from app.models.lead import Lead
    from app.models.loan import LoanApplication
    from app.models.property_deal import PropertyDeal

    loan_example = await db.get(LoanApplication, demo_uuid("loan-application:active"))
    deal_example = await db.get(PropertyDeal, demo_uuid("property-deal:active"))
    if not loan_example or not deal_example:
        raise RuntimeError(
            "Install the standard demo loan and property deal before payment training."
        )
    for line, subject in (("loans", loan_example), ("real_estate", deal_example)):
        agent = people["agent_" + line]
        lead = Lead(
            id=fixture_id("lead:" + line),
            name="Demo payment training",
            mobile="+919000008590" if line == "loans" else "+919000008591",
            business_line=line,
            status="closed",
            client_profile_uuid=subject.client_profile_uuid,
            origin="agent",
            origin_agent_profile_uuid=agent.agent_profile_uuid,
        )
        db.add(lead)
        await db.flush()
        if line == "loans":
            loan = LoanApplication(
                id=fixture_id("loan"),
                lead_uuid=lead.id,
                client_profile_uuid=subject.client_profile_uuid,
                business_line=line,
                loan_type_id=loan_example.loan_type_id,
                amount_requested=100000,
                amount_sanctioned=100000,
                processing_fee=2500,
                fee_outcome="cashback",
                status="closed",
                closed_at=datetime.now(UTC),
                opened_at=datetime.now(UTC),
            )
            db.add(loan)
            await db.flush()
            db.add(
                FeeCashback(
                    id=fixture_id("cashback"),
                    loan_application_uuid=loan.id,
                    client_profile_uuid=loan.client_profile_uuid,
                    recipient_auth_user_uuid=people["client"].id,
                    business_line=line,
                    processing_fee_paise=250000,
                    amount_paise=250000,
                    status="pending",
                    entered_by_uuid=admin.id,
                    notes="Payment training",
                )
            )
        else:
            deal = PropertyDeal(
                id=fixture_id("deal"),
                lead_uuid=lead.id,
                client_profile_uuid=subject.client_profile_uuid,
                property_id=deal_example.property_id,
                business_line=line,
                price_quoted=8000000,
                status="closed",
                opened_at=datetime.now(UTC),
                closed_at=datetime.now(UTC),
            )
            db.add(deal)
            await db.flush()
            db.add(
                Commission(
                    id=fixture_id("commission"),
                    agent_auth_user_uuid=agent.id,
                    agent_profile_uuid=agent.agent_profile_uuid,
                    business_line=line,
                    lead_uuid=lead.id,
                    property_deal_uuid=deal.id,
                    agreed_amount_paise=150000,
                    status="pending",
                    entered_by_uuid=admin.id,
                    notes="Payment training",
                )
            )
    await db.flush()


async def seed(db):
    from app.models.profile import AgentProfile, ClientProfile

    for key in ("admin", "admin_checker", "client", "agent_loans", "agent_real_estate"):
        if not await db.get(User, demo_uuid("user:" + key)):
            raise RuntimeError("Install the standard synthetic demo roster first.")
    admin, checker = [
        as_staff(
            await db.get(User, demo_uuid("user:" + key)),
            await db.get(StaffProfile, demo_uuid("staff:" + key)),
        )
        for key in ("admin", "admin_checker")
    ]
    people = await directory(db)
    await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ATTENDANCE_POLICY_LOCK})
    await attendance(db, people, checker)
    for key, line in (
        ("client", "loans"),
        ("agent_loans", "loans"),
        ("agent_real_estate", "real_estate"),
    ):
        uid = demo_uuid("user:" + key)
        model = ClientProfile if key == "client" else AgentProfile
        profile = await db.scalar(
            select(model).where(model.auth_user_uuid == uid, model.business_line == line)
        )
        params = {"client_profile_uuid" if key == "client" else "agent_profile_uuid": profile.id}
        person = CurrentUser(
            id=uid,
            role="client" if key == "client" else "agent",
            mobile="",
            jti="dev-training",
            exp=0,
            business_line=line,
            **params,
        )
        people[key] = person
        await destination(db, person, checker, line)
    await bulk_sources(db, people, admin)
    agent_award = await award(db, admin, checker, people["agent_loans"])
    await award(db, admin, checker, people["settled"], staff=True)
    # Keep existing sample earnings in review so the operator can choose when to release them.
    referral = Referral(
        id=fixture_id("referral"),
        referrer_auth_user_uuid=people["client"].id,
        referred_mobile="+919000008599",
        business_line="loans",
        conversion_status="accrued",
        bonus_amount_paise=30000,
        accrual_reason="accrued",
        converted_at=datetime.now(UTC),
    )
    db.add(referral)
    await db.flush()
    await payroll(db, people, admin, checker)
    sources = {
        "cashback": fixture_id("cashback"),
        "commission": fixture_id("commission"),
        "referral_bonus": referral.id,
        "contest_reward": agent_award.id,
    }
    for cat, line, state in BULK:
        run = await start(db, cat, line, people["maker"])
        key = f"{cat}:{sources[cat]}"
        candidate = next(
            (row for row in await candidates(db, run) if row.key == key and not row.issue), None
        )
        if candidate:
            await prepare(db, run, people["maker"], [{"key": key}])
            if state != "draft":
                await action(db, run, people["maker"], "submit")
            if state == "returned":
                await action(db, run, checker, "return", reason="Demo review requests a correction")
        else:
            runs.event(
                run,
                people["maker"].id,
                "Source unavailable",
                "An existing demo earning was already processed or reserved.",
            )
    await db.flush()


def training_runs():
    return salary_runs() + [fixture_id(f"run:{cat}:{line}") for cat, line, _ in BULK]


async def report():
    ids = training_runs()
    async with database.AsyncSessionLocal() as db:
        extra = await db.get(PaymentRun, fixture_id("run:salary:loans:supplemental"))
        batches = (await db.scalars(select(PaymentRun).where(PaymentRun.id.in_(ids)))).all()
        items = (
            await db.execute(
                select(PaymentRunItem, Payout.status)
                .outerjoin(Payout, Payout.id == PaymentRunItem.payout_id)
                .where(PaymentRunItem.run_id.in_(ids))
            )
        ).all()
        return {
            "period": MONTH.isoformat(),
            "supplemental": extra.state,
            "runs": {f"{r.business_line}/{r.category}": r.state for r in batches},
            "salary": {
                key: next(
                    (s or "zero_net" for i, s in items if i.user_id == fixture_id("user:" + key)),
                    None,
                )
                for key in CASES
            },
            "items": len(items),
        }


async def scenarios(*, verify_only=False):
    dev_only()
    ids = training_runs()
    async with database.AsyncSessionLocal() as db, db.begin():
        await runs.transaction_lock(db, "payment-training-v1")
        count = await db.scalar(
            select(func.count()).select_from(PaymentRun).where(PaymentRun.id.in_(ids))
        )
        if not count and not verify_only:
            await seed(db)
        elif count != len(ids):
            raise RuntimeError(
                "Training fixtures are missing or incomplete; no existing records were changed."
            )
        extra = await db.get(PaymentRun, fixture_id("run:salary:loans:supplemental"))
        if not extra:
            if verify_only:
                raise RuntimeError("Missing supplemental training run.")
            maker = as_staff(
                await db.get(User, fixture_id("user:maker")),
                await db.get(StaffProfile, fixture_id("staff:maker")),
            )
            extra = await start(db, "salary", "loans", maker, supplemental=True)
            original = next(
                c
                for c in await candidates(db, extra)
                if c.recipient_id == fixture_id("user:settled")
            )
            if not original.corrects_payslip:
                raise RuntimeError("Expected the original training payslip.")
            await prepare(
                db,
                extra,
                maker,
                [
                    {
                        "key": original.key,
                        "incentives": {"Arrears": 25000},
                        "reason": "Correction to the approved training payslip",
                    }
                ],
            )
            await action(db, extra, maker, "submit")
        if not count:
            # Historical actors support a full rehearsal inside this transaction.
            # Only existing authorized Finance staff operate the hosted queue after commit.
            await restrict_hosted_accounts(db)
            await db.flush()
    if not verify_only:
        await gateway_outcomes()
    return await report()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    print(json.dumps(asyncio.run(scenarios(verify_only=parser.parse_args().verify_only)), indent=2))
