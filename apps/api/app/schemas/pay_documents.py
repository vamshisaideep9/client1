from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class PayLine(BaseModel):
    key: str
    label: str
    paid: int
    # The salary-structure amount for a fixed component; null for variable pay.
    actual: int | None = None


class PayDocument(BaseModel):
    id: UUID
    demo: bool = False
    kind: str
    title: str
    recipient: str
    department: str
    category: str
    month: date | None = None
    amount_paise: int
    status: str
    issued_at: datetime
    reference: str
    related_payslip: UUID | None = None
    destination: str = ""
    method: str = ""
    calendar_days: int = 0
    employment_days: int = 0
    loss_units: int = 0
    earnings: dict[str, int] = Field(default_factory=dict)
    deductions: dict[str, int] = Field(default_factory=dict)
    ytd_earnings: int | None = None
    ytd_deductions: int | None = None
    ytd_from: date | None = None
    # Payslip layout (CS-031). Bank details are masked hints, never raw numbers.
    employee_code: str = ""
    designation: str = ""
    date_joined: date | None = None
    payment_mode: str = ""
    bank: str = ""
    ifsc: str = ""
    bank_account: str = ""
    working_days: int = 0
    payable_days: int = 0
    tds_bps: int = 0
    gross_paise: int | None = None
    deductions_paise: int | None = None
    earning_lines: list[PayLine] = Field(default_factory=list)
    deduction_lines: list[PayLine] = Field(default_factory=list)
