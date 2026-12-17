"""Client-facing loan schemas (/api/v1/loans/*).

Loan/product relationships are exposed as typed summaries rather than raw
foreign keys. Clients submit a published form version and dynamic answers;
identity, lead, business-line, workflow status, and canonical loan amount are
resolved or stamped server-side (see api/v1/loans.py).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.record_reference import ApplicationRef, EnquiryRef
from app.models.loan import FeeOutcome, LoanStatus
from app.schemas.financial_products import FormAnswers, ProductCategory, ProductFormDefinition
from app.schemas.lead_progress import LeadProgressLiteral
from app.schemas.loan_information import Disbursements, LoanInformation, PositiveMoney


class LoanTypeSummary(BaseModel):
    id: UUID
    label: str
    category: ProductCategory


class PreferredProviderOfferSnapshot(BaseModel):
    offer_id: UUID
    provider_id: UUID
    provider_name: str
    provider_type: str
    offer_name: str
    min_amount: Decimal | None
    max_amount: Decimal | None
    min_interest_rate: Decimal | None
    max_interest_rate: Decimal | None
    min_tenure_months: int | None
    max_tenure_months: int | None
    last_verified_at: datetime


class LoanApplicationRead(BaseModel):
    id: UUID
    application_ref: ApplicationRef
    loan_type: LoanTypeSummary
    status: LoanStatus
    status_reason: str | None
    amount_requested: Decimal | None
    amount_sanctioned: Decimal | None
    interest_rate: Decimal | None
    processing_fee: Decimal | None
    fee_outcome: FeeOutcome | None
    opened_at: datetime
    closed_at: datetime | None
    form_version: int | None
    form_schema_snapshot: ProductFormDefinition | None
    form_answers: FormAnswers | None
    provider_offer_snapshot: PreferredProviderOfferSnapshot | None
    # Round 6 S10b: the derived progress of the Client's own lead behind this
    # application (label only; services/lead_progress.py). Set by every
    # /loans/applications response.
    lead_progress: LeadProgressLiteral | None = None


class LoanApplicationListResponse(BaseModel):
    applications: list[LoanApplicationRead]


class LoanApplicationCreate(BaseModel):
    loan_type_id: UUID
    form_version: Annotated[int, Field(ge=1)]
    answers: FormAnswers
    provider_offer_id: UUID | None = None


class LoanTypeRead(BaseModel):
    id: UUID
    name: str
    label: str
    category: ProductCategory
    display_order: int
    form_version: int
    form_schema: ProductFormDefinition
    last_updated_at: datetime


class LoanTypeListResponse(BaseModel):
    loan_types: list[LoanTypeRead]


class FinancialServiceEnquiryCreate(BaseModel):
    product_id: UUID
    form_version: Annotated[int, Field(ge=1)]
    answers: FormAnswers
    provider_offer_id: UUID | None = None


class FinancialServiceEnquiryRead(BaseModel):
    id: UUID
    enquiry_ref: EnquiryRef
    product: LoanTypeSummary
    status: str
    form_version: int
    form_schema_snapshot: ProductFormDefinition
    form_answers: FormAnswers | None
    provider_offer_snapshot: PreferredProviderOfferSnapshot | None
    submitted_at: datetime


class FinancialServiceEnquiryListResponse(BaseModel):
    enquiries: list[FinancialServiceEnquiryRead]


class BankRead(BaseModel):
    id: UUID
    name: str
    last_updated_at: datetime


class BankListResponse(BaseModel):
    banks: list[BankRead]


class LoanOfficerContactRead(BaseModel):
    """Name + staff_code only -- never phone/email. Contact routes through
    the support-ticket flow (POST /api/v1/support-tickets/tickets)."""

    name: str
    staff_code: str


class LoanApplicationProgressUpdate(BaseModel):
    """Shared write shape for the Telecaller and Admin progression endpoints.

    Shape-only validation here (types/ranges); the transition/reason/terms-
    gating rules depend on the application's CURRENT status, so they live in
    services.loan_applications where that status is known.
    """

    model_config = ConfigDict(extra="forbid")

    information: LoanInformation | None = None
    disbursements: Disbursements | None = None
    final_loan_amount: PositiveMoney | None = None
    status: LoanStatus | None = None
    status_reason: Annotated[str | None, Field(default=None, max_length=1000)] = None
    amount_sanctioned: Annotated[
        Decimal | None, Field(default=None, gt=0, max_digits=14, decimal_places=2)
    ] = None
    bank_id: UUID | None = None
    interest_rate: Annotated[
        Decimal | None,
        Field(default=None, ge=0, le=100, max_digits=6, decimal_places=3),
    ] = None
    processing_fee: Annotated[
        Decimal | None, Field(default=None, ge=0, max_digits=14, decimal_places=2)
    ] = None
    fee_outcome: FeeOutcome | None = None

    @model_validator(mode="after")
    def _at_least_one_field(self) -> LoanApplicationProgressUpdate:
        if all(
            v is None
            for v in (
                self.information,
                self.disbursements,
                self.final_loan_amount,
                self.status,
                self.status_reason,
                self.amount_sanctioned,
                self.bank_id,
                self.interest_rate,
                self.processing_fee,
                self.fee_outcome,
            )
        ):
            raise ValueError("Provide at least one field to update.")
        return self
