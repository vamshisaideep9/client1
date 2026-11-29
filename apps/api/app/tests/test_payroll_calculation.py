from datetime import date

import pytest

from app.services.payroll_calculation import calculate_month


@pytest.mark.parametrize(("year", "days"), [(2024, 29), (2025, 28)])
def test_february_uses_calendar_and_employee_rates(year, days):
    month = date(year, 2, 1)
    rates = {month: {"Basic": days * 10000, "HRA": days * 4000}}
    assert calculate_month(month, month, None, rates, {month: 1}) == {
        "Basic": days * 10000 - 2500,
        "HRA": days * 4000 - 1000,
    }


def test_effective_dates_partial_employment_and_half_up_rounding():
    month = date(2026, 11, 1)
    salary = {month: {"Basic": 30000}, date(2026, 11, 15): {"Basic": 60000, "Allowance": 15}}
    assert calculate_month(month, date(2026, 11, 14), date(2026, 11, 15), salary, {}) == {
        "Basic": 3000,
        "Allowance": 1,
    }


def test_each_component_rounded_after_daily_sum():
    month = date(2026, 11, 1)
    assert calculate_month(month, month, None, {month: {"Basic": 100}}, {}) == {"Basic": 100}


@pytest.mark.parametrize(
    "rates,loss", [({}, {}), ({"Basic": -1}, {}), ({"Basic": 200}, {date(2026, 11, 2): 5})]
)
def test_invalid_inputs_must_be_resolved(rates, loss):
    month = date(2026, 11, 1)
    with pytest.raises(ValueError):
        calculate_month(month, month, None, {month: rates}, loss)
