"""Contest contracts (CS-027).

``ContestCriteria`` is the closed, versioned grammar stored in
``contests.criteria``. Like ``AudienceRules`` it is never arbitrary JSON:
unknown keys, duplicate values, inverted ranges and dimensions that do not
belong to the contest's line or audience fail closed, on authoring and again
before scoring.

Targets are "at least" conditions, with one exception the product asked for:
a case or deal count may also carry an "at most" bound ("5 cases or fewer"),
but only beside an "at least" bound, because an at-most rule on its own would
reward doing less. Every populated target must be met to qualify.

Always-on eligibility, not expressed in the grammar: an active account and
profile on the contest's line (an Agent's line, a Telecaller or Employee
assigned to it or to both lines, or a team on it).

The models check each value on its own. Rules that compare values
(``criteria_issues``, ``definition_issues``) return every failure at the
request field it belongs to, so the authoring form can show it beside the
right input. ``services/contests.py`` refuses to store or advance a
definition with any issue, and ``checked_criteria`` re-checks stored criteria
before they are read or scored.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.models.contest import (
    ContestAudience,
    ContestFunding,
    ContestMetric,
    ContestPrizeKind,
    ContestStatus,
    ContestTeamMemberRole,
    ContestWinMode,
)
from app.models.property import PROPERTY_CATEGORY_BY_SUBTYPE, PropertySubtype
from app.schemas.field_issues import FieldIssue, Loc, unique_issues

CRITERIA_VERSION = 1
MAX_FILTER_VALUES = 50
MAX_COUNT_TARGET = 100_000
MAX_AMOUNT_PAISE = 10_000_000_000_000  # ₹1 lakh crore; bounds arithmetic only
MAX_PRIZE_PAISE = 1_000_000_000  # ₹1 crore per prize (matches the DB CHECK)
MAX_BUDGET_PAISE = 100_000_000_000  # ₹100 crore
MAX_DURATION_DAYS = 366
MAX_TOP_N = 100
MAX_SELF_FUNDED_TEAMS = 20  # matches ck_contests_funding_shape

LoanStage = Literal["submitted", "sanctioned", "disbursed"]
DealStage = Literal["site_visit_done", "booked", "agreement_signed", "closed"]
PropertyCategoryValue = Literal["houses", "apartments", "villas", "plots", "commercial"]
PropertySubtypeValue = Literal[
    "individual_house",
    "standalone_apartment",
    "gated_community_apartment",
    "villa",
    "locked_space",
    "unlocked_space",
    "plot",
    "farmland",
    "agriland",
]
ListingIntentValue = Literal["sale", "rent"]
CityName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

CountTarget = Annotated[int, Field(ge=1, le=MAX_COUNT_TARGET)]
AmountPaise = Annotated[int, Field(ge=1, le=MAX_AMOUNT_PAISE)]
AmountBound = Annotated[int, Field(ge=0, le=MAX_AMOUNT_PAISE)]


def _unique(values: list) -> list:
    if len(values) != len(set(values)):
        raise ValueError("Contest filter values must be unique.")
    return values


class _CaseTargets(BaseModel):
    """Count and total targets shared by the loan and real-estate blocks."""

    model_config = ConfigDict(extra="forbid")

    count_at_least: CountTarget | None = None
    count_at_most: CountTarget | None = None


class LoanCriteria(_CaseTargets):
    """Which loan cases count, at which stage, and the case targets.

    A case's true amount is read live at the counted stage: the requested
    amount when submitted, the sanctioned amount once sanctioned or disbursed.
    """

    loan_type_ids: list[UUID] = Field(default_factory=list, max_length=MAX_FILTER_VALUES)
    bank_ids: list[UUID] = Field(default_factory=list, max_length=MAX_FILTER_VALUES)
    case_amount_min_paise: AmountBound | None = None
    case_amount_max_paise: AmountPaise | None = None
    counted_stage: LoanStage
    amount_at_least_paise: AmountPaise | None = None

    @field_validator("loan_type_ids", "bank_ids")
    @classmethod
    def values_are_unique(cls, values: list[UUID]) -> list[UUID]:
        return _unique(values)

    @property
    def has_target(self) -> bool:
        return self.count_at_least is not None or self.amount_at_least_paise is not None


class RealEstateCriteria(_CaseTargets):
    """Which property deals count, at which stage, and the deal targets.

    A deal's true value is its quoted price, or the listing price until a
    price is quoted (quotes start at booking).
    """

    property_categories: list[PropertyCategoryValue] = Field(default_factory=list, max_length=5)
    property_subtypes: list[PropertySubtypeValue] = Field(default_factory=list, max_length=9)
    listing_intents: list[ListingIntentValue] = Field(default_factory=list, max_length=2)
    cities: list[CityName] = Field(default_factory=list, max_length=MAX_FILTER_VALUES)
    deal_value_min_paise: AmountBound | None = None
    deal_value_max_paise: AmountPaise | None = None
    counted_stage: DealStage
    value_at_least_paise: AmountPaise | None = None

    @field_validator("property_categories", "property_subtypes", "listing_intents")
    @classmethod
    def values_are_unique(cls, values: list[str]) -> list[str]:
        return _unique(values)

    @field_validator("cities")
    @classmethod
    def cities_are_unique(cls, values: list[str]) -> list[str]:
        if len({value.casefold() for value in values}) != len(values):
            raise ValueError("Contest filter values must be unique.")
        return values

    @property
    def has_target(self) -> bool:
        return self.count_at_least is not None or self.value_at_least_paise is not None


class ActivityCriteria(BaseModel):
    """Staff activity targets inside the contest window.

    Telecallers: calls logged, connect rate (with a minimum number of calls),
    follow-ups kept on time, site visits completed on leads they hold.
    Employees: tasks completed, tasks completed on time, site visits completed
    (property-visit tasks). Site visits exist on the real-estate line only.
    """

    model_config = ConfigDict(extra="forbid")

    calls_logged_at_least: CountTarget | None = None
    connect_rate_at_least_percent: Annotated[int, Field(ge=1, le=100)] | None = None
    connect_rate_min_calls: CountTarget | None = None
    follow_ups_on_time_at_least: CountTarget | None = None
    tasks_completed_at_least: CountTarget | None = None
    tasks_on_time_at_least: CountTarget | None = None
    site_visits_completed_at_least: CountTarget | None = None

    @property
    def populated(self) -> set[str]:
        return {
            name
            for name in (
                "calls_logged_at_least",
                "connect_rate_at_least_percent",
                "follow_ups_on_time_at_least",
                "tasks_completed_at_least",
                "tasks_on_time_at_least",
                "site_visits_completed_at_least",
            )
            if getattr(self, name) is not None
        }


class EligibilityCriteria(BaseModel):
    """Who may take part, beyond the always-on active-profile and line rule."""

    model_config = ConfigDict(extra="forbid")

    min_tenure_days: Annotated[int, Field(ge=0, le=3650)] = 0
    kyc_verified: bool = False


class ContestCriteria(BaseModel):
    """Version 1 of the contest criteria grammar."""

    model_config = ConfigDict(extra="forbid")

    version: Literal[1] = CRITERIA_VERSION
    loans: LoanCriteria | None = None
    real_estate: RealEstateCriteria | None = None
    activity: ActivityCriteria | None = None
    eligibility: EligibilityCriteria = Field(default_factory=EligibilityCriteria)

    @model_validator(mode="before")
    @classmethod
    def requires_explicit_version(cls, data: object) -> object:
        if isinstance(data, dict) and "version" not in data:
            raise ValueError("Contest criteria require an explicit version.")
        return data

    @property
    def business(self) -> LoanCriteria | RealEstateCriteria | None:
        return self.loans or self.real_estate

    @property
    def has_target(self) -> bool:
        business = self.business
        return bool((business is not None and business.has_target) or self.activity is not None)


# Which activity targets each staff role can be measured on.
TELECALLER_ACTIVITY = frozenset(
    {
        "calls_logged_at_least",
        "connect_rate_at_least_percent",
        "follow_ups_on_time_at_least",
        "site_visits_completed_at_least",
    }
)
EMPLOYEE_ACTIVITY = frozenset(
    {"tasks_completed_at_least", "tasks_on_time_at_least", "site_visits_completed_at_least"}
)
_ACTIVITY_METRIC_TARGET = {
    ContestMetric.CALLS_LOGGED: "calls_logged_at_least",
    ContestMetric.FOLLOW_UPS_ON_TIME: "follow_ups_on_time_at_least",
    ContestMetric.TASKS_COMPLETED: "tasks_completed_at_least",
    ContestMetric.TASKS_ON_TIME: "tasks_on_time_at_least",
    ContestMetric.SITE_VISITS_COMPLETED: "site_visits_completed_at_least",
}


def participant_role(audience: str, team_member_role: str | None) -> str:
    """The person role whose work is scored: the audience, or a team's members."""
    if audience == ContestAudience.TEAM:
        return team_member_role or ""
    return audience


