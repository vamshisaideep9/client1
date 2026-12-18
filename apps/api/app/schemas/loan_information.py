"""Private loan intake and cheque records. Monetary values are rupees."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
Rate = Annotated[Decimal, Field(ge=0, le=100, max_digits=6, decimal_places=3)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Pin = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{5}$")]
Months = Annotated[int, Field(ge=0, le=720, strict=True)]
Tenure = Annotated[int, Field(ge=1, le=720, strict=True)]
Cheque = Literal["deposited", "returned"]


def today() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def completed_years(dob: date) -> int:
    now = today()
    return now.year - dob.year - ((now.month, now.day) < (dob.month, dob.day))


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Salaried(Section):
    kind: Literal["salaried"]
    employer: Label
    total_months: Months
    employer_months: Months
    net_monthly_salary: PositiveMoney
    location: Label
    pin: Pin
    work_mode: Literal["home", "office", "hybrid"]

    @model_validator(mode="after")
    def check_experience(self):
        if self.employer_months > self.total_months:
            raise ValueError("Current employment cannot exceed total work experience.")
        return self


class SelfEmployed(Section):
    kind: Literal["self_employed"]
    business_name: Label
    nature: Label
    firm_months: Months
    annual_turnover: Money
    profit: Money
    profit_period: Label
    location: Label
    pin: Pin
    gst_turnover: list[Money] = Field(min_length=6, max_length=6)
    itr_income: list[Money] = Field(min_length=2, max_length=2)


class CreditCard(Section):
    kind: Literal["cc"]
    bank: Label
    outstanding: Money
    emi: Money


class RunningLoan(Section):
    kind: Literal["pl", "bl", "hl", "lap", "el", "vehicle", "other"]
    bank: Label
    disbursed_on: date
    amount: PositiveMoney
    tenure_months: Tenure
    rate: Rate
    emis_paid: Months
    emis_remaining: Months
    emi: Money
    outstanding: Money

    @model_validator(mode="after")
    def check_term(self):
        if self.emis_paid + self.emis_remaining != self.tenure_months:
            raise ValueError("EMIs paid and remaining must add up to the tenure in months.")
        if self.disbursed_on > today():
            raise ValueError("The disbursement date cannot be in the future.")
        return self


class LoanInformation(Section):
    gender: Label
    marital_status: Label
    qualification: Label
    address: str = Field(min_length=3, max_length=500)
    dob: date
    pin: Pin
    employment: Annotated[Salaried | SelfEmployed, Field(discriminator="kind")]
    no_running_loans: bool = Field(strict=True)
    debts: list[Annotated[CreditCard | RunningLoan, Field(discriminator="kind")]] = Field(
        max_length=20
    )
    amount_requested: PositiveMoney

    @model_validator(mode="after")
    def check_debts(self):
        if self.no_running_loans == bool(self.debts):
            raise ValueError("List existing loans and cards or select No running loans.")
        return self


class Disbursement(Section):
    product: Label
    bank: Label
    disbursed_on: date
    rate: Rate
    tenure_months: Tenure
    kind: Literal["bt", "bt_fresh", "fresh"]
    bt_amount: Money
    direct_amount: Money
    bt_cheque: Cheque | None = None
    direct_cheque: Cheque | None = None

    @model_validator(mode="after")
    def check_parts(self):
        if self.disbursed_on > today():
            raise ValueError("The disbursement date cannot be in the future.")
        for part, required in (("bt", self.kind != "fresh"), ("direct", self.kind != "bt")):
            amount = getattr(self, part + "_amount")
            status = getattr(self, part + "_cheque")
            if (amount > 0) != required or (status is not None) != required:
                raise ValueError(
                    f"Check the {part.upper()} amount and its cheque status for this type."
                )
        return self


class LoanDetailsRead(BaseModel):
    information: LoanInformation | None = None
    disbursements: list[Disbursement] | None = None
    final_loan_amount: Decimal | None = None
    pending_confirmation: bool = False
    outstanding_total: Decimal | None = None
    monthly_emi_total: Decimal | None = None
    age: int | None = None


Disbursements = Annotated[list[Disbursement], Field(min_length=1, max_length=20)]
