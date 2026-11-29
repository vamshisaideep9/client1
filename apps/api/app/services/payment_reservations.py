"""Coordinate the existing single-payment entry points with finance drafts."""

from uuid import UUID

from sqlalchemy import select, text

from app.models.payment_run import PaymentRunItem


async def reserved(db, key, *, own_item=None):
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": key})
    stmt = select(PaymentRunItem.id).where(
        PaymentRunItem.snapshot["earned_awards"].has_key(key[6:])
        if key.startswith("award:")
        else PaymentRunItem.source_key == key
    )
    if own_item is not None:
        stmt = stmt.where(PaymentRunItem.id != own_item)
    return (await db.scalar(stmt.limit(1))) is not None


def domain_key(idempotency_key):
    prefix, sep, raw = idempotency_key.partition("-")
    category = {
        "ref": "referral_bonus",
        "fcb": "cashback",
        "com": "commission",
        "ctr": "contest_reward",
    }.get(prefix)
    if category and sep:
        try:
            return f"{category}:{UUID(raw)}"
        except ValueError:
            return None
    return None