def _case_target_issues(block: _CaseTargets, loc: Loc) -> list[FieldIssue]:
    if block.count_at_most is None:
        return []
    if block.count_at_least is None:
        # Product decision (CS-027): "N or fewer" alone rewards doing less.
        return [
            FieldIssue(
                (*loc, "count_at_most"),
                "An at-most case count needs an at-least case count as well.",
            )
        ]
    if block.count_at_most < block.count_at_least:
        return [
            FieldIssue(
                (*loc, "count_at_most"), "The at-most case count is below the at-least case count."
            )
        ]
    return []


def criteria_issues(criteria: ContestCriteria) -> list[FieldIssue]:
    """Rules inside the criteria grammar, each at its field under ``criteria``."""
    issues: list[FieldIssue] = []
    if criteria.loans is not None and criteria.real_estate is not None:
        issues.append(
            FieldIssue(
                ("criteria", "real_estate"),
                "A contest counts loan cases or property deals, not both.",
            )
        )
    if (loans := criteria.loans) is not None:
        loc: Loc = ("criteria", "loans")
        if (
            loans.case_amount_min_paise is not None
            and loans.case_amount_max_paise is not None
            and loans.case_amount_max_paise < loans.case_amount_min_paise
        ):
            issues.append(
                FieldIssue(
                    (*loc, "case_amount_max_paise"),
                    "The per-case maximum amount is below the minimum.",
                )
            )
        issues += _case_target_issues(loans, loc)
    if (deals := criteria.real_estate) is not None:
        loc = ("criteria", "real_estate")
        if (
            deals.deal_value_min_paise is not None
            and deals.deal_value_max_paise is not None
            and deals.deal_value_max_paise < deals.deal_value_min_paise
        ):
            issues.append(
                FieldIssue(
                    (*loc, "deal_value_max_paise"),
                    "The per-deal maximum value is below the minimum.",
                )
            )
        if deals.property_categories and any(
            PROPERTY_CATEGORY_BY_SUBTYPE[PropertySubtype(subtype)].value
            not in deals.property_categories
            for subtype in deals.property_subtypes
        ):
            issues.append(
                FieldIssue(
                    (*loc, "property_subtypes"),
                    "A property type does not belong to a chosen category.",
                )
            )
        issues += _case_target_issues(deals, loc)
    if (activity := criteria.activity) is not None:
        loc = ("criteria", "activity")
        rate, min_calls = activity.connect_rate_at_least_percent, activity.connect_rate_min_calls
        if rate is not None and min_calls is None:
            issues.append(
                FieldIssue(
                    (*loc, "connect_rate_min_calls"),
                    "A connect-rate target needs a minimum number of calls.",
                )
            )
        elif rate is None and min_calls is not None:
            issues.append(
                FieldIssue(
                    (*loc, "connect_rate_min_calls"),
                    "A minimum number of calls applies only with a connect-rate target.",
                )
            )
        if not activity.populated:
            issues.append(
                FieldIssue(loc, "Add at least one activity target or remove the activity section.")
            )
    return issues


