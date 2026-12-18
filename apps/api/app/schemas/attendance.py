"""Attendance API contracts. Leave balances use whole half-day units."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    field_validator,
    model_serializer,
    model_validator,
)

from app.schemas.field_issues import FieldIssue, located_errors

AttendanceStatus = Literal[
    "checked_in",
    "present",
    "half_day",
    "short_day",
    "absent",
    "missing_checkout",
    "on_leave",
    "holiday",
    "week_off",
]
RequestStatus = Literal["pending", "approved", "rejected", "cancelled"]
# Attendance Regularization request types (client feedback round 5). A missed
# or wrong punch replaces the earlier punch correction: approval marks the day
# present and never changes its recorded punches. Correction rows from before
# round 5 keep ``kind="correction"`` and can still be decided and undone.
AttendanceAdjustment = Literal[
    "late_waiver", "early_exit", "on_duty", "holiday_work", "comp_off", "missed_punch"
]
LeaveSession = Literal["morning", "afternoon"]
AttendanceLeaveCode = Literal["CL", "SL"]
# The fixed day codes, in legend order (client feedback round 4). A day shows
# at most one of these; approved leave adds its own badge (CL, SL, LOP, ...).
# AL is a working day closed by the system at midnight: still an absence.
AttendanceCode = Literal["P", "HD", "LT", "EE", "SD", "A", "AL", "H", "SUN", "OD", "WOH", "CO"]
# Reserved unpaid leave type: never quota-checked, always a loss of pay.
LOP_LEAVE_TYPE = "lop"


class AttendanceLeaveBadge(BaseModel):
    """A badge for approved leave of any type: CL and SL as before, others a
    code of at most three letters derived from the leave type, with its
    full label."""

    code: Annotated[str, StringConstraints(min_length=1, max_length=3)]
    label: str


Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
LeaveType = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,31}$")]
LeaveUnits = Annotated[int, Field(ge=0, le=732)]
Weekday = Annotated[int, Field(ge=0, le=6)]
AttendanceLine = Literal["loans", "real_estate"]
# Roster filters (client feedback round 3).
AttendanceRole = Literal["telecaller", "employee", "sub_admin"]
SubAdminGroup = Literal["team_manager", "account_manager", "relationship_manager"]


class AttendanceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AttendanceMonthlyLeaveRule(AttendanceInput):
    accrual_units: Annotated[int, Field(gt=0, le=62)]
    carry_units: LeaveUnits = 0
    sandwich: bool = False
    certificate_after_days: Annotated[int, Field(ge=0, lt=31)] | None = None


def _quarter_days(value: int) -> int:
    if value not in (0, 1, 2, 4):
        raise ValueError("Choose none, ¼ day, ½ day or 1 day.")
    return value


# Loss of pay for one late login, in quarter days: none, ¼, ½ or 1 day.
LateQuarterDays = Annotated[int, AfterValidator(_quarter_days)]


class AttendanceLatePenaltyRule(AttendanceInput):
    """Loss of pay for unwaived late logins in a calendar month (client feedback
    round 6). The first ``free`` late logins cost nothing, the next ones cost
    ``steps`` in order, and every later one costs ``then``. Amounts are in
    quarter days. A late day takes the rule of the policy version in force on
    that day, while late logins are counted across the whole month."""

    free: int = 3
    steps: list[LateQuarterDays] = [4, 2]
    then: LateQuarterDays = 1

    @field_validator("free")
    @classmethod
    def free_logins(cls, value: int) -> int:
        if not 0 <= value <= 31:
            raise ValueError("Allow between 0 and 31 free late logins a month.")
        return value

    @field_validator("steps")
    @classmethod
    def step_count(cls, value: list[int]) -> list[int]:
        if len(value) > 5:
            raise ValueError("Set at most five stepped late logins.")
        return value

    @model_validator(mode="after")
    def canonical(self) -> "AttendanceLatePenaltyRule":
        # A last step costing the same as every later one changes nothing, so
        # the same rule is always stored, compared and described one way.
        while self.steps and self.steps[-1] == self.then:
            self.steps.pop()
        return self


class AttendancePolicyInput(AttendanceInput):
    shift_start_minute: Annotated[int, Field(ge=0, le=1439)]
    shift_minutes: Annotated[int, Field(ge=1, le=1440)]
    grace_minutes: Annotated[int, Field(ge=0, le=1440)]
    half_day_minutes: Annotated[int, Field(ge=1, le=1440)]
    full_day_minutes: Annotated[int, Field(ge=1, le=1440)]
    weekly_off: Annotated[list[Weekday], Field(max_length=6)]
    leave_quotas: Annotated[dict[LeaveType, LeaveUnits], Field(max_length=12)]
    session_clock: bool = False
    monthly_leave_rules: Annotated[
        dict[LeaveType, AttendanceMonthlyLeaveRule], Field(max_length=12)
    ] = Field(default_factory=dict)
    certificate_retention_days: Annotated[int, Field(ge=1, le=3660)] | None = None
    # Left out, a revision keeps the current version's rule.
    late_penalty_rule: AttendanceLatePenaltyRule = AttendanceLatePenaltyRule()

    @field_validator("leave_quotas", "monthly_leave_rules")
    @classmethod
    def reserve_loss_of_pay(cls, value: dict) -> dict:
        if LOP_LEAVE_TYPE in value:
            raise ValueError("The lop leave type is reserved for unpaid leave and has no quota.")
        return value

    @model_validator(mode="after")
    def check_thresholds(self):
        if self.monthly_leave_rules and (
            not self.session_clock
            or not self.monthly_leave_rules.keys() <= self.leave_quotas.keys()
        ):
            raise ValueError("Configure monthly rules for leave types in the session clock.")
        if (
            any(
                rule.certificate_after_days is not None
                for rule in self.monthly_leave_rules.values()
            )
            and self.certificate_retention_days is None
        ):
            raise ValueError("Set certificate retention before requiring a certificate.")
        if not self.half_day_minutes <= self.full_day_minutes <= self.shift_minutes:
            raise ValueError("Half-day and full-day thresholds must fit the shift duration.")
        if self.grace_minutes > self.shift_minutes:
            raise ValueError("Grace minutes must fit the shift duration.")
        if len(set(self.weekly_off)) != len(self.weekly_off):
            raise ValueError("Choose each weekly day off once.")
        if self.session_clock and (
            self.shift_start_minute != 570
            or self.shift_minutes != 540
            or self.grace_minutes != 15
            or self.weekly_off != [6]
        ):
            raise ValueError("The session clock uses 9:30–18:30 IST and Sunday weekly off.")
        return self


class AttendancePolicyRead(AttendancePolicyInput):
    model_config = ConfigDict(from_attributes=True)
    version: int
    effective_from: date

    @classmethod
    def reserve_loss_of_pay(cls, value: dict) -> dict:
        """Replaces the input check: a stored policy is shown as it was saved."""
        return value


class AttendancePolicyState(BaseModel):
    active: AttendancePolicyRead | None
    scheduled: AttendancePolicyRead | None
    can_configure_leave_rules: bool = False


HolidayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class AttendanceHolidayInput(AttendanceInput):
    name: HolidayName
    # Repeat on this month and day every year from this date on.
    repeat_yearly: bool = False


class AttendanceHolidayRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    day: date
    name: HolidayName
    # Null for a holiday on every line.
    business_line: AttendanceLine | None = None
    # Set on an occurrence of a yearly holiday series.
    recurring_id: UUID | None = None
    repeats_yearly: bool = False
    starts_on: date | None = None
    ends_on: date | None = None


class AttendanceEmploymentInput(AttendanceInput):
    start_day: Annotated[date, Field(ge=date(2000, 1, 1), le=date(9998, 12, 31))]
    end_day: Annotated[date, Field(le=date(9998, 12, 31))] | None = None
    business_line: AttendanceLine
    reviewer_id: UUID | None = None
    expected_version: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_day is not None and self.end_day < self.start_day:
            raise ValueError("The end date must be on or after the start date.")
        return self


class AttendanceEmploymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    staff_profile_id: UUID
    start_day: date
    end_day: date | None
    business_line: AttendanceLine
    reviewer_id: UUID | None
    version: int


class AttendanceDayRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    staff_profile_id: UUID
    day: date
    policy_version: int
    status: AttendanceStatus
    source: Literal["clock", "rollover", "leave", "correction"]
    original_check_in: datetime | None
    original_check_out: datetime | None
    check_in: datetime | None
    check_out: datetime | None
    worked_minutes: int
    late: bool
    leave_units: int
    system_check_out: datetime | None = None
    calendar_status: Literal["absent", "holiday", "week_off"] | None = None
    morning_covered: bool | None = None
    afternoon_covered: bool | None = None
    early_exit: bool = False
    lop_units: int | None = None
    adjustments: list[AttendanceAdjustment] = Field(default_factory=list)
    leave_sessions: list[LeaveSession] = Field(default_factory=list)
    leave_codes: list[AttendanceLeaveCode] = Field(default_factory=list)
    leave_badges: list[AttendanceLeaveBadge] = Field(default_factory=list)
    # The day's code: its fixed code (an AttendanceCode), else its first leave
    # badge, else null (an open login). ``codes`` lists every code the day
    # shows, fixed code first; the code filters match any of them.
    code: str | None = None
    codes: list[str] = Field(default_factory=list)

    @field_validator("adjustments", "leave_sessions", mode="before")
    @classmethod
    def adjustment_names(cls, value):
        return sorted(value) if isinstance(value, dict) else value


class AttendanceLeaveInput(AttendanceInput):
    start_day: date
    end_day: date
    leave_type: LeaveType
    half_day: bool
    reason: Reason
    leave_session: LeaveSession | None = None

    @model_validator(mode="after")
    def valid_period(self):
        if not 0 <= (self.end_day - self.start_day).days <= 30:
            raise located_errors(
                [FieldIssue(("end_day",), "Choose a leave period of one to 31 days.")]
            )
        if self.half_day and self.end_day != self.start_day:
            raise located_errors(
                [FieldIssue(("half_day",), "Half-day leave must be within one day.")]
            )
        if self.leave_session and not self.half_day:
            raise located_errors(
                [FieldIssue(("leave_session",), "Choose a session only for half-day leave.")]
            )
        return self


class AttendanceAdjustmentInput(AttendanceInput):
    day: date
    adjustment_type: AttendanceAdjustment
    reason: Reason
    # Comp-off only: the day off, within 30 days after ``day`` and a scheduled
    # working day. Defaults to the next scheduled working day.
    end_day: date | None = None

    @model_validator(mode="after")
    def comp_off_date(self):
        if self.end_day is None:
            return self
        if self.adjustment_type != "comp_off":
            raise located_errors(
                [FieldIssue(("end_day",), "Choose a comp-off date only for a comp-off request.")]
            )
        if not 0 < (self.end_day - self.day).days <= 30:
            raise located_errors(
                [
                    FieldIssue(
                        ("end_day",), "Choose a comp-off date within 30 days after the day worked."
                    )
                ]
            )
        return self


class AttendanceDecisionInput(AttendanceInput):
    status: Literal["approved", "rejected", "cancelled"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    expected_decisions: Annotated[int, Field(ge=0)]
    stage: Literal["recommendation", "decision"] = "decision"


class AttendanceDecisionRead(BaseModel):
    status: RequestStatus
    actor_id: UUID
    actor_role: str
    at: datetime
    note: str
    stage: Literal["recommendation", "decision"] | None = None


class AttendanceRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    staff_profile_id: UUID
    kind: Literal["leave", "correction", "adjustment"]
    status: RequestStatus
    start_day: date
    end_day: date
    reason: str
    leave_type: LeaveType | None
    half_day: bool
    requested_check_in: datetime | None
    requested_check_out: datetime | None
    approved_units: dict[str, int]
    decisions: list[AttendanceDecisionRead]
    created_at: datetime
    two_stage: bool = False
    adjustment_type: AttendanceAdjustment | None = None
    leave_session: LeaveSession | None = None
    certificate_required: bool = False


class AttendanceReviewRead(BaseModel):
    request: AttendanceRequestRead
    action: Literal[
        "recommendation", "decision", "awaiting_recommendation", "awaiting_admin", "read_only"
    ]


class AttendanceBalance(BaseModel):
    leave_type: LeaveType
    allocated_units: int
    used_units: int
    month: date | None = None
    # False for loss-of-pay leave: always available, never balance-checked,
    # and every unit is unpaid (``allocated_units`` is 0).
    paid: bool = True

    @model_serializer(mode="wrap")
    def serialize_period(self, handler: SerializerFunctionWrapHandler):
        result = handler(self)
        if self.month is None:
            result.pop("month", None)
        return result


class AttendanceCodeRead(BaseModel):
    code: AttendanceCode
    label: str


class AttendanceLeaveTypeRead(BaseModel):
    """A leave type with its badge. ``paid`` is false only for loss-of-pay."""

    leave_type: LeaveType
    code: Annotated[str, StringConstraints(min_length=1, max_length=3)]
    label: str
    paid: bool


class AttendanceCodesRead(BaseModel):
    """Every code the roster ``code`` filter accepts: the fixed codes in
    legend order and the leave types with their badges."""

    codes: list[AttendanceCodeRead]
    leave_types: list[AttendanceLeaveTypeRead]


class MyAttendanceRead(BaseModel):
    payroll_line: AttendanceLine | None = None
    employment_start: date | None = None
    employment_end: date | None = None
    policy: AttendancePolicyRead | None
    server_time: datetime
    work_day: date
    today: AttendanceDayRead | None
    days: list[AttendanceDayRead]
    holidays: list[AttendanceHolidayRead]
    requests: list[AttendanceRequestRead]
    balance_year: int
    balances: list[AttendanceBalance]
    # Leave types the staff member can request today: the paid (quota) types,
    # then loss-of-pay when the session clock is active.
    leave_types: list[AttendanceLeaveTypeRead] = Field(default_factory=list)
    # Days in this month whose approved work on a holiday can still become a
    # comp-off (full shift, no comp-off yet, none pending).
    comp_off_days: list[date] = Field(default_factory=list)


class AttendanceRosterMember(BaseModel):
    staff_profile_id: UUID
    name: str
    staff_code: str
    role: AttendanceRole
    # Attendance employment line, else the staff line ("both" for dual-line).
    department: Literal["loans", "real_estate", "both"] | None = None
    # The member's product specialty, if any.
    product_id: UUID | None = None
    # Active Sub Admin groups (Team Manager, Account Manager, Relationship Manager).
    sub_admin_groups: list[SubAdminGroup] = Field(default_factory=list)


class AttendanceRosterRead(BaseModel):
    configured: bool
    members: list[AttendanceRosterMember]
    days: list[AttendanceDayRead]
    total: int


class AttendanceInboxRead(BaseModel):
    requests: list[AttendanceRequestRead]
    total: int


class AttendanceMonthAction(AttendanceInput):
    expected_version: Annotated[int, Field(ge=0)]
    note: Reason


class AttendanceMonthTotal(BaseModel):
    business_line: AttendanceLine | None
    recorded_days: int
    worked_minutes: int
    leave_units: int
    sandwich_units: int = 0
    lop_units: int
    late_days: int
    absences: int
    # Days closed by the system at midnight (code AL); a day without leave is
    # also one of the absences.
    auto_logouts: int = 0


class AttendanceMonthRevisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    closed_at: datetime
    reopened_at: datetime | None
    totals: list[AttendanceMonthTotal]


class AttendanceMonthRead(BaseModel):
    month: date
    can_close: bool
    close_blocker: str | None = None
    totals: list[AttendanceMonthTotal]
    revisions: list[AttendanceMonthRevisionRead]
