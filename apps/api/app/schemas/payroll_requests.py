"""Team payroll status and Team Manager amount requests (CS-033)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.sub_admin_access import AccessLine

RequestKind = Literal["performance_bonus", "allowance", "petrol_allowance"]
RequestStatus = Literal["pending", "accepted", "rejected", "cancelled"]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
Paise = Annotated[int, Field(strict=True, ge=1, le=10_000_000_000)]


def first_of_month(value: date) -> date:
    if value.day != 1:
        raise ValueError("Select the first day of a month.")
    return value


class PayrollRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staff_profile_id: UUID
    business_line: AccessLine
    month: date
    kind: RequestKind
    amount_paise: Paise
    note: Note

    @model_validator(mode="after")
    def check_month(self):
        first_of_month(self.month)
        return self


class PayrollRequestDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["accept", "reject"]
    # Accepting may change the amount; a changed amount or a rejection needs a note.
    amount_paise: Paise | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] = ""


class PayrollRequestRead(BaseModel):
    id: UUID
    staff_profile_id: UUID
    member_name: str
    staff_code: str
    role: str
    team_name: str = ""
    business_line: AccessLine
    month: date
    kind: RequestKind
    amount_paise: int
    note: str
    requested_by_name: str
    mine: bool = False
    status: RequestStatus
    approved_paise: int | None = None
    decided_by_name: str = ""
    decision_note: str = ""
    decided_at: datetime | None = None
    created_at: datetime


class TeamPayrollMember(BaseModel):
    staff_profile_id: UUID
    name: str
    staff_code: str
    role: str
    run_state: Literal["not_started", "draft", "submitted", "approved"] = "not_started"
    included: bool = False
    gross_paise: int | None = None
    net_paise: int | None = None
    transfer_status: str | None = None
    requests: list[PayrollRequestRead] = Field(default_factory=list)


class TeamPayrollTeam(BaseModel):
    id: UUID
    name: str
    business_line: AccessLine
    member_role: str
    can_request: bool
    members: list[TeamPayrollMember]


class TeamPayrollStatus(BaseModel):
    month: date
    teams: list[TeamPayrollTeam]
