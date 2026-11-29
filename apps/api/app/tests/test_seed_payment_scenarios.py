import pytest
from sqlalchemy import select

from app.core.config import settings
from app.db import session as database
from app.models.payment_run import PaymentRun
from app.models.user import User
from app.scripts.demo_catalog import demo_uuid
from app.scripts.payment_demo_roster import fixture_id
from app.scripts.seed_demo import seed_demo
from app.scripts.seed_payment_scenarios import CASES, dev_only, scenarios


@pytest.mark.asyncio
async def test_training_seed_and_repeat_preserve_history(monkeypatch):
    monkeypatch.setattr(settings, "PAYOUT_GATEWAY_SIMULATOR", True)
    async with database.AsyncSessionLocal() as db:
        bootstrap = not await db.get(User, demo_uuid("user:admin"))
    if bootstrap:
        await seed_demo(include_media=False)
    first = await scenarios()
    assert len(first["runs"]) == 6 and first["salary"] == CASES
    assert first["supplemental"] == "submitted"
    async with database.AsyncSessionLocal() as db:
        row = await db.scalar(
            select(PaymentRun).where(PaymentRun.id == fixture_id("run:salary:loans"))
        )
        version = row.version
    assert await scenarios() == first
    assert await scenarios(verify_only=True) == first
    async with database.AsyncSessionLocal() as db:
        assert (await db.get(PaymentRun, fixture_id("run:salary:loans"))).version == version


def test_training_rejects_provider_keys(monkeypatch):
    monkeypatch.setattr(settings, "PAYOUT_GATEWAY_SIMULATOR", True)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "test-placeholder")
    with pytest.raises(RuntimeError, match="simulator"):
        dev_only()
