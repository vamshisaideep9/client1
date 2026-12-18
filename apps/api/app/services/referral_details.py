"""What a referrer may see of the lead behind one of their own referrals
(client feedback round 6, S13).

Attribution
-----------
A referral covers one lead and at most one loan application or property deal:

- converted: exactly the record ``referrals.record_conversion`` stored in
  ``converted_ref_type`` / ``converted_ref_uuid``, and the lead that record is
  on. This wins over ``referred_lead_uuid``, which can name an earlier lead.
- not converted yet: the lead ``referrals.attribute_signup`` stored in
  ``referred_lead_uuid``, with its loan application only while there is exactly
  one. With two or more, any of them could still be the one that converts, so
  neither the application nor a product is shown.

Every record must also belong to the referred account, on one business line.
Anything that does not resolve this way is reported as ``unavailable`` rather
than guessed, so the person's other leads and applications are never shown. The
same answer covers a voided referral and a deleted account.

Privacy
-------
The referrer learns the person's name, the product, statuses with their dates
and, once the loan is closed, the confirmed final amount. The requested and
sanctioned amounts, terms, disbursements, intake, documents, call outcomes and
notes are never selected here.

Sessions
--------
The caller passes a referral already loaded for its referrer (``get_own_referral``
names them explicitly as well as relying on ``referrals_rls``). A Client has no
RLS reach into another person's lead or application, so the attributed records
are read on the owner session with the predicates above. The payout date comes
from the caller's own ledger row on the request session; the payout itself is an
Admin-only workflow object and is not read.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import Row, Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.session as db_session
from app.core.record_reference import format_application_ref
from app.models.lead import Lead
from app.models.loan import LoanApplication, LoanType
from app.models.profile import ClientProfile
from app.models.property_deal import PropertyDeal
from app.models.referral import Referral, ReferralStatus
from app.models.transaction import Transaction
from app.models.user import User, UserStatus
from app.schemas.referrals import ReferralLeadRead, ReferralLeadStateLiteral, ReferralLoanRead
from app.services.lead_progress import progress_for
from app.services.loan_information import confirmed_final_amount


@dataclass(frozen=True)
class ReferredLead:
    state: ReferralLeadStateLiteral
    name: str | None = None
    lead: ReferralLeadRead | None = None
    loan: ReferralLoanRead | None = None


async def get_own_referral(
    db: AsyncSession, referral_id: UUID, referrer_auth_user_uuid: UUID
) -> Referral | None:
    """The caller's own referral, or None. Naming the referrer matters: the
    platform-Admin branch of ``referrals_rls`` would return anyone's."""
    return await db.scalar(
        select(Referral).where(
            Referral.id == referral_id,
            Referral.referrer_auth_user_uuid == referrer_auth_user_uuid,
        )
    )


async def bonus_paid_at(db: AsyncSession, referral: Referral) -> datetime | None:
    """When the bonus was settled, from the referrer's own ledger row."""
    if referral.conversion_status != ReferralStatus.PAID or referral.reward_txn_uuid is None:
        return None
    return await db.scalar(
        select(Transaction.created_at).where(
            Transaction.id == referral.reward_txn_uuid,
            Transaction.user_uuid == referral.referrer_auth_user_uuid,
        )
    )


def _loans_of(owner: UUID) -> Select:
    """Loan applications of the referred account, with only what is shown."""
    return (
        select(
            LoanApplication.lead_uuid,
            LoanApplication.application_number,
            LoanApplication.status,
            LoanApplication.opened_at,
            LoanApplication.submitted_at,
            LoanApplication.sanctioned_at,
            LoanApplication.disbursed_at,
            LoanApplication.closed_at,
            LoanType.label.label("product_label"),
            confirmed_final_amount().label("final_loan_amount"),
        )
        .join(LoanType, LoanType.id == LoanApplication.loan_type_id)
        .join(ClientProfile, ClientProfile.id == LoanApplication.client_profile_uuid)
        .where(
            ClientProfile.auth_user_uuid == owner,
            LoanApplication.business_line == "loans",
        )
    )


