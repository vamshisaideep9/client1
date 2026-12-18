"""Salary advances, staff statutory details and the attendance breakdown (round 4)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.payroll_requests import first_of_month
from app.schemas.sub_admin_access import AccessLine

Paise = Annotated[int, Field(strict=True, ge=1, le=10_000_000_000)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
AdvanceStatus = Literal["scheduled", "recovering", "recovered", "cancelled"]
# At most five years of monthly recoveries per advance.
MAX_INSTALLMENTS = 60

# Permanent Account Number: five letters, four digits, one letter.
_PAN = r"^[A-Za-z]{5}[0-9]{4}[A-Za-z]$"
# Universal Account Number (EPFO): twelve digits.
_UAN = r"^[0-9]{12}$"
# PF account number, for example TN/MAS/0012345/000/0000123.
_PF = r"^[A-Za-z0-9/-]{5,30}$"
Pan = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=_PAN)]
Uan = Annotated[str, StringConstraints(strip_whitespace=True, pattern=_UAN)]
PfNumber = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=_PF)]
Location = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
# The payroll editor sets the shared profile gender; a self-description stays
# with the person's own profile.
Gender = Literal["female", "male", "non_binary", "prefer_not_to_say"]


class SalaryAdvanceInput(BaseModel):
    """An advance paid in ``paid_month``'s payroll and recovered by a fixed monthly
    installment from ``recovery_start_month`` until nothing is outstanding."""

    model_config = ConfigDict(extra="forbid")

    staff_id: UUID
    amount_paise: Paise
    paid_month: date
    recovery_start_month: date
    installment_paise: Paise
    note: Note

    @model_validator(mode="after")
    def check_schedule(self):
        first_of_month(self.paid_month)
        first_of_month(self.recovery_start_month)
        if self.recovery_start_month <= self.paid_month:
            raise ValueError("Start recovery after the month the advance is paid.")
        if self.installment_paise > self.amount_paise:
            raise ValueError("The monthly recovery cannot exceed the advance.")
        if -(-self.amount_paise // self.installment_paise) > MAX_INSTALLMENTS:
            raise ValueError(f"Recover the advance within {MAX_INSTALLMENTS} months.")
        return self


class SalaryAdvanceCancel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: Note


class SalaryAdvanceRecoveryRead(BaseModel):
    month: date
    amount_paise: int
    recorded_at: datetime


class SalaryAdvanceRead(BaseModel):
    id: UUID
    staff_id: UUID
    name: str
    staff_code: str
    business_line: AccessLine
    amount_paise: int
    paid_month: date
    recovery_start_month: date
    installment_paise: int
    installments: int
    outstanding_paise: int
    recovered_paise: int
    status: AdvanceStatus
    note: str
    created_by_name: str
    created_at: datetime
    cancel_note: str | None = None
    cancelled_at: datetime | None = None
    recoveries: list[SalaryAdvanceRecoveryRead] = Field(default_factory=list)


class StatutoryProfileInput(BaseModel):
    """Partial update: omit a field to keep it, send null to clear it.

    ``pan`` is write-only: responses carry only its masked form.
    """

    model_config = ConfigDict(extra="forbid")

    pan: Pan | None = None
    aadhaar_last_four: Annotated[str, Field(pattern=r"^[0-9]{4}$")] | None = None
    uan: Uan | None = None
    pf_number: PfNumber | None = None
    date_of_birth: date | None = None
    gender: Gender | None = None
    work_location: Location | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set:
            raise ValueError("Change at least one statutory detail.")
        if self.date_of_birth is not None and not (
            date(1900, 1, 1) <= self.date_of_birth <= date.today()
        ):
            raise ValueError("Enter a valid date of birth.")
        return self


class StatutoryProfileRead(BaseModel):
    staff_id: UUID
    name: str
    staff_code: str
    # Only ever the masked ABCDE****F form.
    pan_masked: str | None = None
    aadhaar_last_four: str | None = None
    uan: str | None = None
    pf_number: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    gender_label: str = ""
    work_location: str | None = None
    updated_at: datetime | None = None
    # False when this environment has no encryption key, so a PAN cannot be saved.
    pan_encryption_available: bool = True


class AttendanceBreakdownDay(BaseModel):
    day: date
    code: str | None = None
    codes: list[str] = Field(default_factory=list)
    status: str = ""
    lop_units: int | None = None
    sunday: bool = False
    employed: bool = True
    explanation: str = ""


class AttendanceCodeSummary(BaseModel):
    code: str
    label: str
    rule: str
    dates: list[date] = Field(default_factory=list)
    allowance: float | None = None
    used: float = 0
    unit: Literal["days", "occurrences"] = "occurrences"
    lop_units: int = 0


class AttendanceRatePeriod(BaseModel):
    start: date
    end: date
    monthly_paise: int
    paid_quarters: int


class AttendanceBreakdownComponent(BaseModel):
    key: str
    label: str
    monthly_paise: int
    paid_paise: int
    periods: list[AttendanceRatePeriod] = Field(default_factory=list)


class AttendanceBreakdown(BaseModel):
    """How attendance produced the prorated base salary and allowances for a month.

    Paid = monthly × (4 × payable days − unpaid quarter-days) ÷ (4 × working days),
    rounded half up, per structure in force on each day.
    """

    month: date
    payslip_id: UUID | None = None
    business_line: AccessLine | None
    name: str
    staff_code: str
    working_days: int
    payable_days: int
    lop_units: int
    lop_days: float
    paid_days: float
    employment_start: date | None = None
    employment_end: date | None = None
    components: list[AttendanceBreakdownComponent] = Field(default_factory=list)
    days: list[AttendanceBreakdownDay] = Field(default_factory=list)
    issue: str = ""
    closed: bool = False
    summary: list[AttendanceCodeSummary] = Field(default_factory=list)
