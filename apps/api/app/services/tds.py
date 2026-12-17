"""One TDS and GST rule for Agent and Client payouts (CS-034, round 4 slice 10).

Every Agent or Client payout (commission, cashback, referral bonus, Agent contest
prize) pays the net amount: gross − TDS − GST, each round-half-up(gross × rate).
The TDS rate is the recipient's department override if set, otherwise the
department's default for the category, otherwise zero. The GST rate is the
recipient's own department rate, otherwise zero. Rates are user-entered; no
statutory thresholds are encoded. Both amounts are recorded on the payout when
it is authorized and never recomputed. Salary TDS and GST are part of payroll
(CS-031) and never pass here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.models.audit_log import AuditAction
from app.models.profile import AgentProfile, ClientProfile
from app.models.tds import PersonGstRate, TdsOverride, TdsRate
from app.models.user import User
from app.services.audit_log import record
from app.services.payroll_calculation import GST_KEY, TDS_KEY, rate_amount, tds_amount

CATEGORIES = ("commission", "cashback", "referral_bonus", "contest_reward")
__all__ = [
    "CATEGORIES",
    "GST_KEY",
    "TDS_KEY",
    "Withholding",
    "category_of",
    "split",
    "withhold",
]


@dataclass(frozen=True)
class Withholding:
    gross: int
    bps: int
    tds: int
    gst_bps: int = 0
    gst: int = 0

    @property
    def net(self) -> int:
        return self.gross - self.tds - self.gst

    @property
    def deductions(self) -> dict[str, int]:
        """The non-zero TDS and GST amounts, keyed like payroll deductions."""
        return {key: value for key, value in ((TDS_KEY, self.tds), (GST_KEY, self.gst)) if value}


def split(gross: int, bps: int, gst_bps: int = 0) -> Withholding:
    """TDS and GST on the same gross, each rounded half up in paise."""
    return Withholding(
        gross=gross,
        bps=bps,
        tds=tds_amount(gross, bps),
        gst_bps=gst_bps,
        gst=rate_amount(gross, gst_bps),
    )


def category_of(payout_type) -> str | None:
    value = str(getattr(payout_type, "value", payout_type))
    return value if value in CATEGORIES else None


async def rate_for(db, user_id: UUID, line: str, category: str) -> int:
    override = await db.get(TdsOverride, (user_id, line))
    if override is not None:
        return override.rate_bps
    rate = await db.get(TdsRate, (line, category))
    return rate.rate_bps if rate is not None else 0


async def gst_rate_for(db, user_id: UUID, line: str) -> int:
    row = await db.get(PersonGstRate, (user_id, line))
    return row.rate_bps if row is not None else 0


async def withhold(db, user_id: UUID, line: str, payout_type, gross: int) -> Withholding | None:
    """The split for an Agent or Client payout category; None for any other payout."""
    category = category_of(payout_type)
    if category is None:
        return None
    return split(
        gross,
        await rate_for(db, user_id, line, category),
        await gst_rate_for(db, user_id, line),
    )


async def _named(db, model, line: str):
    rows = (
        await db.execute(
            select(model, User.first_name, User.last_name)
            .join(User, User.id == model.user_id)
            .where(model.business_line == line)
            .order_by(User.first_name, User.last_name)
        )
    ).all()
    return [
        (row, " ".join(part for part in (first, last) if part).strip()) for row, first, last in rows
    ]


async def settings_for(db, line: str):
    rates = {
        row.category: row.rate_bps
        for row in await db.scalars(select(TdsRate).where(TdsRate.business_line == line))
    }
    return (
        {category: rates.get(category, 0) for category in CATEGORIES},
        await _named(db, TdsOverride, line),
    )


async def gst_settings_for(db, line: str):
    """Everyone in the department with a GST rate, by name."""
    return await _named(db, PersonGstRate, line)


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


async def _require_recipient(db, actor, line: str, user_id: UUID, what: str) -> None:
    """Only an Agent or Client of the department, and never the editor themselves."""
    if user_id == actor.id:
        raise HTTPException(403, f"Someone else must set your {what} rate.")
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


async def _set_person_rate(db, actor, model, line: str, user_id: UUID, rate_bps, note: str):
    """Insert, change or (rate None) remove a person's row; return the previous rate."""
    row = await db.get(model, (user_id, line), with_for_update=True)
    before = row.rate_bps if row else None
    if rate_bps is None:
        if row is not None:
            await db.delete(row)
    elif row is None:
        db.add(
            model(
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
    return before


async def set_override(
    db, actor, line: str, user_id: UUID, rate_bps: int | None, note: str
) -> None:
    await _require_recipient(db, actor, line, user_id, "TDS")
    before = await _set_person_rate(db, actor, TdsOverride, line, user_id, rate_bps, note)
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


async def set_gst(db, actor, line: str, user_id: UUID, rate_bps: int | None, note: str) -> None:
    """Set or remove a person's GST rate. Only later authorizations use it."""
    await _require_recipient(db, actor, line, user_id, "GST")
    before = await _set_person_rate(db, actor, PersonGstRate, line, user_id, rate_bps, note)
    await record(
        db,
        action=AuditAction.GST_RATE_UPDATED,
        entity_type="gst_rate",
        entity_uuid=user_id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=line,
        detail={"before_bps": before, "after_bps": rate_bps},
    )
