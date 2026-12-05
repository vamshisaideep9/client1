"""A stand-in RazorpayX gateway for payment-run tests.

In mock mode the dispatcher settles a payout to PAID as soon as it hands it
off. A test that needs a transfer in flight, failed or reversed installs
``hold_at_gateway``: the dispatcher's hand-off then claims the payout exactly
as ``payments.initiate_payout`` does (APPROVED to INITIATED) and leaves it under
a synthetic ``pout_test_`` id, the state a live transfer is in until RazorpayX
calls the webhook. ``deliver`` then applies a RazorpayX event through
``payments.settle_from_webhook``, the path a verified webhook takes, so ledger
rows and source links settle as they would in production.
"""

from uuid import UUID

import pytest
from sqlalchemy import select, update

from app.db import session as database
from app.jobs import dispatch_payment_runs as dispatch_job
from app.models.payout import Payout, PayoutProvider, PayoutStatus
from app.services import payments

TEST_GATEWAY_PREFIX = "pout_test_"


async def _hand_off(payout_id: UUID) -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            update(Payout)
            .where(
                Payout.id == payout_id,
                Payout.status == PayoutStatus.APPROVED,
                Payout.provider == PayoutProvider.RAZORPAYX,
            )
            .values(
                status=PayoutStatus.INITIATED,
                gateway_payout_id=TEST_GATEWAY_PREFIX + payout_id.hex[:14],
                gateway_status="queued",
            )
        )


def hold_at_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make dispatched payouts wait at the stand-in gateway instead of settling."""
    monkeypatch.setattr(dispatch_job, "initiate_payout", _hand_off)


async def deliver(payout_id: UUID, event: str) -> None:
    """Deliver one RazorpayX webhook event for a payout held at the gateway."""
    async with database.AsyncSessionLocal() as db:
        gateway_payout_id = await db.scalar(
            select(Payout.gateway_payout_id).where(Payout.id == payout_id)
        )
    assert gateway_payout_id and gateway_payout_id.startswith(TEST_GATEWAY_PREFIX)
    await payments.settle_from_webhook(event=event, gateway_payout_id=gateway_payout_id)
