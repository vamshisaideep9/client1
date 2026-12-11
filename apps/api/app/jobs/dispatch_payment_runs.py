"""Resume dispatch after the approving transaction commits, including after restarts."""

from sqlalchemy import select, update

from app.db import session as database
from app.models.contest import ContestResult
from app.models.payment_run import PaymentRunItem
from app.models.payout import Payout, PayoutProvider, PayoutStatus
from app.services.payment_runs import provider_mode, release_enabled
from app.services.payments import initiate_payout


async def dispatch_payment_runs():
    if not release_enabled():
        return
    async with database.AsyncSessionLocal() as db:
        ids = (
            await db.scalars(
                select(Payout.id)
                .join(PaymentRunItem, PaymentRunItem.payout_id == Payout.id)
                .where(
                    PaymentRunItem.snapshot["provider_mode"].astext == provider_mode(),
                    Payout.status == PayoutStatus.APPROVED,
                    Payout.provider == PayoutProvider.RAZORPAYX,
                )
                .order_by(Payout.created_at, Payout.id)
                .limit(50)
            )
        ).all()
    # On bank settlement or reversal, synchronize staff awards linked to payroll.
    # Retain the reservation through failures so a manual prize cannot duplicate a retry.
    async with database.AsyncSessionLocal() as db, db.begin():
        for bank_state, old, new in (
            ("paid", "payout_pending", "paid"),
            ("reversed", "paid", "payout_pending"),
        ):
            matched = (
                select(PaymentRunItem.id)
                .join(Payout, Payout.id == PaymentRunItem.payout_id)
                .where(Payout.status == bank_state)
            )
            await db.execute(
                update(ContestResult)
                .where(
                    ContestResult.payroll_item_id.in_(matched), ContestResult.payment_status == old
                )
                .values(payment_status=new)
            )
    for payout_id in ids:
        await initiate_payout(payout_id)
