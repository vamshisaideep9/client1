from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class PayLine(BaseModel):
    key: str
    label: str
    paid: int
    # The salary-structure amount for a fixed component; null for variable pay.
    actual: int | None = None
    # "special_allowance" groups house rent, mobile and petrol on the payslip.
    group: str | None = None


class PayDocument(BaseModel):
    id: UUID
    kind: str
    title: str
    recipient: str
    department: str
    category: str
    month: date | None = None
    amount_paise: int
    status: str
    issued_at: datetime
    receipt_number: str = ""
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
    # Working days in the month (calendar days minus Sundays) and the working
    # days inside the employment window. ``lop_days`` is the unpaid quarter-days
    # as days and ``paid_days`` = ``payable_days`` - ``lop_days``.
    working_days: int = 0
    payable_days: int = 0
    lop_days: float = 0
    paid_days: float = 0
    tds_bps: int = 0
    gross_paise: int | None = None
    deductions_paise: int | None = None
    earning_lines: list[PayLine] = Field(default_factory=list)
    deduction_lines: list[PayLine] = Field(default_factory=list)
    # Round 4 statutory details for payslips, read from the staff member's
    # current statutory profile. PAN is only ever the masked ABCDE****F form.
    gender: str = ""
    date_of_birth: date | None = None
    work_location: str = ""
    pan_masked: str = ""
    uan: str = ""
    pf_number: str = ""