def _loan_read(row: Row) -> ReferralLoanRead:
    return ReferralLoanRead(
        application_ref=format_application_ref(row.application_number),
        product_label=row.product_label,
        status=row.status.value,
        applied_at=row.opened_at,
        submitted_at=row.submitted_at,
        approved_at=row.sanctioned_at,
        disbursed_at=row.disbursed_at,
        closed_at=row.closed_at,
        final_loan_amount=row.final_loan_amount,
    )


async def _attributed(
    session: AsyncSession, referral: Referral, owner: UUID
) -> tuple[UUID | None, str | None, Sequence[Row]]:
    """The attributed lead id, the line it must be on (None: either) and the
    loan applications that could be meant: one is the referral's, two say only
    that the application is ambiguous."""
    record_id = referral.converted_ref_uuid
    if record_id is None:
        lead_id = referral.referred_lead_uuid
        if lead_id is None or referral.conversion_status != ReferralStatus.PENDING:
            return None, None, []
        stmt = _loans_of(owner).where(LoanApplication.lead_uuid == lead_id).limit(2)
        return lead_id, None, (await session.execute(stmt)).all()
    if referral.converted_ref_type == "loan_application":
        stmt = _loans_of(owner).where(LoanApplication.id == record_id)
        loans = (await session.execute(stmt)).all()
        return (loans[0].lead_uuid if loans else None), "loans", loans
    lead_id = await session.scalar(
        select(PropertyDeal.lead_uuid)
        .join(ClientProfile, ClientProfile.id == PropertyDeal.client_profile_uuid)
        .where(
            PropertyDeal.id == record_id,
            PropertyDeal.business_line == "real_estate",
            ClientProfile.auth_user_uuid == owner,
        )
    )
    return lead_id, "real_estate", []


async def referred_lead(referral: Referral) -> ReferredLead:
    """The lead and loan attributed to ``referral`` (see the module docstring).

    ``referral`` must already be authorized for the requester.
    """
    owner = referral.referred_auth_user_uuid
    if owner is None:
        return ReferredLead("not_registered")
    if referral.conversion_status == ReferralStatus.VOID:
        return ReferredLead("unavailable")

    async with db_session.AsyncSessionLocal() as session:
        person = (
            await session.execute(
                select(User.first_name, User.last_name, User.status).where(User.id == owner)
            )
        ).one_or_none()
        if person is None or person.status == UserStatus.SOFT_DELETED:
            return ReferredLead("unavailable")
        name = " ".join(part for part in (person.first_name, person.last_name) if part) or None

        lead_id, line, loans = await _attributed(session, referral, owner)
        found = None
        if lead_id is not None:
            # The lead must be claimed by the referred account's own profile.
            stmt = (
                select(Lead, LoanType.label)
                .join(
                    ClientProfile,
                    and_(
                        ClientProfile.id == Lead.client_profile_uuid,
                        ClientProfile.business_line == Lead.business_line,
                    ),
                )
                .outerjoin(LoanType, LoanType.id == Lead.product_id)
                .where(Lead.id == lead_id, ClientProfile.auth_user_uuid == owner)
            )
            if line is not None:
                stmt = stmt.where(Lead.business_line == line)
            found = (await session.execute(stmt)).one_or_none()
    if found is None:
        return ReferredLead("unavailable", name=name)

    lead, product = found
    loan = _loan_read(loans[0]) if len(loans) == 1 else None
    if loans:
        # The lead's own product comes from its first application, so next to
        # another application it would name one that is not shown.
        product = loan.product_label if loan else None
    progress = (await progress_for([lead]))[lead.id].progress
    return ReferredLead(
        "available",
        name=name,
        lead=ReferralLeadRead(
            lead_ref=lead.lead_ref,
            business_line=lead.business_line,
            product_label=product,
            lead_progress=progress,
        ),
        loan=loan,
    )