def checked_criteria(data: object) -> ContestCriteria:
    """Stored criteria, re-parsed and re-checked; fails closed (ValueError)."""
    criteria = ContestCriteria.model_validate(data)
    if issues := criteria_issues(criteria):
        raise ValueError(" ".join(issue.message for issue in unique_issues(issues)))
    return criteria


def criteria_fit_issues(
    *,
    business_line: str,
    audience: str,
    team_member_role: str | None,
    metric: str,
    criteria: ContestCriteria,
    win_mode: str,
) -> list[FieldIssue]:
    """Rules between a contest's line, audience, metric and its criteria."""
    role = participant_role(audience, team_member_role)
    issues: list[FieldIssue] = []

    if criteria.loans is not None and business_line != "loans":
        issues.append(
            FieldIssue(("criteria", "loans"), "Loan case conditions apply only to a Loans contest.")
        )
    if criteria.real_estate is not None and business_line != "real_estate":
        issues.append(
            FieldIssue(
                ("criteria", "real_estate"),
                "Property deal conditions apply only to a Real estate contest.",
            )
        )

    if role == "agent":
        if criteria.business is None:
            block = "loans" if business_line == "loans" else "real_estate"
            issues.append(
                FieldIssue(
                    ("criteria", block), "An Agent contest counts loan cases or property deals."
                )
            )
        if criteria.activity is not None:
            issues.append(
                FieldIssue(
                    ("criteria", "activity"),
                    "Activity targets apply to Telecallers and Employees only.",
                )
            )
    if criteria.eligibility.kyc_verified and role != "agent":
        issues.append(
            FieldIssue(
                ("criteria", "eligibility", "kyc_verified"),
                "The KYC condition applies to Agent contests only.",
            )
        )

    # A team without a member role is reported at team_member_role; the
    # role-specific rules below wait until the role is known.
    allowed = TELECALLER_ACTIVITY if role == "telecaller" else EMPLOYEE_ACTIVITY
    if (activity := criteria.activity) is not None and role not in ("agent", ""):
        label = "Telecallers" if role == "employee" else "Employees"
        issues += [
            FieldIssue(
                ("criteria", "activity", name), f"This activity target applies to {label} only."
            )
            for name in ActivityCriteria.model_fields
            if name in activity.populated - allowed
        ]
    if (
        criteria.activity is not None
        and criteria.activity.site_visits_completed_at_least is not None
        and business_line != "real_estate"
    ):
        issues.append(
            FieldIssue(
                ("criteria", "activity", "site_visits_completed_at_least"),
                "Site visit targets apply to Real estate contests only.",
            )
        )

    if metric in (ContestMetric.CASES, ContestMetric.AMOUNT):
        if criteria.business is None:
            issues.append(
                FieldIssue(
                    ("metric",), "Ranking by cases or amount needs loan case or deal conditions."
                )
            )
    elif role:
        target = _ACTIVITY_METRIC_TARGET[ContestMetric(metric)]
        if role == "agent" or target not in allowed:
            issues.append(
                FieldIssue(("metric",), "That ranking metric does not apply to this audience.")
            )
        elif metric == ContestMetric.SITE_VISITS_COMPLETED and business_line != "real_estate":
            issues.append(
                FieldIssue(("metric",), "Site visit targets apply to Real estate contests only.")
            )

    if win_mode == ContestWinMode.THRESHOLD and not criteria.has_target:
        issues.append(
            FieldIssue(
                ("win_mode",), "Everyone-who-hits-the-target contests need at least one target."
            )
        )
    return issues


