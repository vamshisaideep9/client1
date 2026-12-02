"""One TDS rule for Agent and Client payouts (CS-034).

Every Agent or Client payout (commission, cashback, referral bonus, Agent contest
prize) pays the net amount: gross − round-half-up(gross × rate). The rate is the
recipient's department override if set, otherwise the department's default for
the category, otherwise zero. Rates are user-entered; no statutory thresholds
are encoded. Salary TDS is part of payroll (CS-031) and never passes here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.models.audit_log import AuditAction
from app.models.profile import AgentProfile, ClientProfile
from app.models.tds import TdsOverride, TdsRate
from app.models.user import User
from app.services.audit_log import record
from app.services.payroll_calculation import TDS_KEY, tds_amount

CATEGORIES = ("commission", "cashback", "referral_bonus", "contest_reward")
__all__ = ["CATEGORIES", "TDS_KEY", "Withholding", "category_of", "split", "withhold"]


@dataclass(frozen=True)
class Withholding:
    gross: int
    bps: int
    tds: int

    @property
    def net(self) -> int:
        return self.gross - self.tds


def split(gross: int, bps: int) -> Withholding:
    return Withholding(gross=gross, bps=bps, tds=tds_amount(gross, bps))


def category_of(payout_type) -> str | None:
    value = str(getattr(payout_type, "value", payout_type))
    return value if value in CATEGORIES else None


async def rate_for(db, user_id: UUID, line: str, category: str) -> int:
    override = await db.get(TdsOverride, (user_id, line))
    if override is not None:
        return override.rate_bps
    rate = await db.get(TdsRate, (line, category))
    return rate.rate_bps if rate is not None else 0


async def withhold(db, user_id: UUID, line: str, payout_type, gross: int) -> Withholding | None:
    """The split for an Agent or Client payout category; None for any other payout."""
    category = category_of(payout_type)
    if category is None:
        return None
    return split(gross, await rate_for(db, user_id, line, category))


async def settings_for(db, line: str):
    rates = {
        row.category: row.rate_bps
        for row in await db.scalars(select(TdsRate).where(TdsRate.business_line == line))
    }
    overrides = (
        await db.execute(
            select(TdsOverride, User.first_name, User.last_name)
            .join(User, User.id == TdsOverride.user_id)
            .where(TdsOverride.business_line == line)
            .order_by(User.first_name, User.last_name)
        )
    ).all()
    return (
        {category: rates.get(category, 0) for category in CATEGORIES},
        [
            (row, " ".join(part for part in (first, last) if part).strip())
            for row, first, last in overrides
        ],
    )


async def set_rate(db, actor, line: str, category: str, rate_bps: int) -> None:
    row = await db.get(TdsRate, (line, category), with_for_update=True)
    before = row.rate_bps if row else 0
    if row is None:
        db.add(
            TdsRate(business_line=line, category=category, rate_bps=rate_bps, updated_by=actor.id)
        )
    else:
        row.rate_bps, row.updated_by, row.updated_at = rate_bps, actor.id, datetime.now(UTC)
    await record(
        db,
        action=AuditAction.TDS_RATE_UPDATED,
        entity_type="tds_rate",
        entity_uuid=None,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=line,
        detail={"category": category, "before_bps": before, "after_bps": rate_bps},
    )


async def set_override(
    db, actor, line: str, user_id: UUID, rate_bps: int | None, note: str
) -> None:
    if user_id == actor.id:
        raise HTTPException(403, "Someone else must set your TDS rate.")
    eligible = await db.scalar(
        select(User.id).where(
            User.id == user_id,
            (
                select(AgentProfile.id)
                .where(AgentProfile.auth_user_uuid == user_id, AgentProfile.business_line == line)
                .exists()
            )
            | (
                select(ClientProfile.id)
                .where(ClientProfile.auth_user_uuid == user_id, ClientProfile.business_line == line)
                .exists()
            ),
        )
    )
    if not eligible:
        raise HTTPException(404, "Choose an Agent or Client in this department.")
    row = await db.get(TdsOverride, (user_id, line), with_for_update=True)
    before = row.rate_bps if row else None
    if rate_bps is None:
        if row is not None:
            await db.delete(row)
    elif row is None:
        db.add(
            TdsOverride(
                user_id=user_id,
                business_line=line,
                rate_bps=rate_bps,
                note=note,
                updated_by=actor.id,
            )
        )
    else:
        row.rate_bps, row.note = rate_bps, note
        row.updated_by, row.updated_at = actor.id, datetime.now(UTC)
    await record(
        db,
        action=AuditAction.TDS_RATE_UPDATED,
        entity_type="tds_override",
        entity_uuid=user_id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=line,
        detail={"before_bps": before, "after_bps": rate_bps},
    )
