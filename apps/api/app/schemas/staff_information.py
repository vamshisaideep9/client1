from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from app.schemas.payroll_components import Gender, StatutoryProfileRead
from app.schemas.sub_admin_access import AccessLine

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
            raise ValueError("Enter a valid nominee date of birth.")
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
            raise ValueError("Marriage date must be today or earlier.")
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
