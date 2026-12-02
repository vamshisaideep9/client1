"""TDS on Agent and Client payouts (CS-034): rates, overrides, net payouts and records."""

from datetime import date
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.deps import CurrentUser
from app.db import session as database
from app.jobs.dispatch_payment_runs import dispatch_payment_runs
from app.models.commission import CommissionPayoutItem
from app.models.payout import Payout, PayoutDestination, PayoutType
from app.models.profile import StaffRole
from app.models.tds import TdsOverride, TdsRate
from app.models.transaction import Transaction
from app.schemas.payment_runs import (
    BeneficiaryInput,
    RunAction,
    RunPeriod,
    RunSelection,
    TdsOverrideInput,
)
from app.services import payment_runs as runs
from app.services import payment_setup, payments, tds
from app.services.pay_documents import income_lines, personal_documents
from app.services.payment_candidates import candidates
from app.tests.test_commission_payout_api import _seed_agent, _seed_commission
from app.tests.test_payment_runs import actor


def test_split_rounds_half_up_and_pays_the_net():
    assert tds.split(100_000, 1_000) == tds.Withholding(gross=100_000, bps=1_000, tds=10_000)
    assert tds.split(12_345, 250).tds == 309 and tds.split(12_345, 250).net == 12_036
    assert tds.split(50_000, 0).net == 50_000
    assert tds.category_of(PayoutType.SALARY) is None
    with pytest.raises(ValidationError):
        TdsOverrideInput(rate_bps=500)  # a person's rate needs a reason


def test_legacy_payouts_read_as_gross_equal_to_net():
    legacy = SimpleNamespace(
        type="commission",
        amount_paise=40_000,
        gross_amount_paise=None,
        tds_paise=None,
        tds_bps=None,
    )
    lines = income_lines(legacy)
    assert lines["gross_paise"] == 40_000 and lines["deductions_paise"] == 0
    assert lines["deduction_lines"] == []
    assert income_lines(SimpleNamespace(type="salary")) == {}


async def agent(manager):
    uid, profile = await _seed_agent()
    who = CurrentUser(
        id=UUID(uid),
        role="agent",
        agent_profile_uuid=UUID(profile),
        business_line="loans",
        mobile="",
        jti="synthetic",
        exp=0,
    )
    source = await _seed_commission(
        agent_auth_user_uuid=uid,
        agent_profile_uuid=profile,
        business_line="loans",
        entered_by_uuid=str(manager.id),
        amount_paise=100_000,
    )
    return who, source


@pytest.mark.asyncio
async def test_rates_and_overrides_make_runs_and_single_payouts_pay_the_net(monkeypatch):
    monkeypatch.setattr(settings, "PAYOUT_GATEWAY_SIMULATOR", True)
    manager, checker = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    (first, first_source), (second, second_source) = await agent(manager), await agent(manager)
    async with database.AsyncSessionLocal() as db:
        previous = await db.get(TdsRate, ("loans", "commission"))
        previous = previous.rate_bps if previous else None
    try:
        async with database.AsyncSessionLocal() as db, db.begin():
            await tds.set_rate(db, manager, "loans", "commission", 1_000)
            await tds.set_override(db, manager, "loans", second.id, 500, "Lower-rate certificate")
        for who, target, code in ((manager, manager.id, 403), (manager, checker.id, 404)):
            with pytest.raises(HTTPException) as refused:
                async with database.AsyncSessionLocal() as db, db.begin():
                    await tds.set_override(db, who, "loans", target, 0, "Not allowed")
            assert refused.value.status_code == code

        instruction = BeneficiaryInput.model_validate(
            {"method": "vpa", "destination": {"vpa": "tds@demo"}}
        )
        for who in (first, second):
            async with database.AsyncSessionLocal() as db, db.begin():
                await payment_setup.save_destination(db, who, "loans", instruction)
                dest = (await payment_setup.beneficiaries(db, "loans", who.id))[0]
                await payment_setup.verify_destination(
                    db, checker, "loans", who.id, dest.version, instruction
                )
        async with database.AsyncSessionLocal() as db, db.begin():
            start = await runs.claim(
                db,
                manager,
                RunPeriod(
                    month=date(2200 + uuid4().int % 6000, 1, 1),
                    category="commission",
                    business_line="loans",
                ),
            )
            run = await runs.locked(db, start.run.id, manager, prepare=True)
            keys = {f"commission:{first_source}", f"commission:{second_source}"}
            found = {c.recipient_id: c for c in await candidates(db, run) if c.key in keys}
            assert (found[first.id].gross_paise, found[first.id].amount_paise) == (100_000, 90_000)
            assert found[first.id].deductions == {"tds": 10_000}
            assert (found[second.id].tds_bps, found[second.id].amount_paise) == (500, 95_000)
            saved = await runs.save(
                db, run, manager, RunSelection(version=run.version, rows=[{"key": k} for k in keys])
            )
            assert saved.run.total_paise == 185_000
            await runs.change(db, run, manager, "submit", RunAction(version=run.version))
            paid = await runs.change(db, run, checker, "approve", RunAction(version=run.version))
        payout_id = next(i.payout_id for i in paid.items if i.recipient_id == first.id)
        await dispatch_payment_runs()
        await payments.simulate_gateway_event(
            payout_id=payout_id, event="payout.processed", actor_user_uuid=checker.id
        )
        async with database.AsyncSessionLocal() as db:
            payout = await db.get(Payout, payout_id)
            assert (payout.amount_paise, payout.gross_amount_paise) == (90_000, 100_000)
            assert (payout.tds_paise, payout.tds_bps) == (10_000, 1_000)
            covered = await db.scalar(
                select(CommissionPayoutItem.amount_paise).where(
                    CommissionPayoutItem.payout_uuid == payout_id
                )
            )
            assert covered == 100_000  # the commission is settled in full
            ledger = await db.get(Transaction, payout.ledger_transaction_id)
            assert (ledger.amount_paise, ledger.gross_amount_paise, ledger.tds_paise) == (
                90_000,
                100_000,
                10_000,
            )
            (receipt,) = [d for d in await personal_documents(db, first) if d.kind == "receipt"]
        assert receipt.gross_paise == 100_000 and receipt.amount_paise == 90_000
        assert [(x.label, x.paid) for x in receipt.deduction_lines] == [("TDS (10%)", 10_000)]

        # A legacy single payout path withholds through the same helper.
        single = await payments.create_payout(
            recipient_user_uuid=first.id,
            payout_type=PayoutType.COMMISSION,
            business_line="loans",
            amount_paise=20_000,
            destination_type=PayoutDestination.VPA,
            destination={"vpa": "tds@demo"},
            idempotency_key=f"tds-{uuid4().hex[:20]}",
            maker_user_uuid=checker.id,
            actor_role="admin",
        )
        async with database.AsyncSessionLocal() as db:
            row = await db.get(Payout, single)
        assert (row.amount_paise, row.gross_amount_paise, row.tds_paise) == (18_000, 20_000, 2_000)
    finally:
        async with database.AsyncSessionLocal() as db, db.begin():
            await db.execute(
                delete(TdsOverride).where(TdsOverride.user_id.in_([first.id, second.id]))
            )
            current = await db.get(TdsRate, ("loans", "commission"))
            if previous is None and current is not None:
                await db.delete(current)
            elif current is not None:
                current.rate_bps = previous
