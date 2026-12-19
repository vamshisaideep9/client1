from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from app.models.payout import PayoutDestination
from app.schemas.agent_payout_details import AccountNumber, Ifsc, UpiId
from app.schemas.field_issues import FieldIssue, located_errors
from app.schemas.payments import PayoutDestinationInput, validate_destination
from app.schemas.sub_admin_access import AccessLine
from app.services.payroll_calculation import structure_component_problem

Category = Literal["salary", "commission", "cashback", "referral_bonus", "contest_reward"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Amount = Annotated[int, Field(strict=True, ge=0, le=10_000_000_000)]
Components = Annotated[dict[Label, Amount], Field(max_length=35)]
TdsBps = Annotated[int, Field(strict=True, ge=0, le=10_000)]
Designation = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class SalaryInput(BaseModel):
    staff_id: UUID
    effective_from: date
    # Free labels (for example "Basic") plus the named special allowances
    # house_rent_allowance, mobile_allowance and petrol_allowance, which prorate
    # with attendance exactly like the base salary.
    components: Components = Field(min_length=1)
    opening_earnings: Amount | None = None
    opening_deductions: Amount | None = None
    # Standing monthly deductions (CS-031), pre-filled in every payroll run.
    provident_fund_paise: Amount = 0
    gratuity_paise: Amount = 0
    professional_tax_paise: Amount = 0
    tds_bps: TdsBps = 0
    # Round 4: the employee's ESI share as an amount or a rate (not both) and a GST
    # rate, on the same base as TDS. Zero unless the Account Manager enters them.
    esi_paise: Amount = 0
    esi_bps: TdsBps = 0
    gst_bps: TdsBps = 0

    @model_validator(mode="after")
    def check_components(self):
        for label in self.components:
            if problem := structure_component_problem(label):
                raise ValueError(problem)
        if self.esi_paise and self.esi_bps:
            raise ValueError("Enter ESI as a rate or an amount, not both.")
        return self


class DesignationInput(BaseModel):
    designation: Designation | None = None


class PayrollEmployee(BaseModel):
    id: UUID
    name: str
    role: str
    staff_code: str
    designation: str | None = None


_DestinationRules = dict[str, tuple[TypeAdapter[str], str]]
_VPA_RULES: _DestinationRules = {
    "vpa": (TypeAdapter(UpiId), "Enter a UPI ID like name@bank."),
}
_BANK_RULES: _DestinationRules = {
    "account_number": (TypeAdapter(AccountNumber), "Enter a 6 to 18 digit account number."),
    "ifsc": (TypeAdapter(Ifsc), "Enter an 11-character IFSC, like HDFC0001234."),
}


class BeneficiaryInput(BaseModel):
    method: PayoutDestination
    destination: PayoutDestinationInput

    @model_validator(mode="after")
    def check_details(self):
        if self.method == PayoutDestination.VPA:
            self._normalize(_VPA_RULES)
            if self.destination.account_number or self.destination.ifsc:
                raise ValueError("Choose one payment method.")
        elif self.method == PayoutDestination.BANK_ACCOUNT:
            self._normalize(_BANK_RULES)
            if self.destination.vpa:
                raise ValueError("Choose one payment method.")
        else:
            validate_destination(self.method, self.destination)
        return self

    def _normalize(self, rules: _DestinationRules) -> None:
        """Check and normalize each detail the method needs, with every problem
        at its own field. The submitted value is never part of the error."""
        issues = []
        for name, (adapter, message) in rules.items():
            try:
                value = adapter.validate_python(getattr(self.destination, name))
            except ValidationError:
                issues.append(FieldIssue(("destination", name), message))
            else:
                setattr(self.destination, name, value)
        if issues:
            raise located_errors(issues)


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
    recipient_count: int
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
    # Round 6: the employee's department and product, for salary items only
    # (null for Agent and Client payouts). Department is the staff profile's
    # business line ("both" for dual-line staff, null for platform staff such
    # as Sub Admins); product is the label of the profile's product specialty,
    # null when there is none. Saved with the item like role and team; items
    # saved before round 6 read them from the current staff profile.
    department: Literal["loans", "real_estate", "both"] | None = None
    product: str | None = None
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
    # Round 4. Advances paid in this month (advance id -> paise, an earning
    # outside the rate base) and this month's scheduled recoveries (advance id ->
    # paise, the "advance_recovery" deduction). Both come from the advance
    # schedule and cannot be edited in a run.
    advances: dict[str, int] = Field(default_factory=dict)
    recoveries: dict[str, int] = Field(default_factory=dict)
    esi_bps: int = 0
    gst_bps: int = 0
    standard_esi_bps: int = 0
    standard_gst_bps: int = 0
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


class RunDetail(BaseModel):
    approval_blocked_reason: str = ""
    run: RunSummary
    items: list[Candidate]
    history: list[RunEvent]


class Selection(BaseModel):
    key: str
    # Omitted incentives, deductions or rates keep the run's pre-filled values.
    incentives: Components | None = None
    deductions: Components | None = None
    tds_bps: TdsBps | None = None
    esi_bps: TdsBps | None = None
    gst_bps: TdsBps | None = None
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


class GstRateRead(BaseModel):
    """A person's GST rate in one department (round 4 slice 10); absent means 0 %."""

    user_id: UUID
    name: str
    rate_bps: int
    note: str
    updated_at: datetime


class TdsSettings(BaseModel):
    """User-entered TDS for Agent and Client payouts in one department (CS-034),
    plus each person's GST rate (round 4 slice 10)."""

    rates: list[TdsCategoryRate]
    overrides: list[TdsOverrideRead]
    gst_rates: list[GstRateRead] = Field(default_factory=list)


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


class GstRateInput(BaseModel):
    # Null removes the person's rate, so later payouts withhold no GST.
    rate_bps: TdsBps | None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] = ""

    @model_validator(mode="after")
    def needs_reason(self):
        if self.rate_bps is not None and not self.note:
            raise ValueError("Give a reason for this person's GST rate.")
        return self


class FinancePerson(BaseModel):
    id: UUID
    name: str


class BeneficiaryRead(FinancePerson):
    version: UUID
    hint: str
    method: PayoutDestination
    verified: bool
