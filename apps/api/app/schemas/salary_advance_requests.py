"""Staff salary advance requests (client feedback round 5, item 1)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.sub_admin_access import AccessLine

MAX_MONTHS = 12
Paise = Annotated[int, Field(strict=True, ge=1, le=10_000_000_000)]
Months = Annotated[int, Field(strict=True, ge=1, le=MAX_MONTHS)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
AdvanceRequestStatus = Literal["pending", "approved", "rejected", "cancelled"]
# Why a staff member cannot ask for an advance right now.
AdvanceBlock = Literal[
    "not_staff", "no_salary", "not_on_payroll", "pending_request", "unrecovered_advance"
]


class AdvanceRequestInput(BaseModel):
    """An amount of at most one month's gross pay, repaid over 1-12 months."""

    model_config = ConfigDict(extra="forbid")

    amount_paise: Paise
    months: Months
    reason: Reason


class AdvanceRequestDecision(BaseModel):
    """Approve or reject. A rejection needs a note; an approval may carry one."""

    model_config = ConfigDict(extra="forbid")

    approve: Annotated[bool, Field(strict=True)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] = ""


class AdvanceEligibility(BaseModel):
    """Whether the caller can ask for an advance now, the limit and, if approved
    today, the payroll that would pay it and the month recovery would start."""

    eligible: bool
    blocked_reason: AdvanceBlock | None = None
    message: str = ""
    business_line: AccessLine | None = None
    # One month's gross pay from the salary structure in effect today (0 without one).
    limit_paise: int = 0
    max_months: int = MAX_MONTHS
    paid_month: date | None = None
    recovery_start_month: date | None = None


class AdvanceRequestRead(BaseModel):
    id: UUID
    staff_id: UUID
    name: str
    staff_code: str
    business_line: AccessLine
    amount_paise: int
    months: int
    # ceil(amount / months); the last installment is whatever is still outstanding.
    installment_paise: int
    installments: int
    limit_paise: int
    # The limit today (Account Manager queue only): null without a structure on this line.
    limit_now_paise: int | None = None
    reason: str
    status: AdvanceRequestStatus
    created_at: datetime
    # The caller made this request (an Account Manager never decides their own).
    mine: bool = False
    decided_by_name: str = ""
    decision_note: str = ""
    decided_at: datetime | None = None
    cancelled_at: datetime | None = None
    advance_id: UUID | None = None
    paid_month: date | None = None
    recovery_start_month: date | None = None
