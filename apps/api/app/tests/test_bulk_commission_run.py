from datetime import date
from uuid import UUID, uuid4

import pytest

from app.core.config import settings
from app.core.deps import CurrentUser
from app.db import session as database
from app.jobs.dispatch_payment_runs import dispatch_payment_runs
from app.models.commission import Commission
from app.models.profile import StaffRole
from app.schemas.payment_runs import BeneficiaryInput, RunAction, RunPeriod, RunSelection
from app.services import payment_runs as runs
from app.services import payment_setup, payments
from app.services.payment_candidates import candidates
from app.services.payment_reservations import reserved
from app.tests.test_commission_payout_api import _seed_agent, _seed_commission
from app.tests.test_payment_runs import actor


@pytest.mark.asyncio
async def test_bulk_commission_preserves_source_and_reconciles_each_transfer(monkeypatch):
    monkeypatch.setattr(settings, "PAYOUT_GATEWAY_SIMULATOR", True)
    manager, checker = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    uid, profile = await _seed_agent()
    recipient = CurrentUser(
        id=UUID(uid),
        role="agent",
        agent_profile_uuid=UUID(profile),
        business_line="loans",
        mobile="",
        jti="demo",
        exp=0,
    )
    source_ids = [
        await _seed_commission(
            agent_auth_user_uuid=uid,
            agent_profile_uuid=profile,
            business_line="loans",
            entered_by_uuid=str(manager.id),
            amount_paise=amount,
        )
        for amount in (40000, 60000)
    ]
    instruction = BeneficiaryInput.model_validate(
        {"method": "vpa", "destination": {"vpa": "commission@demo"}}
    )
    async with database.AsyncSessionLocal() as db, db.begin():
        await payment_setup.save_destination(db, recipient, "loans", instruction)
        dest = (await payment_setup.beneficiaries(db, "loans", recipient.id))[0]
        await payment_setup.verify_destination(
            db, checker, "loans", recipient.id, dest.version, instruction
        )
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
        selected = [
            c for c in await candidates(db, run) if c.key in {f"commission:{x}" for x in source_ids}
        ]
        assert sorted(c.amount_paise for c in selected) == [40000, 60000]
        saved = await runs.save(
            db,
            run,
            manager,
            RunSelection(version=run.version, rows=[{"key": c.key} for c in selected]),
        )
        assert saved.run.total_paise == 100000 and await reserved(db, selected[0].key)
        await runs.change(db, run, manager, "submit", RunAction(version=run.version))
        paid = await runs.change(db, run, checker, "approve", RunAction(version=run.version))
    await dispatch_payment_runs()
    ids = {row.key: row.payout_id for row in paid.items}
    for source, outcome in zip(source_ids, ("payout.processed", "payout.failed"), strict=True):
        await payments.simulate_gateway_event(
            payout_id=ids[f"commission:{source}"], event=outcome, actor_user_uuid=checker.id
        )
    async with database.AsyncSessionLocal() as db:
        first, second = [await db.get(Commission, UUID(s)) for s in source_ids]
        assert first.status == "paid" and second.status == "pending"
        detail = await runs.detail(db, await runs.locked(db, start.run.id, checker), checker)
        assert sum(i.retryable for i in detail.items) == 1
