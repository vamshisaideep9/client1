"""Admin staff overview (client feedback round 6, slice 5).

One read-only page of everything an Admin may already see about one staff
member, gathered from the existing reads. Masking is the source read's own:
the PAN is ``ABCDE****F``, Aadhaar only its last four digits, a bank account
its IFSC bank prefix and last four digits, a UPI ID only its handle. No KYC
document, document URL, personal contact record or nominee is included.

A section the person does not have (for example no payroll enrolment, or an
Admin, who is not on payroll) is null or an empty list, never an error. So is
a payroll section withheld from a delegated Admin without the payroll grant,
which ``payroll_hidden_sections`` names.
"""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.models.payout import PayoutDestination
from app.schemas.attendance import AttendanceBalance
from app.schemas.payroll_components import (
    AttendanceCodeSummary,
    SalaryAdvanceRead,
    StatutoryProfileRead,
)
from app.schemas.profile_metadata import ProfileTeamRead
from app.schemas.staff_information import MyHierarchy
from app.schemas.sub_admin_access import AccessLine

# The sections that need a payroll grant as well as the overview grant.
PayrollSection = Literal["statutory", "salary", "destination", "advances", "payslips"]


class StaffOverviewProfile(BaseModel):
    staff_id: UUID
    user_id: UUID
    first_name: str
    last_name: str
    staff_code: str
    role: Literal["admin", "sub_admin", "telecaller", "employee"]
    # "Main Admin", "Admin", "Sub Admin", "Telecaller" or "Officer".
    role_label: str
    designation: str | None = None
    # The staff profile's department; null for platform staff (Admins and Sub
    # Admins), "both" for dual-line staff.
    business_line: Literal["loans", "real_estate", "both"] | None = None
    # The department that pays them (attendance and payroll enrolment).
    payroll_department: AccessLine | None = None
    product_id: UUID | None = None
    product_label: str | None = None
    profile_status: Literal["active", "inactive", "pending", "suspended"]
    account_status: Literal["active", "suspended", "pending_password_reset", "soft_deleted"]
    # As Users & staff shows them. A delegated Admin, whose Users & staff
    # leaves staff accounts out, gets null with ``contact_hidden`` true.
    mobile: str | None = None
    email: EmailStr | None = None
    contact_hidden: bool = False
    date_of_joining: date | None = None
    employment_end: date | None = None
    account_created_at: datetime
    last_login_at: datetime | None = None


class StaffOverviewSalaryComponent(BaseModel):
    key: str
    label: str
    monthly_paise: int


class StaffOverviewSalary(BaseModel):
    """The salary structure in force today and its standing deductions."""

    effective_from: date
    business_line: AccessLine
    components: list[StaffOverviewSalaryComponent]
    monthly_gross_paise: int
    provident_fund_paise: int = 0
    gratuity_paise: int = 0
    professional_tax_paise: int = 0
    esi_paise: int = 0
    esi_bps: int = 0
    tds_bps: int = 0
    gst_bps: int = 0


class StaffOverviewDestination(BaseModel):
    """The payroll payment destination, masked as Finance sees it."""

    business_line: AccessLine
    method: PayoutDestination
    hint: str
    verified: bool


class StaffOverviewAttendance(BaseModel):
    """This IST month so far: the same figures as the attendance calculation."""

    month: date
    business_line: AccessLine | None = None
    working_days: int
    payable_days: int
    lop_days: float
    paid_days: float
    closed: bool = False
    issue: str = ""
    # Only the codes that occurred this month.
    codes: list[AttendanceCodeSummary] = Field(default_factory=list)


class StaffOverviewPayslip(BaseModel):
    """An issued payslip; ``run_id`` opens its payment run for an Admin."""

    id: UUID
    run_id: UUID
    month: date
    business_line: AccessLine
    net_paise: int
    gross_paise: int
    deductions_paise: int
    status: str
    issued_at: datetime


class StaffOverviewWorkLine(BaseModel):
    business_line: AccessLine
    count: int


class StaffOverviewWork(BaseModel):
    """Open work that stays with the person: leads for a Telecaller, tasks for
    an Officer, by the statuses a team manager sees and moves."""

    kind: Literal["leads", "tasks"]
    total: int
    by_department: list[StaffOverviewWorkLine] = Field(default_factory=list)


class StaffOverview(BaseModel):
    profile: StaffOverviewProfile
    # Teams the person belongs to or manages, each with its manager.
    teams: list[ProfileTeamRead] = Field(default_factory=list)
    hierarchy: MyHierarchy | None = None
    statutory: StatutoryProfileRead | None = None
    salary: StaffOverviewSalary | None = None
    destination: StaffOverviewDestination | None = None
    attendance: StaffOverviewAttendance | None = None
    leave: list[AttendanceBalance] = Field(default_factory=list)
    # Open advances first, then the most recent others (at most ten).
    advances: list[SalaryAdvanceRead] = Field(default_factory=list)
    # The most recent issued payslips (at most six).
    payslips: list[StaffOverviewPayslip] = Field(default_factory=list)
    work: StaffOverviewWork | None = None
    # Round 6 S6: the payroll sections withheld from a delegated Admin that
    # lacks, for one of this person's departments, the grant the matching
    # payroll page needs. A withheld section comes back null or empty (or
    # with only the departments the Admin may read); payroll_hidden says
    # whether any was withheld. Always false and empty for an unrestricted
    # Admin.
    payroll_hidden: bool = False
    payroll_hidden_sections: list[PayrollSection] = Field(default_factory=list)
