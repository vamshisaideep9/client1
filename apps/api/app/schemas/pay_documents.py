from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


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