class ContestItemPrize(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    details: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    estimated_value_paise: Annotated[int, Field(ge=1, le=MAX_PRIZE_PAISE)] | None = None


class ContestScheduleAndPrize(BaseModel):
    start_time: time = time.min
    end_time: time = time(23, 59)
    prize_kind: ContestPrizeKind = ContestPrizeKind.CASH
    item_prize: ContestItemPrize | None = None
    manager_item_prize: ContestItemPrize | None = None
    member_item_prize: ContestItemPrize | None = None

    @field_validator("start_time", "end_time")
    @classmethod
    def local_minute(cls, value: time) -> time:
        if value.tzinfo is not None or value.second or value.microsecond:
            raise ValueError("Use an IST time at minute precision, without an offset.")
        return value


class ContestDefinition(ContestScheduleAndPrize):
    """What a Sub Admin authors. Shared by create and full update."""

    # Parsing checks each value; definition_issues() checks how they fit
    # together, and the service refuses a definition with any issue.

    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
    description: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None
    ) = None
    terms: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] | None = None
    business_line: Literal["loans", "real_estate"]
    audience: ContestAudience
    team_member_role: ContestTeamMemberRole | None = None
    metric: ContestMetric
    criteria: ContestCriteria
    win_mode: ContestWinMode
    top_n: Annotated[int, Field(ge=1, le=MAX_TOP_N)] | None = None
    prize_paise: Annotated[int, Field(ge=1, le=MAX_PRIZE_PAISE)] | None = None
    manager_prize_paise: Annotated[int, Field(ge=0, le=MAX_PRIZE_PAISE)] | None = None
    member_prize_paise: Annotated[int, Field(ge=0, le=MAX_PRIZE_PAISE)] | None = None
    member_min_contribution: Annotated[int, Field(ge=1, le=MAX_AMOUNT_PAISE)] | None = None
    budget_cap_paise: Annotated[int, Field(ge=1, le=MAX_BUDGET_PAISE)] | None = None
    starts_on: date
    ends_on: date
    # Round 6: a Team Manager's self-funded contest names some of their own
    # teams. Whether the author may use it, and manages every team, is decided
    # by the service from live records, never from this request.
    funding: ContestFunding = ContestFunding.COMPANY
    team_ids: Annotated[list[UUID], Field(max_length=MAX_SELF_FUNDED_TEAMS)] | None = None

    @field_validator("team_ids")
    @classmethod
    def distinct_teams(cls, value: list[UUID] | None) -> list[UUID] | None:
        return None if value is None else list(dict.fromkeys(value))


