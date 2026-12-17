from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from app.schemas.field_issues import FieldIssue, located_errors
from app.schemas.payroll_components import Gender, StatutoryProfileRead
from app.schemas.sub_admin_access import AccessLine, Assignment

MaritalStatus = Literal["single", "married", "divorced", "widowed"]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{10,15}$")]


def today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def completed_years(born: date, today: date) -> int:
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


class StaffNominee(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    date_of_birth: date
    relationship: Literal["spouse", "mother", "father", "brother", "son", "daughter"]
    gender: Gender

    @model_validator(mode="after")
    def validate_birth(self):
        if not date(1900, 1, 1) <= self.date_of_birth <= today_ist():
            raise located_errors(
                [FieldIssue(("date_of_birth",), "Enter a valid nominee date of birth.")]
            )
        return self


class StaffPersonalDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=0)
    personal_email: EmailStr | None = None
    mobile: Phone | None = None
    alternative_number: Phone | None = None
    marital_status: MaritalStatus | None = None
    marriage_date: date | None = None
    nominee: StaffNominee | None = None

    @model_validator(mode="after")
    def check_marriage(self):
        if self.marital_status != "married":
            self.marriage_date = None
        elif self.marriage_date and self.marriage_date > today_ist():
            raise located_errors(
                [FieldIssue(("marriage_date",), "Marriage date must be today or earlier.")]
            )
        return self


class StaffReportingLine(BaseModel):
    department: AccessLine
    team: str | None = None
    manager: str | None = None
    payment_hint: str | None = None


class MyStaffProfile(BaseModel):
    statutory: StatutoryProfileRead
    designation: str | None = None
    date_of_joining: date | None = None
    departments: list[StaffReportingLine]
    personal: StaffPersonalDetails
    nominee_age: int | None = None


# The job hierarchy carries display fields only: no contact details, pay or
# internal identifiers of anyone other than through their public staff code.
class HierarchyPerson(BaseModel):
    name: str
    role_label: str
    designation: str | None = None
    code: str


class HierarchyLevel(HierarchyPerson):
    """One person above the caller, e.g. "Team Manager" or "Main Admin"."""

    relation: str


class HierarchyTeam(BaseModel):
    name: str
    department: AccessLine
    member_role: Literal["telecaller", "employee"]
    members: list[HierarchyPerson]


class HierarchyAgent(BaseModel):
    name: str
    code: str


class HierarchySubAdmin(BaseModel):
    name: str
    code: str
    designation: str | None = None
    assignments: list[Assignment]


class HierarchyDepartment(BaseModel):
    """``department`` is null for a platform-wide position (Admins)."""

    department: AccessLine | None
    team: str | None
    chain: list[HierarchyLevel]  # nearest first, Main Admin last
    teams: list[HierarchyTeam]
    agents: list[HierarchyAgent]


class MyHierarchy(BaseModel):
    me: HierarchyPerson
    departments: list[HierarchyDepartment]
    sub_admins: list[HierarchySubAdmin]
