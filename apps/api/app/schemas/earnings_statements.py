"""Agent and Client earnings statements (client feedback round 4, slice 10)."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

StatementPeriod = Literal["week", "month", "year"]
StatementCategory = Literal["commission", "referral_bonus", "contest_reward", "cashback"]
StatementRole = Literal["agent", "client"]
StatementLine = Literal["loans", "real_estate"]


class StatementRow(BaseModel):
    """One paid payout. Amounts are the figures recorded when it was authorized."""

    payout_id: UUID
    # The settlement date in India Standard Time.
    paid_on: date
    category: StatementCategory
    description: str
    # Lead and record references (LD-, LN-, RE-), the contest title or the
    # referred person's masked mobile; empty when none is linked.
    references: list[str] = Field(default_factory=list)
    receipt_reference: str
    gross_paise: int
    tds_bps: int
    tds_paise: int
    gst_bps: int
    gst_paise: int
    net_paise: int


class StatementGroup(BaseModel):
    category: StatementCategory
    label: str
    rows: list[StatementRow]
    subtotal_paise: int


class StatementDeduction(BaseModel):
    key: Literal["tds", "gst"]
    label: str
    # Null on the zero line shown when nothing of this kind was withheld.
    bps: int | None = None
    paise: int


class EarningsStatement(BaseModel):
    recipient_id: UUID
    recipient: str
    role: StatementRole
    code: str
    business_line: StatementLine
    # Every department the person holds an Agent or Client profile in.
    lines: list[StatementLine]
    period: StatementPeriod
    start: date
    # Inclusive last day of the period.
    end: date
    label: str
    generated_at: datetime
    earnings: list[StatementGroup]
    deductions: list[StatementDeduction]
    total_earnings_paise: int
    total_tds_paise: int
    total_gst_paise: int
    total_deductions_paise: int
    net_paid_paise: int


class StatementPerson(BaseModel):
    id: UUID
    name: str
    role: StatementRole
    code: str