_CASH_FIELDS = ("prize_paise", "manager_prize_paise", "member_prize_paise", "budget_cap_paise")
_ITEM_FIELDS = ("item_prize", "manager_item_prize", "member_item_prize")
_TEAM_CASH_FIELDS = ("manager_prize_paise", "member_prize_paise", "member_min_contribution")


def _shape_issues(definition: ContestDefinition) -> list[FieldIssue]:
    issues: list[FieldIssue] = []
    team = definition.audience == ContestAudience.TEAM
    if team and definition.team_member_role is None:
        issues.append(
            FieldIssue(("team_member_role",), "Choose the member role for a team contest.")
        )
    elif not team and definition.team_member_role is not None:
        issues.append(
            FieldIssue(("team_member_role",), "A member role applies to team contests only.")
        )
    top_n_mode = definition.win_mode == ContestWinMode.TOP_N
    if top_n_mode and definition.top_n is None:
        issues.append(FieldIssue(("top_n",), "Set how many winners for a top-N contest."))
    elif not top_n_mode and definition.top_n is not None:
        issues.append(FieldIssue(("top_n",), "Set how many winners only for a top-N contest."))
    return issues


def _item_prize_issues(definition: ContestDefinition) -> list[FieldIssue]:
    issues = [
        FieldIssue((name,), "Cash amounts and budget caps apply to cash prizes only.")
        for name in _CASH_FIELDS
        if getattr(definition, name) is not None
    ]
    if definition.audience == ContestAudience.TEAM:
        if definition.item_prize:
            issues.append(
                FieldIssue(
                    ("item_prize",), "A team contest has a manager item, a member item or both."
                )
            )
        if not (definition.manager_item_prize or definition.member_item_prize):
            issues.append(
                FieldIssue(("manager_item_prize",), "Set an item for the manager, members or both.")
            )
    else:
        if not definition.item_prize:
            issues.append(FieldIssue(("item_prize",), "Set an item for each individual winner."))
        issues += [
            FieldIssue((name,), "Manager and member items apply to team contests only.")
            for name in ("manager_item_prize", "member_item_prize")
            if getattr(definition, name)
        ]
    if definition.member_item_prize and definition.member_min_contribution is None:
        issues.append(
            FieldIssue(
                ("member_min_contribution",),
                "A member item needs a minimum contribution per member.",
            )
        )
    elif not definition.member_item_prize and definition.member_min_contribution is not None:
        issues.append(
            FieldIssue(
                ("member_min_contribution",),
                "A minimum contribution applies only with a member prize.",
            )
        )
    return issues


