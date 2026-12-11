import pytest
from sqlalchemy import select

from app.core.config import settings
from app.db import session as database
from app.models.payment_run import PaymentRun, PaymentRunItem
from app.models.payout import Payout, PayoutProvider
from app.models.profile import StaffProfile, SubAdminAccessProfile
from app.models.user import User
from app.scripts.demo_catalog import demo_uuid
from app.scripts.payment_demo_roster import fixture_id, restrict_hosted_accounts
from app.scripts.seed_demo import seed_demo
from app.scripts.seed_payment_scenarios import (
    CASES,
    TRAINING_GATEWAY_PREFIX,
    dev_only,
    salary_runs,
    scenarios,
)


@pytest.mark.asyncio
async def test_training_seed_and_repeat_preserve_history(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")
    async with database.AsyncSessionLocal() as db:
        bootstrap = not await db.get(User, demo_uuid("user:admin"))
    if bootstrap:
        await seed_demo(include_media=False)
    first = await scenarios()
    assert len(first["runs"]) == 6 and first["salary"] == CASES
    assert first["supplemental"] == "submitted"
    async with database.AsyncSessionLocal() as db:
        transfers = {
            user_id: payout
            for user_id, payout in (
                await db.execute(
                    select(PaymentRunItem.user_id, Payout)
                    .join(Payout, Payout.id == PaymentRunItem.payout_id)
                    .where(
                        PaymentRunItem.run_id.in_(salary_runs()),
                        Payout.provider == PayoutProvider.RAZORPAYX,
                    )
                )
            ).all()
        }
        # Bank transfers settle through the webhook path on synthetic gateway ids.
        assert transfers and all(
            p.gateway_payout_id.startswith(TRAINING_GATEWAY_PREFIX) for p in transfers.values()
        )
        settled = transfers[fixture_id("user:settled")]
        reversed_ = transfers[fixture_id("user:reversed")]
        assert settled.ledger_transaction_id and settled.gateway_status == "processed"
        assert reversed_.reversal_transaction_id and reversed_.gateway_status == "reversed"
        assert transfers[fixture_id("user:failed")].gateway_status == "failed"
        assert transfers[fixture_id("user:retried")].idempotency_key.startswith("rty-")
        row = await db.scalar(
            select(PaymentRun).where(PaymentRun.id == fixture_id("run:salary:loans"))
        )
        version = row.version
    assert await scenarios() == first
    assert await scenarios(verify_only=True) == first
    # Exercise hosted provisioning inside a rollback-only session.
    monkeypatch.setattr(settings, "PUBLIC_WEB_ORIGIN", "https://training.example.test")
    async with database.AsyncSessionLocal() as db:
        await restrict_hosted_accounts(db)
        await db.flush()
        for key in ("maker", "backup"):
            staff = await db.get(StaffProfile, fixture_id("staff:" + key))
            access = await db.get(SubAdminAccessProfile, staff.id)
            account = await db.get(User, staff.auth_user_uuid)
            assert account.status == "suspended" and staff.status == "inactive"
            assert access.status == "pending" and not access.grants
        assert (await db.get(StaffProfile, fixture_id("staff:settled"))).status == "inactive"
    async with database.AsyncSessionLocal() as db:
        assert (await db.get(PaymentRun, fixture_id("run:salary:loans"))).version == version


def test_training_rejects_provider_keys(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "test-placeholder")
    with pytest.raises(RuntimeError, match="development-only"):
        dev_only()


def test_training_is_development_only(monkeypatch):
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")
    monkeypatch.setattr(settings, "FINANCE_RUNS_LIVE_RELEASE", False)
    monkeypatch.setattr(settings, "ENV", "development")
    dev_only()
    monkeypatch.setattr(settings, "ENV", "staging")
    with pytest.raises(RuntimeError, match="development-only"):
        dev_only()
