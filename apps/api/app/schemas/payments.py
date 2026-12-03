"""Payout schemas — admin create/read + webhook ack.

The create body carries the RAW destination (UPI VPA or bank account); it is
handed to RazorpayX and never persisted. Every read response is masked
(destination_hint only) and never echoes raw bank/UPI PII.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.lead_reference import LeadRef
from app.core.record_reference import RecordRef
from app.models.payout import PayoutDestination, PayoutProvider, PayoutStatus, PayoutType


class PayoutDestinationInput(BaseModel):
    """Raw destination — validated to match destination_type, never stored raw."""

    vpa: str | None = Field(default=None, max_length=100)
    ifsc: str | None = Field(default=None, max_length=20)
    # min 6 so mask_bank_account never returns a fully-visible short number.
    account_number: str | None = Field(default=None, min_length=6, max_length=40)
    name: str | None = Field(default=None, max_length=120)


def validate_destination(
    destination_type: PayoutDestination, destination: PayoutDestinationInput
) -> None:
    """Validate the rail-specific input without ever retaining raw details."""
    if destination_type == PayoutDestination.VPA:
        if not destination.vpa or "@" not in destination.vpa:
            raise ValueError("A valid UPI VPA (name@bank) is required for a vpa payout.")
        return
    if destination_type == PayoutDestination.BANK_ACCOUNT:
        if not destination.ifsc or not destination.account_number:
            raise ValueError("ifsc and account_number are required for a bank_account payout.")
        return
    if any(
        value is not None
        for value in (
            destination.vpa,
            destination.ifsc,
            destination.account_number,
            destination.name,
        )
    ):
        raise ValueError("A cheque payout must not include bank or VPA destination details.")


class PayoutCreate(BaseModel):
    recipient_user_uuid: UUID
    type: PayoutType
    business_line: Literal["loans", "real_estate"]
    # Upper bound guards against an accidental extra-zero disbursement and keeps
    # sums well inside BigInteger. ₹100,000,000 (10^10 paise) is far above any
    # real cashback/referral/commission; the per-payout cap tightens it further.
    amount_paise: int = Field(gt=0, le=10_000_000_000)
    destination_type: PayoutDestination
    destination: PayoutDestinationInput
    idempotency_key: str = Field(min_length=8, max_length=64)

    @model_validator(mode="after")
    def _require_matching_destination(self) -> PayoutCreate:
        validate_destination(self.destination_type, self.destination)
        return self

    @model_validator(mode="after")
    def _contest_prizes_come_from_results(self) -> PayoutCreate:
        # CS-027: a contest prize is paid only from its finalized result, so
        # its amount, recipient and one-payout-per-result link can't be forged.
        if self.type == PayoutType.SALARY:
            raise ValueError("Salary payments must originate from approved payroll.")
        if self.type == PayoutType.CONTEST_REWARD:
            raise ValueError("Contest prizes are paid from the contest's winners screen.")
        return self


class ContestPrizePayoutRequest(BaseModel):
    """Only the destination is caller-supplied; amount, recipient, line and the
    idempotency key come from the contest result (services/contest_awards.py)."""

    destination_type: PayoutDestination
    destination: PayoutDestinationInput

    @model_validator(mode="after")
    def _require_matching_destination(self) -> ContestPrizePayoutRequest:
        validate_destination(self.destination_type, self.destination)
        return self


SimulatedGatewayEvent = Literal[
    "payout.processed", "payout.failed", "payout.rejected", "payout.reversed"
]


class PayoutRead(BaseModel):
    id: UUID
    # Nullable: account deletion de-links a payout from its recipient (SRS
    # 5.1) instead of deleting the row, so a listed/read payout can
    # legitimately have no recipient left.
    recipient_user_uuid: UUID | None
    type: PayoutType
    business_line: Literal["loans", "real_estate"]
    amount_paise: int
    currency: str
    status: PayoutStatus
    destination_type: PayoutDestination
    provider: PayoutProvider
    destination_hint: str
    maker_user_uuid: UUID
    checker_user_uuid: UUID | None
    rejected_by_user_uuid: UUID | None
    reject_reason: str | None
    gateway_payout_id: str | None
    gateway_status: str | None
    failure_reason: str | None
    manual_issued_at: datetime | None
    manual_cleared_at: datetime | None
    reversal_transaction_id: UUID | None
    created_at: datetime
    updated_at: datetime

    # Enriched for display only (services.payout_recipients.resolve_identities).
    # ALWAYS nullable: a platform Sub Admin caller legitimately resolves nothing
    # here (auth_users_rls scopes the full-table bypass to role='admin'), and a
    # recipient whose profile rows are gone resolves to None too. Never mobile
    # or email here — see PayoutRecipientRead for the search-only mobile_last4.
    recipient_name: str | None = None
    recipient_code: str | None = None
    maker_name: str | None = None
    checker_name: str | None = None
    rejected_by_name: str | None = None
    viewer_is_maker: bool = False
    viewer_can_approve: bool = False
    # Leads behind a commission or fee-cashback payout that the caller's RLS
    # can read, in reference order. Empty for referral and contest payouts,
    # which have no lead.
    lead_refs: list[LeadRef] = Field(default_factory=list)
    # The loan applications (LN-) and property deals (RE-) behind those
    # commissions and fee cashbacks, on the same RLS terms and order.
    record_refs: list[RecordRef] = Field(default_factory=list)
    # Development gateway simulator only: the outcomes this Admin may apply now.
    # Always empty in production, with live credentials, or for non-Admins.
    simulate_events: list[SimulatedGatewayEvent] = Field(default_factory=list)


class PayoutGatewaySimulation(BaseModel):
    """Tester-chosen gateway outcome (development simulator only)."""

    event: SimulatedGatewayEvent


class PayoutListResponse(BaseModel):
    payouts: list[PayoutRead]


class PayoutLinkDivergenceRead(BaseModel):
    payout_id: UUID
    payout_type: PayoutType


class PayoutLinkDivergencesRead(BaseModel):
    """Read-only view for services/payout_links.py::list_link_divergences —
    payouts whose linked referral/commission/fee_cashback row hasn't caught
    up yet. No mutating endpoint exists for this on purpose; see that
    module's docstring."""

    paid_direction: list[PayoutLinkDivergenceRead]
    release_direction: list[PayoutLinkDivergenceRead]


class PayoutReject(BaseModel):
    reason: str = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def reason_not_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Reason must not be blank.")
        return normalized


class ManualChequeIssue(BaseModel):
    reference: str = Field(
        min_length=4,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9./_-]{2,62}[A-Za-z0-9]$",
    )


class WebhookAck(BaseModel):
    status: str = "ok"


class PayoutRecipientRead(BaseModel):
    """One recipient-search hit. mobile_last4 (not full mobile) is the standard
    bank/UPI confirmation affordance for disambiguating a name collision without
    putting a full mobile number into a broad admin payload."""

    auth_user_uuid: UUID
    name: str
    codes: list[str]
    kind: Literal["client", "agent", "staff"]
    mobile_last4: str


class PayoutRecipientListResponse(BaseModel):
    recipients: list[PayoutRecipientRead]
