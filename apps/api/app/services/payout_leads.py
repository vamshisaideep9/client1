"""Lead and record references behind payouts, for the payout list and its row actions.

A commission payout covers one or more commissions (``commission_payout_items``
keeps the original membership even after a released claim). A fee-cashback
payout covers one cashback while it stays linked. Referral and contest payouts
have no lead.

Runs on the caller's request session, so RLS decides what is visible: a
commission, cashback, loan application or lead the caller cannot read adds
nothing. The reference never widens the caller's reach.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import case, func, literal, select, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.lead_reference import format_lead_ref
from app.core.record_reference import (
    LOAN_APPLICATION_REF_PREFIX,
    PROPERTY_DEAL_REF_PREFIX,
    format_record_ref,
)
from app.models.commission import Commission, CommissionPayoutItem
from app.models.fee_cashback import FeeCashback
from app.models.lead import Lead
from app.models.loan import LoanApplication
from app.models.property_deal import PropertyDeal


async def payout_lead_refs(db: AsyncSession, payout_ids: Sequence[UUID]) -> dict[UUID, list[str]]:
    """``{payout_id: ["LD-00000007", ...]}`` in reference order, without repeats."""
    if not payout_ids:
        return {}
    ids = list(payout_ids)
    covered = (
        select(CommissionPayoutItem.payout_uuid.label("payout_uuid"), Lead.lead_number)
        .join(Commission, Commission.id == CommissionPayoutItem.commission_uuid)
        .join(Lead, Lead.id == Commission.lead_uuid)
        .where(CommissionPayoutItem.payout_uuid.in_(ids))
    )
    linked = (
        select(Commission.payout_uuid.label("payout_uuid"), Lead.lead_number)
        .join(Lead, Lead.id == Commission.lead_uuid)
        .where(Commission.payout_uuid.in_(ids))
    )
    cashbacks = (
        select(FeeCashback.payout_uuid.label("payout_uuid"), Lead.lead_number)
        .join(LoanApplication, LoanApplication.id == FeeCashback.loan_application_uuid)
        .join(Lead, Lead.id == LoanApplication.lead_uuid)
        .where(FeeCashback.payout_uuid.in_(ids))
    )
    rows = (await db.execute(union(covered, linked, cashbacks))).all()
    numbers: dict[UUID, set[int]] = {}
    for payout_id, lead_number in rows:
        numbers.setdefault(payout_id, set()).add(lead_number)
    return {
        payout_id: [format_lead_ref(number) for number in sorted(found)]
        for payout_id, found in numbers.items()
    }


async def payout_record_refs(db: AsyncSession, payout_ids: Sequence[UUID]) -> dict[UUID, list[str]]:
    """``{payout_id: ["LN-00000004", "RE-00000002", ...]}``: the loan
    applications and property deals behind the same commissions and fee
    cashbacks as ``payout_lead_refs``, on the same RLS terms, sorted and
    without repeats. A record the caller cannot read adds nothing."""
    if not payout_ids:
        return {}
    ids = list(payout_ids)
    prefix = case(
        (Commission.loan_application_uuid.is_not(None), literal(LOAN_APPLICATION_REF_PREFIX)),
        else_=literal(PROPERTY_DEAL_REF_PREFIX),
    ).label("prefix")
    number = func.coalesce(LoanApplication.application_number, PropertyDeal.deal_number).label(
        "number"
    )

    def _commission_records(payout_column, *joins):  # noqa: ANN001, ANN202
        stmt = select(payout_column.label("payout_uuid"), prefix, number).select_from(Commission)
        for target, condition in joins:
            stmt = stmt.join(target, condition)
        return (
            stmt.outerjoin(LoanApplication, LoanApplication.id == Commission.loan_application_uuid)
            .outerjoin(PropertyDeal, PropertyDeal.id == Commission.property_deal_uuid)
            .where(payout_column.in_(ids))
        )

    covered = _commission_records(
        CommissionPayoutItem.payout_uuid,
        (CommissionPayoutItem, CommissionPayoutItem.commission_uuid == Commission.id),
    )
    linked = _commission_records(Commission.payout_uuid)
    cashbacks = (
        select(
            FeeCashback.payout_uuid.label("payout_uuid"),
            literal(LOAN_APPLICATION_REF_PREFIX).label("prefix"),
            LoanApplication.application_number.label("number"),
        )
        .join(LoanApplication, LoanApplication.id == FeeCashback.loan_application_uuid)
        .where(FeeCashback.payout_uuid.in_(ids))
    )
    rows = (await db.execute(union(covered, linked, cashbacks))).all()
    found: dict[UUID, set[tuple[str, int]]] = {}
    for payout_id, ref_prefix, ref_number in rows:
        if ref_number is not None:
            found.setdefault(payout_id, set()).add((ref_prefix, ref_number))
    return {
        payout_id: [format_record_ref(p, n) for p, n in sorted(records)]
        for payout_id, records in found.items()
    }
