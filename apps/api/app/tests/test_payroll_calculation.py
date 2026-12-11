"""Working-day salary proration (CS-031): monthly amount ÷ (days in month − Sundays)."""

from datetime import date, timedelta

import pytest

from app.services.payroll_calculation import (
    calculate_month,
    eligible_working_days,
    reserved_alias,
    structure_for_month,
    tds_amount,
    totals,
    working_days,
)


def full_month(month: date, units: int = 0) -> dict[date, int]:
    day, result = month, {}
    while day.month == month.month:
        result[day] = units
        day += timedelta(days=1)
    return result


def test_thirty_one_day_month_with_five_sundays_uses_twenty_six_day_divisor():
    # August 2026: 31 days, Sundays on the 2nd, 9th, 16th, 23rd and 30th.
    month = date(2026, 8, 1)
    assert working_days(month) == 26
    loss = full_month(month)
    loss[date(2026, 8, 3)] = 4  # one full unpaid Monday
    loss[date(2026, 8, 4)] = 1  # one late quarter
    pay = calculate_month(month, month, None, {month: {"Basic": 2_600_000}}, loss)
    assert pay == {"Basic": 2_600_000 - 100_000 - 25_000}


@pytest.mark.parametrize(
    "month", [date(2026, 8, 1), date(2026, 11, 1), date(2024, 2, 1), date(2025, 2, 1)]
)
def test_full_month_without_loss_of_pay_is_exactly_the_monthly_salary(month):
    structure = {month: {"Basic": 1_234_567, "House rent allowance": 333_333}}
    assert calculate_month(month, month, None, structure, full_month(month)) == {
        "Basic": 1_234_567,
        "House rent allowance": 333_333,
    }


@pytest.mark.parametrize(("year", "working"), [(2024, 25), (2025, 24)])
def test_february_uses_its_own_working_days(year, working):
    month = date(year, 2, 1)
    assert working_days(month) == working
    monday = next(d for d in full_month(month) if d.weekday() == 0)
    loss = {**full_month(month), monday: 1}
    rates = {month: {"Basic": working * 10_000}}
    assert calculate_month(month, month, None, rates, loss) == {"Basic": working * 10_000 - 2_500}


def test_sundays_holidays_and_approved_leave_are_paid():
    # Holidays and approved leave carry no loss-of-pay units; Sundays sit outside
    # the divisor. None of them reduce pay.
    month = date(2026, 11, 1)
    loss = full_month(month)  # includes Sunday 1 Nov, a holiday and leave days at 0
    assert calculate_month(month, month, None, {month: {"Basic": 2_500_000}}, loss) == {
        "Basic": 2_500_000
    }


def test_late_marks_follow_the_attendance_loss_units():
    month = date(2026, 11, 1)
    loss = full_month(month)
    # Fourth late mark = 1 day, fifth = half a day, sixth = a quarter (in lop_units).
    loss.update({date(2026, 11, 2): 4, date(2026, 11, 3): 2, date(2026, 11, 4): 1})
    pay = calculate_month(month, month, None, {month: {"Basic": 2_500_000}}, loss)
    assert pay == {"Basic": 2_500_000 - 175_000}


def test_mid_month_joiner_is_paid_for_working_days_in_the_window():
    # November 2026 has 25 working days; Monday 16 to Monday 30 holds 13 of them.
    month = date(2026, 11, 1)
    start = date(2026, 11, 16)
    assert eligible_working_days(month, start, date(2026, 11, 30)) == 13
    loss = {d: 0 for d in full_month(month) if d >= start}
    pay = calculate_month(month, start, None, {start: {"Basic": 2_500_000}}, loss)
    assert pay == {"Basic": 1_300_000}


def test_unpaid_sunday_units_still_reduce_pay_and_never_go_negative():
    month = date(2026, 11, 1)
    loss = {**full_month(month), date(2026, 11, 8): 4}
    assert calculate_month(month, month, None, {month: {"Basic": 2_500_000}}, loss) == {
        "Basic": 2_400_000
    }
    sunday_only = {date(2026, 11, 29): 4}
    sunday = date(2026, 11, 29)
    pay = calculate_month(month, sunday, sunday, {month: {"Basic": 100}}, sunday_only)
    assert pay == {"Basic": 0}


def test_effective_dates_partial_employment_and_half_up_rounding():
    month = date(2026, 11, 1)
    salary = {month: {"Basic": 30000}, date(2026, 11, 15): {"Basic": 60000, "Allowance": 15}}
    # Saturday 14 is a working day at the old rate; Sunday 15 is outside the divisor.
    assert calculate_month(month, date(2026, 11, 14), date(2026, 11, 15), salary, {}) == {
        "Basic": 1200,
        "Allowance": 0,
    }
    salary = {month: {"Basic": 25}, date(2026, 11, 16): {"Basic": 37}}
    # 12 days at 25 and 13 days at 37 over 25 working days: 781 / 25 = 31.24.
    assert calculate_month(month, month, None, salary, {}) == {"Basic": 31}
    assert structure_for_month(salary, month) == (date(2026, 11, 16), {"Basic": 37})


@pytest.mark.parametrize(
    "rates,loss", [({}, {}), ({"Basic": -1}, {}), ({"Basic": 200}, {date(2026, 11, 2): 5})]
)
def test_invalid_inputs_must_be_resolved(rates, loss):
    month = date(2026, 11, 1)
    with pytest.raises(ValueError):
        calculate_month(month, month, None, {month: rates}, loss)


def test_gross_statutory_deductions_tds_and_net():
    gross, deductions, net = totals(
        {"Basic": 2_000_000},
        {"award": 50_000},
        {"performance_bonus": 100_000, "petrol_allowance": 25_000},
        {"provident_fund": 180_000, "gratuity": 0, "professional_tax": 20_000, "tds": 999},
        tds_bps=1_000,
    )
    assert gross == 2_175_000
    assert deductions == {"provident_fund": 180_000, "professional_tax": 20_000, "tds": 217_500}
    assert net == 2_175_000 - 417_500
    assert tds_amount(12_345, 250) == 309  # 308.625 rounds half up
    _, _, negative = totals({"Basic": 10_000}, {}, {}, {"provident_fund": 20_000}, 0)
    assert negative == -10_000


@pytest.mark.parametrize(
    ("label", "alias"),
    [
        ("Petrol allowance", "petrol_allowance"),
        ("performance-bonus", "performance_bonus"),
        ("TDS", "tds"),
        ("Provident Fund", "provident_fund"),
        ("petrol_allowance", None),
        ("Arrears", None),
        ("Travel allowance", None),
    ],
)
def test_free_labels_cannot_shadow_structured_fields(label, alias):
    assert reserved_alias(label) == alias
