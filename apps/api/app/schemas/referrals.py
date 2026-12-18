"""Referral schemas — client's own code + conversion tracking, plus (PR 2)
Admin oversight and payout execution.

The client-facing schemas below stay read-only: a client never writes a
referral_codes or referrals row directly. Codes are issued by
services/referrals.py::issue_code (self-heal on GET /me, or the 6-hour
backfill job); referrals rows are written by attribute_signup (registration)
and record_conversion (loan/deal hooks), both on the bypass session.

The Admin schemas add the one legitimate write: turning an accrued row into a
real payout. ReferralPayoutRequest deliberately carries no amount or recipient
— both come from the referral row itself (services/referrals.py::attach_payout),
never from the request body.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, model_validator

from app.core.lead_reference import LeadRef
from app.core.record_reference import ApplicationRef
from app.models.payout import PayoutDestination
from app.schemas.eligibility import EligibilityReasonLiteral, RowEligibilityLiteral
from app.schemas.lead_progress import LeadProgressLiteral
from app.schemas.payments import PayoutDestinationInput, validate_destination
from app.schemas.telecaller import LoanStatusLiteral


class ReferralStats(BaseModel):
    total: int
    pending: int
    converted: int
    accrued: int
    paid: int
    void: int
    accrued_amount_paise: int
    paid_amount_paise: int


class MyReferralResponse(BaseModel):
    code: str | None
    eligible: bool
    ineligible_reason: Literal["agent", "staff", "no_client_profile"] | None
    stats: ReferralStats


class ReferralConvertedItem(BaseModel):
    """What a referral converted on, for the referrer's own activity detail.

    Deliberately limited to catalogue facts: the property listing's public
    title/location/type, or the loan product label. Never a deal value, loan
    amount, quoted price, status note, or anything about the referred person.
    The one amount a referrer may see, the confirmed final amount of a closed
    loan, is on ``ReferralLoanRead`` in the single-referral detail only.
    ``property_id`` is set only while the listing is still published, so the
    web app can link to the public page without exposing withdrawn listings.
    """

    kind: Literal["property", "loan"]
    title: str
    location: str | None = None
    property_type: str | None = None
    property_id: UUID | None = None


class ReferralRead(BaseModel):
    id: UUID
    # Never the raw number — see app/core/masking.py::mask_mobile. The raw
    # referred_mobile column is never projected into any response.
    referred_mobile_masked: str
    business_line: Literal["loans", "real_estate"] | None
    conversion_status: str
    bonus_amount_paise: int | None
    converted_at: datetime | None
    created_at: datetime
    converted_item: ReferralConvertedItem | None = None
    # CS-024: whether this referral can earn (or earned) its bonus, with the
    # rule that refused it. A closed reason code and its label only; the raw
    # accrual_reason stays Admin-only.
    eligibility: RowEligibilityLiteral
    eligibility_reason: EligibilityReasonLiteral | None = None
    eligibility_reason_label: str | None = None


class ReferralListResponse(BaseModel):
    referrals: list[ReferralRead]


class ReferralLeadRead(BaseModel):
    """The referred lead as its referrer sees it: reference, department,
    product and the derived progress label. Never the call outcome behind the
    label, who works the lead, its requirement or any contact detail."""

    lead_ref: LeadRef
    business_line: Literal["loans", "real_estate"]
    # The shown loan's product, or the lead's own while it has no application.
    product_label: str | None
    lead_progress: LeadProgressLiteral


class ReferralLoanRead(BaseModel):
    """The one loan application attributed to the referral: its status with the
    dates it reached each recorded stage and, once closed, the final amount.

    Client decision (round 6): a referrer sees statuses, the product and the
    final amount only. Never add the requested or sanctioned amount, rate, fee,
    bank, disbursements, cheques, status reason, form answers or intake here.
    """

    application_ref: ApplicationRef
    product_label: str
    status: LoanStatusLiteral
    applied_at: datetime
    submitted_at: datetime | None
    approved_at: datetime | None
    disbursed_at: datetime | None
    # When the loan was closed, or rejected when ``status`` is rejected.
    closed_at: datetime | None
    # Rupees. Null until the loan is Closed with a confirmed final amount
    # (services/loan_information.py); no other amount stands in for it.
    final_loan_amount: Decimal | None


# ``available``: ``lead`` is set. ``not_registered``: no account yet.
# ``unavailable``: nothing can be attributed to the referral, or it may no
# longer be shown (voided referral, deleted account); the reason is not given.
ReferralLeadStateLiteral = Literal["available", "not_registered", "unavailable"]


class ReferralDetailRead(ReferralRead):
    """One of the caller's own referrals with the referred lead and loan."""

    # Display name only. The mobile stays masked (``referred_mobile_masked``).
    referred_name: str | None
    lead_state: ReferralLeadStateLiteral
    lead: ReferralLeadRead | None
    # Null when the lead has no application, or when more than one could be
    # the one this referral converts on.
    loan: ReferralLoanRead | None
    # When the bonus was settled, from the caller's own ledger row.
    bonus_paid_at: datetime | None


# ---------------------------------------------------------------------------
# Admin (PR 2)
# ---------------------------------------------------------------------------


class AdminReferralRead(BaseModel):
    """Adds what ReferralRead deliberately withholds from the client: the
    accrual reason (so Admin can see WHY a converted row never accrued) and
    the reward linkage. Still only the masked mobile — D15 holds for Admin
    reads too, the raw column is never serialized anywhere."""

    id: UUID
    referrer_auth_user_uuid: UUID
    referrer_name: str | None = None
    referrer_code: str | None = None
    referred_mobile_masked: str
    business_line: Literal["loans", "real_estate"] | None
    conversion_status: str
    accrual_reason: str | None
    bonus_amount_paise: int | None
    reward_payout_uuid: UUID | None
    reward_txn_uuid: UUID | None
    converted_at: datetime | None
    created_at: datetime


class AdminReferralListResponse(BaseModel):
    referrals: list[AdminReferralRead]


class ReferralPayoutRequest(BaseModel):
    """No amount, no recipient, no idempotency key: only the destination the
    referrer will actually receive money at. Amount and recipient come from
    the referral row (D-invariant, see the router). The idempotency key is
    derived server-side from the referral id (`ref-{uuid.hex}`), not accepted
    from the client — a client-chosen key let two concurrent "Pay bonus"
    clicks (two tabs, two admins) each pick a fresh key and both slip past
    create_payout's dedupe guard, creating a second, orphaned pending_approval
    payout no later check ever reconciled. A deterministic per-referral key
    makes the second concurrent create collide with the first inside
    create_payout itself (the dedupe window, or the partial-unique index on a
    genuine race) — the orphan can no longer be created at all, not just
    caught after the fact."""

    destination_type: PayoutDestination
    destination: PayoutDestinationInput

    # Same shape as PayoutCreate._require_matching_destination
    # (schemas/payments.py) — duplicated rather than shared because the two
    # request bodies are otherwise unrelated and a shared base would obscure
    # more than it saves for two fields.
    @model_validator(mode="after")
    def _require_matching_destination(self) -> ReferralPayoutRequest:
        validate_destination(self.destination_type, self.destination)
        return self


class ReferralPayoutResponse(BaseModel):
    payout_id: UUID