def _cash_prize_issues(definition: ContestDefinition) -> list[FieldIssue]:
    issues = [
        FieldIssue((name,), "Item details apply to item prizes only.")
        for name in _ITEM_FIELDS
        if getattr(definition, name)
    ]
    smallest_win: int | None
    if definition.audience == ContestAudience.TEAM:
        if definition.prize_paise is not None:
            issues.append(
                FieldIssue(
                    ("prize_paise",), "A team contest pays a manager prize and a member prize."
                )
            )
        manager, member = definition.manager_prize_paise, definition.member_prize_paise
        issues += [
            FieldIssue((name,), "Set the manager prize and the member prize (either may be 0).")
            for name, value in (("manager_prize_paise", manager), ("member_prize_paise", member))
            if value is None
        ]
        minimum = definition.member_min_contribution
        if member is not None and member > 0 and minimum is None:
            issues.append(
                FieldIssue(
                    ("member_min_contribution",),
                    "A member prize needs a minimum contribution per member.",
                )
            )
        elif member == 0 and minimum is not None:
            issues.append(
                FieldIssue(
                    ("member_min_contribution",),
                    "A minimum contribution applies only with a member prize.",
                )
            )
        smallest_win = None if manager is None or member is None else manager + member
        if smallest_win is not None and smallest_win <= 0:
            issues.append(
                FieldIssue(
                    ("manager_prize_paise",), "A team contest needs a manager or member prize."
                )
            )
    else:
        if definition.prize_paise is None:
            issues.append(FieldIssue(("prize_paise",), "Set the prize for each winner."))
        issues += [
            FieldIssue((name,), "Manager and member prizes apply to team contests only.")
            for name in _TEAM_CASH_FIELDS
            if getattr(definition, name) is not None
        ]
        smallest_win = definition.prize_paise
    cap = definition.budget_cap_paise
    if cap is not None and smallest_win and cap < smallest_win:
        issues.append(FieldIssue(("budget_cap_paise",), "The budget cap is below a single prize."))
    return issues


def _window_issues(definition: ContestDefinition) -> list[FieldIssue]:
    issues: list[FieldIssue] = []
    if definition.ends_on < definition.starts_on:
        issues.append(FieldIssue(("ends_on",), "The end date is before the start date."))
    elif definition.ends_on == definition.starts_on and definition.end_time < definition.start_time:
        issues.append(FieldIssue(("end_time",), "The end time is before the start time."))
    if (definition.ends_on - definition.starts_on).days > MAX_DURATION_DAYS:
        issues.append(FieldIssue(("ends_on",), "A contest can run for at most 366 days."))
    return issues


SELF_FUNDED_NO_CASH = "A self-funded contest has no cash prize or budget cap."


def _funding_issues(definition: ContestDefinition) -> list[FieldIssue]:
    """The shape of a self-funded contest (ck_contests_funding_shape): a team
    contest with an item for each member who reaches the minimum, no money
    anywhere, and some of the organiser's teams. Listed first so each message
    is the one shown at its field."""
    if definition.funding != ContestFunding.SELF:
        if definition.team_ids is not None:
            return [FieldIssue(("team_ids",), "Teams are chosen only for a self-funded contest.")]
        return []
    issues: list[FieldIssue] = []
    if definition.audience != ContestAudience.TEAM:
        issues.append(FieldIssue(("audience",), "A self-funded contest is for your own teams."))
    if definition.prize_kind != ContestPrizeKind.ITEM:
        issues.append(
            FieldIssue(
                ("prize_kind",),
                "A self-funded contest has item prizes only, such as a team lunch.",
            )
        )
    issues += [
        FieldIssue((name,), SELF_FUNDED_NO_CASH)
        for name in _CASH_FIELDS
        if getattr(definition, name) is not None
    ]
    if definition.manager_item_prize:
        issues.append(
            FieldIssue(
                ("manager_item_prize",),
                "You run these teams, so a self-funded contest has no manager prize.",
            )
        )
    member_item = definition.member_item_prize
    if definition.prize_kind == ContestPrizeKind.ITEM and not member_item:
        issues.append(
            FieldIssue(
                ("member_item_prize",), "Name the item each member wins, such as a team lunch."
            )
        )
    elif member_item and member_item.estimated_value_paise is not None:
        issues.append(
            FieldIssue(
                ("member_item_prize", "estimated_value_paise"),
                "Leave out the value: the company pays nothing for a self-funded contest.",
            )
        )
    if not definition.team_ids:
        issues.append(FieldIssue(("team_ids",), "Choose at least one of your teams."))
    return issues


