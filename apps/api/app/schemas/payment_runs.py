from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, model_validator

from app.models.payout import PayoutDestination
from app.schemas.agent_payout_details import AccountNumber, Ifsc, UpiId
from app.schemas.payments import PayoutDestinationInput, validate_destination
from app.schemas.sub_admin_access import AccessLine

Category = Literal["salary", "commission", "cashback", "referral_bonus", "contest_reward"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Amount = Annotated[int, Field(strict=True, ge=0, le=10_000_000_000)]
Components = Annotated[dict[Label, Amount], Field(max_length=35)]
TdsBps = Annotated[int, Field(strict=True, ge=0, le=10_000)]
Designation = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class SalaryInput(BaseModel):
    staff_id: UUID
    effective_from: date
    components: Components = Field(min_length=1)
    opening_earnings: Amount | None = None
    opening_deductions: Amount | None = None
    # Standing monthly deductions (CS-031), pre-filled in every payroll run.
    provident_fund_paise: Amount = 0
    gratuity_paise: Amount = 0
    professional_tax_paise: Amount = 0
    tds_bps: TdsBps = 0


class DesignationInput(BaseModel):
    designation: Designation | None = None


class PayrollEmployee(BaseModel):
    id: UUID
    name: str
    role: str
    staff_code: str
    designation: str | None = None


class BeneficiaryInput(BaseModel):
    method: PayoutDestination
    destination: PayoutDestinationInput

    @model_validator(mode="after")
    def check_details(self):
        validate_destination(self.method, self.destination)
        if self.method == PayoutDestination.VPA:
            self.destination.vpa = TypeAdapter(UpiId).validate_python(self.destination.vpa)
            if self.destination.account_number or self.destination.ifsc:
                raise ValueError("Choose one payment method.")
        elif self.method == PayoutDestination.BANK_ACCOUNT:
            self.destination.ifsc = TypeAdapter(Ifsc).validate_python(self.destination.ifsc)
            self.destination.account_number = TypeAdapter(AccountNumber).validate_python(
                self.destination.account_number
            )
            if self.destination.vpa:
                raise ValueError("Choose one payment method.")
        return self


class RunPeriod(BaseModel):
    supplemental: bool = False
    month: date
    business_line: AccessLine
    category: Category

    @model_validator(mode="after")
    def first_of_month(self):
        if self.month.day != 1:
            raise ValueError("Select the first day of a month.")
        return self


class RunEvent(BaseModel):
    action: str
    # Null when the scheduler or an attendance close generated the draft.
    actor: UUID | None
    actor_name: str = ""
    at: datetime
    note: str = ""


class RunSummary(RunPeriod):
    id: UUID
    owner_id: UUID | None
    owner_name: str
    generated: bool = False
    mine: bool
    state: str
    version: int
    updated_at: datetime
    count: int
    total_paise: int


class Candidate(BaseModel):
    key: str
    recipient_id: UUID | None
    name: str
    amount_paise: int
    fixed: Components = Field(default_factory=dict)
    earned_awards: dict[str, int] = Field(default_factory=dict)
    incentives: Components = Field(default_factory=dict)
    deductions: Components = Field(default_factory=dict)
    loss_units: int = 0
    employment_days: int = 0
    calendar_days: int = 0
    # Payroll rules (CS-031). Gross = fixed + earned_awards + incentives;
    # deductions include the computed TDS; amount_paise is the net.
    role: str = ""
    staff_code: str = ""
    designation: str = ""
    joined_on: date | None = None
    working_days: int = 0
    payable_days: int = 0
    actual: Components = Field(default_factory=dict)
    gross_paise: int = 0
    tds_bps: int = 0
    standard_deductions: Components = Field(default_factory=dict)
    standard_tds_bps: int = 0
    # Accepted Team Manager requests (CS-033) that pre-fill the named incentives.
    requested: Components = Field(default_factory=dict)
    team: str = ""
    destination_method: str = ""
    issue: str = ""
    adjustment_reason: str = ""
    corrects_payslip: UUID | None = None
    destination: str = ""
    destination_version: UUID | None = None
    payout_id: UUID | None = None
    transfer_status: str | None = None
    retryable: bool = False
    simulate_events: list[str] = Field(default_factory=list)


class RunDetail(BaseModel):
    approval_blocked_reason: str = ""
    demo: bool = False
    run: RunSummary
    items: list[Candidate]
    history: list[RunEvent]


class Selection(BaseModel):
    key: str
    # Omitted incentives, deductions or TDS rate keep the run's pre-filled values.
    incentives: Components | None = None
    deductions: Components | None = None
    tds_bps: TdsBps | None = None
    reason: str = Field(default="", max_length=240)


class RunSelection(BaseModel):
    version: int
    rows: list[Selection] = Field(max_length=200)


class RunAction(BaseModel):
    version: int
    reason: str = Field(default="", max_length=240)
    owner_id: UUID | None = None


TdsCategory = Literal["commission", "cashback", "referral_bonus", "contest_reward"]


class TdsCategoryRate(BaseModel):
    category: TdsCategory
    rate_bps: int


class TdsOverrideRead(BaseModel):
    user_id: UUID
    name: str
    rate_bps: int
    note: str
    updated_at: datetime


class TdsSettings(BaseModel):
    """User-entered TDS for Agent and Client payouts in one department (CS-034)."""

    rates: list[TdsCategoryRate]
    overrides: list[TdsOverrideRead]


class TdsRateInput(BaseModel):
    rate_bps: TdsBps


class TdsOverrideInput(BaseModel):
    # Null removes the override so the category default applies again.
    rate_bps: TdsBps | None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] = ""

    @model_validator(mode="after")
    def needs_reason(self):
        if self.rate_bps is not None and not self.note:
            raise ValueError("Give a reason for this person's TDS rate.")
        return self


class FinancePerson(BaseModel):
    id: UUID
    name: str


class BeneficiaryRead(FinancePerson):
    version: UUID
    hint: str
    method: PayoutDestination
    verified: bool
