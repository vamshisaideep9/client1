"""CS-027 contest criteria grammar and definition rules (no database).

Values are checked when the body is parsed; rules that compare values return
``FieldIssue``s located at the request field the form shows them beside.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.contests import (
    ContestCriteria,
    ContestDefinition,
    checked_criteria,
    criteria_issues,
    definition_issues,
)
from app.schemas.field_issues import FieldIssue, validation_detail

START = date(2030, 1, 1)


def _definition(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "title": "Personal loan sprint",
        "business_line": "loans",
        "audience": "agent",
        "metric": "amount",
        "criteria": {
            "version": 1,
            "loans": {"counted_stage": "disbursed", "count_at_least": 1},
        },
        "win_mode": "threshold",
        "prize_paise": 1_000_00,
        "starts_on": START.isoformat(),
        "ends_on": (START + timedelta(days=30)).isoformat(),
    }
    body.update(overrides)
    return body


def _issues(**overrides: Any) -> list[FieldIssue]:
    return definition_issues(ContestDefinition.model_validate(_definition(**overrides)))


def _invalid(match: str, loc: tuple[str, ...], **overrides: Any) -> None:
    """The definition parses, and a rule matching ``match`` fails at ``loc``."""
    issues = _issues(**overrides)
    assert any(issue.loc == loc and re.search(match, issue.message) for issue in issues), issues


def test_reference_example_is_valid() -> None:
    """Personal loan, ₹50 lakh total, 5 cases or fewer (with an at-least)."""
    contest = ContestDefinition.model_validate(
        _definition(
            criteria={
                "version": 1,
                "loans": {
                    "loan_type_ids": ["0b6a1c2e-3d4f-4a5b-8c6d-7e8f9a0b1c2d"],
                    "counted_stage": "sanctioned",
                    "count_at_least": 1,
                    "count_at_most": 5,
                    "amount_at_least_paise": 50_00_000_00,
                },
                "eligibility": {"min_tenure_days": 30, "kyc_verified": True},
            }
        )
    )
    assert contest.criteria.loans is not None
    assert contest.criteria.loans.count_at_most == 5
    assert definition_issues(contest) == []


def test_at_most_requires_at_least() -> None:
    _invalid(
        "at-most case count needs an at-least",
        ("criteria", "loans", "count_at_most"),
        criteria={"version": 1, "loans": {"counted_stage": "disbursed", "count_at_most": 5}},
    )


def test_at_most_below_at_least_is_rejected() -> None:
    _invalid(
        "below the at-least",
        ("criteria", "real_estate", "count_at_most"),
        business_line="real_estate",
        criteria={
            "version": 1,
            "real_estate": {"counted_stage": "closed", "count_at_least": 6, "count_at_most": 5},
        },
    )


def test_inverted_amount_range_is_rejected() -> None:
    _invalid(
        "maximum amount is below",
        ("criteria", "loans", "case_amount_max_paise"),
        criteria={
            "version": 1,
            "loans": {
                "counted_stage": "disbursed",
                "count_at_least": 1,
                "case_amount_min_paise": 500,
                "case_amount_max_paise": 100,
            },
        },
    )
    _invalid(
        "maximum value is below",
        ("criteria", "real_estate", "deal_value_max_paise"),
        business_line="real_estate",
        criteria={
            "version": 1,
            "real_estate": {
                "counted_stage": "closed",
                "count_at_least": 1,
                "deal_value_min_paise": 500,
                "deal_value_max_paise": 100,
            },
        },
    )


def test_line_mismatched_dimensions_are_rejected() -> None:
    _invalid(
        "apply only to a Loans contest",
        ("criteria", "loans"),
        business_line="real_estate",
        criteria={"version": 1, "loans": {"counted_stage": "disbursed", "count_at_least": 1}},
    )
    _invalid(
        "apply only to a Real estate contest",
        ("criteria", "real_estate"),
        criteria={
            "version": 1,
            "real_estate": {"counted_stage": "closed", "count_at_least": 1},
        },
    )


def test_loans_and_real_estate_together_are_rejected() -> None:
    both = {
        "version": 1,
        "loans": {"counted_stage": "disbursed", "count_at_least": 1},
        "real_estate": {"counted_stage": "closed", "count_at_least": 1},
    }
    assert criteria_issues(ContestCriteria.model_validate(both)) == [
        FieldIssue(
            ("criteria", "real_estate"), "A contest counts loan cases or property deals, not both."
        )
    ]
    # Stored criteria fail closed before they are read or scored.
    with pytest.raises(ValueError, match="not both"):
        checked_criteria(both)


def test_unknown_keys_and_missing_version_fail_closed() -> None:
    with pytest.raises(ValidationError):
        ContestCriteria.model_validate({"version": 1, "anything": True})
    with pytest.raises(ValidationError, match="explicit version"):
        ContestCriteria.model_validate({"loans": {"counted_stage": "disbursed"}})
    with pytest.raises(ValidationError):
        ContestCriteria.model_validate({"version": 2})
    with pytest.raises(ValidationError):
        ContestCriteria.model_validate(
            {"version": 1, "loans": {"counted_stage": "approved", "count_at_least": 1}}
        )


def test_duplicate_filter_values_are_rejected() -> None:
    with pytest.raises(ValidationError, match="unique") as caught:
        ContestCriteria.model_validate(
            {
                "version": 1,
                "real_estate": {
                    "counted_stage": "closed",
                    "count_at_least": 1,
                    "cities": ["Hyderabad", "hyderabad"],
                },
            }
        )
    # A value-level rule already names its field.
    assert caught.value.errors()[0]["loc"] == ("real_estate", "cities")


def test_subtype_outside_chosen_category_is_rejected() -> None:
    criteria = {
        "version": 1,
        "real_estate": {
            "counted_stage": "closed",
            "count_at_least": 1,
            "property_categories": ["villas"],
            "property_subtypes": ["plot"],
        },
    }
    assert [issue.loc for issue in criteria_issues(ContestCriteria.model_validate(criteria))] == [
        ("criteria", "real_estate", "property_subtypes")
    ]
    with pytest.raises(ValueError, match="does not belong"):
        checked_criteria(criteria)


def test_agent_contest_needs_business_and_no_activity() -> None:
    _invalid(
        "counts loan cases or property deals",
        ("criteria", "loans"),
        metric="cases",
        criteria={"version": 1, "activity": {"calls_logged_at_least": 10}},
    )
    _invalid(
        "Telecallers and Employees only",
        ("criteria", "activity"),
        criteria={
            "version": 1,
            "loans": {"counted_stage": "disbursed", "count_at_least": 1},
            "activity": {"calls_logged_at_least": 10},
        },
    )


def test_activity_targets_follow_the_role() -> None:
    _invalid(
        "applies to Employees only",
        ("criteria", "activity", "tasks_completed_at_least"),
        audience="telecaller",
        metric="calls_logged",
        criteria={
            "version": 1,
            "activity": {"calls_logged_at_least": 3, "tasks_completed_at_least": 3},
        },
    )
    _invalid(
        "applies to Telecallers only",
        ("criteria", "activity", "calls_logged_at_least"),
        audience="employee",
        metric="tasks_completed",
        criteria={"version": 1, "activity": {"calls_logged_at_least": 3}},
    )
    _invalid(
        "Real estate contests only",
        ("criteria", "activity", "site_visits_completed_at_least"),
        audience="employee",
        metric="tasks_completed",
        criteria={"version": 1, "activity": {"site_visits_completed_at_least": 3}},
    )


def test_connect_rate_needs_minimum_calls() -> None:
    _invalid(
        "minimum number of calls",
        ("criteria", "activity", "connect_rate_min_calls"),
        audience="telecaller",
        metric="calls_logged",
        criteria={"version": 1, "activity": {"connect_rate_at_least_percent": 40}},
    )
    _invalid(
        "only with a connect-rate target",
        ("criteria", "activity", "connect_rate_min_calls"),
        audience="telecaller",
        metric="calls_logged",
        criteria={
            "version": 1,
            "activity": {"calls_logged_at_least": 3, "connect_rate_min_calls": 10},
        },
    )


def test_kyc_condition_is_for_agents_only() -> None:
    _invalid(
        "KYC condition",
        ("criteria", "eligibility", "kyc_verified"),
        audience="telecaller",
        metric="calls_logged",
        criteria={
            "version": 1,
            "activity": {"calls_logged_at_least": 10},
            "eligibility": {"kyc_verified": True},
        },
    )


def test_metric_must_fit_the_audience_and_criteria() -> None:
    _invalid("does not apply to this audience", ("metric",), metric="calls_logged")
    _invalid(
        "needs loan case or deal conditions",
        ("metric",),
        audience="telecaller",
        metric="cases",
        criteria={"version": 1, "activity": {"calls_logged_at_least": 10}},
    )


def test_threshold_mode_needs_a_target() -> None:
    _invalid(
        "need at least one target",
        ("win_mode",),
        criteria={"version": 1, "loans": {"counted_stage": "disbursed"}},
    )
    # A top-N contest may rank on the metric alone.
    assert (
        _issues(
            criteria={"version": 1, "loans": {"counted_stage": "disbursed"}},
            win_mode="top_n",
            top_n=3,
        )
        == []
    )


def test_top_n_shape() -> None:
    _invalid("how many winners", ("top_n",), win_mode="top_n")
    _invalid("how many winners", ("top_n",), top_n=3)


def test_team_prize_shape() -> None:
    team = {
        "audience": "team",
        "team_member_role": "telecaller",
        "metric": "calls_logged",
        "criteria": {"version": 1, "activity": {"calls_logged_at_least": 500}},
        "prize_paise": None,
        "manager_prize_paise": 5_000_00,
        "member_prize_paise": 1_000_00,
        "member_min_contribution": 50,
    }
    assert _issues(**team) == []
    _invalid(
        "minimum contribution per member",
        ("member_min_contribution",),
        **{**team, "member_min_contribution": None},
    )
    _invalid(
        "manager or member prize",
        ("manager_prize_paise",),
        **{
            **team,
            "manager_prize_paise": 0,
            "member_prize_paise": 0,
            "member_min_contribution": None,
        },
    )
    _invalid("member role", ("team_member_role",), **{**team, "team_member_role": None})
    _invalid("team contests only", ("member_prize_paise",), member_prize_paise=1_000_00)


def test_item_prize_shape() -> None:
    item = {"label": "Headphones"}
    _invalid(
        "apply to cash prizes only",
        ("budget_cap_paise",),
        prize_kind="item",
        item_prize=item,
        prize_paise=None,
        budget_cap_paise=5_000_00,
    )
    _invalid("each individual winner", ("item_prize",), prize_kind="item", prize_paise=None)
    _invalid("item prizes only", ("item_prize",), item_prize=item)


def test_budget_cap_below_one_prize_is_rejected() -> None:
    _invalid("below a single prize", ("budget_cap_paise",), budget_cap_paise=999_00)


def test_dates_are_ordered_and_bounded() -> None:
    _invalid("before the start date", ("ends_on",), ends_on=(START - timedelta(days=1)).isoformat())
    _invalid("at most 366 days", ("ends_on",), ends_on=(START + timedelta(days=400)).isoformat())
    _invalid(
        "end time is before the start time",
        ("end_time",),
        ends_on=START.isoformat(),
        start_time="10:00",
        end_time="09:59",
    )


def test_every_issue_is_returned_at_its_field() -> None:
    """One response carries every failed rule, each at its own field."""
    issues = _issues(
        ends_on=(START - timedelta(days=1)).isoformat(),
        top_n=3,
        budget_cap_paise=999_00,
        criteria={
            "version": 1,
            "loans": {
                "counted_stage": "disbursed",
                "count_at_least": 1,
                "case_amount_min_paise": 500,
                "case_amount_max_paise": 100,
            },
        },
    )
    assert [issue.loc for issue in issues] == [
        ("top_n",),
        ("ends_on",),
        ("budget_cap_paise",),
        ("criteria", "loans", "case_amount_max_paise"),
    ]
    assert validation_detail(issues)[0] == {
        "loc": ["body", "top_n"],
        "msg": "Set how many winners only for a top-N contest.",
        "type": "value_error",
    }