def definition_issues(definition: ContestDefinition) -> list[FieldIssue]:
    """Every rule that compares a definition's values, each at the request
    field it belongs to (``loc`` without the ``body`` prefix). Empty when the
    definition may be stored."""
    funding = _funding_issues(definition)
    if definition.funding == ContestFunding.SELF and definition.prize_kind != ContestPrizeKind.ITEM:
        # The cash rules would only add noise beside "item prizes only".
        prizes: list[FieldIssue] = []
    elif definition.prize_kind == ContestPrizeKind.ITEM:
        prizes = _item_prize_issues(definition)
    else:
        prizes = _cash_prize_issues(definition)
    return unique_issues(
        [
            *funding,
            *_shape_issues(definition),
            *_window_issues(definition),
            *prizes,
            *criteria_issues(definition.criteria),
            *criteria_fit_issues(
                business_line=definition.business_line,
                audience=definition.audience.value,
                team_member_role=(
                    definition.team_member_role.value if definition.team_member_role else None
                ),
                metric=definition.metric.value,
                criteria=definition.criteria,
                win_mode=definition.win_mode.value,
            ),
        ]
    )


class ContestAdminUpdate(ContestDefinition):
    expected_version: Annotated[int, Field(ge=1)]


class ContestCancel(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class ContestReject(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class ContestPrizeMarkPaid(BaseModel):
    """How a staff prize was paid (for example "November payroll"). No
    personal or bank details."""

    reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]

    @field_validator("reference")
    @classmethod
    def no_long_numbers(cls, value: str) -> str:
        # Security review: keep account, phone and ID numbers out of a record
        # Admins and auditors read; seven or more digits in a row is refused.
        if re.search(r"\d{7,}", value):
            raise ValueError("Leave out account, phone or ID numbers.")
        return value


class ContestPrizePayoutResponse(BaseModel):
    payout_id: UUID


class ContestResultPayment(BaseModel):
    result_id: UUID
    payment_status: str
    paid_marked_at: datetime | None
    paid_reference: str | None


class ContestTeamRead(BaseModel):
    """One team of a self-funded contest (name only)."""

    id: UUID
    name: str


class ContestAuthoringTeam(ContestTeamRead):
    business_line: Literal["loans", "real_estate"]
    member_role: ContestTeamMemberRole


class ContestAuthoringOptions(BaseModel):
    """What the caller may author, from their live records: a Team Manager
    sees the unarchived teams they manage on the departments they hold the
    assignment for, and may self-fund a contest for them. ``company_funding``
    is false for a scoped Sub Admin, who authors self-funded contests only."""

    company_funding: bool
    self_funding: bool
    teams: list[ContestAuthoringTeam]


class ContestRead(ContestScheduleAndPrize):
    id: UUID
    title: str
    description: str | None
    terms: str | None
    business_line: Literal["loans", "real_estate"]
    audience: ContestAudience
    team_member_role: ContestTeamMemberRole | None
    metric: ContestMetric
    criteria: ContestCriteria
    win_mode: ContestWinMode
    top_n: int | None
    prize_paise: int | None
    manager_prize_paise: int | None
    member_prize_paise: int | None
    member_min_contribution: int | None
    budget_cap_paise: int | None
    starts_on: date
    ends_on: date
    funding: ContestFunding
    team_ids: list[UUID] | None
    # The self-funded contest's teams that still exist, by name.
    teams: list[ContestTeamRead]
    # The Team Manager who pays for a self-funded contest; null for company.
    funded_by_name: str | None
    status: ContestStatus
    created_by_uuid: UUID
    created_by_name: str | None
    is_mine: bool
    submitted_at: datetime | None
    checker_name: str | None
    reviewed_at: datetime | None
    review_note: str | None
    live_at: datetime | None
    ended_at: datetime | None
    finalized_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class ContestListResponse(BaseModel):
    contests: list[ContestRead]
    total: int


class ContestProgress(BaseModel):
    """Achieved numbers for the populated targets (absent ones are null)."""

    count: int | None = None
    amount_paise: int | None = None
    calls_logged: int | None = None
    connect_rate_percent: int | None = None
    follow_ups_on_time: int | None = None
    tasks_completed: int | None = None
    tasks_on_time: int | None = None
    site_visits_completed: int | None = None


ContestRole = Literal["participant", "team_member", "team_manager"]


class MyStanding(BaseModel):
    """The caller's own standing (or their team's, for a manager)."""

    rank: int | None
    metric_value: int
    progress: ContestProgress
    qualified: bool
    won: bool | None = None
    prize_paise: int | None = None
    item_prize: ContestItemPrize | None = None
    payment_status: str | None = None
    excluded_reason: str | None = None


class LeaderboardEntry(BaseModel):
    """Display name, rank and achieved value only. A name or amount the Admin
    hides from this role is null for everyone but the caller."""

    rank: int | None
    name: str | None
    achieved: int | None
    qualified: bool
    is_me: bool


class TeamMemberStanding(BaseModel):
    name: str
    metric_value: int
    progress: ContestProgress
    meets_member_minimum: bool | None
    won: bool | None = None
    prize_paise: int | None = None
    item_prize: ContestItemPrize | None = None
    payment_status: str | None = None
    is_me: bool = False


class TeamStanding(BaseModel):
    team_name: str
    rank: int | None
    metric_value: int
    progress: ContestProgress
    qualified: bool
    won: bool | None = None
    members: list[TeamMemberStanding]


class MyContestSummary(ContestScheduleAndPrize):
    id: UUID
    title: str
    business_line: Literal["loans", "real_estate"]
    audience: ContestAudience
    team_member_role: ContestTeamMemberRole | None
    metric: ContestMetric
    win_mode: ContestWinMode
    top_n: int | None
    prize_paise: int | None
    manager_prize_paise: int | None
    member_prize_paise: int | None
    member_min_contribution: int | None
    starts_on: date
    ends_on: date
    funding: ContestFunding
    funded_by_name: str | None
    status: ContestStatus
    my_role: ContestRole
    eligible: bool
    participants: int | None
    me: MyStanding | None


class MyContestListResponse(BaseModel):
    contests: list[MyContestSummary]


class MyContestDetail(MyContestSummary):
    description: str | None
    terms: str | None
    criteria: ContestCriteria
    budget_cap_paise: int | None
    computed_at: datetime | None
    leaderboard: list[LeaderboardEntry]
    team: TeamStanding | None


class StandingRow(BaseModel):
    """One row of the Admin's full standings (names in full)."""

    result_id: UUID | None
    kind: str
    participant_type: Literal["agent", "staff", "team"]
    # Lets the Admin's prize payout dialog offer the Agent's saved destination.
    agent_profile_uuid: UUID | None = None
    name: str
    team_name: str | None
    rank: int | None
    metric_value: int
    achieved_count: int
    achieved_amount_paise: int
    progress: ContestProgress
    qualified: bool
    won: bool
    prize_paise: int
    item_prize: ContestItemPrize | None = None
    excluded_reason: str | None
    payment_status: str
    payout_uuid: UUID | None
    paid_reference: str | None
    paid_marked_at: datetime | None


class ContestStandingsResponse(BaseModel):
    contest: ContestRead
    source: Literal["live", "snapshot", "none"]
    computed_at: datetime | None
    rows: list[StandingRow]
    team_people: list[StandingRow]
    winners: int
    prize_total_paise: int
    paid_total_paise: int
