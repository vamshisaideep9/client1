"""Round 4 payroll components without a database: allowances, ESI, GST, income tax,
advances and their recovery, payslip lines and the reviewed-row rules. Fictional data."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas.payment_runs import Candidate, SalaryInput, Selection
from app.schemas.payroll_components import SalaryAdvanceInput, StatutoryProfileInput
from app.services.attendance_codes import FIXED_CODES
from app.services.attendance_summary import monthly_summary, rate_periods
from app.services.pay_documents import payslip_lines
from app.services.payment_candidates import prorate, settle
from app.services.payment_runs import apply_selection
from app.services.payroll_calculation import (
    calculate_month,
    installments,
    rate_amount,
    recovery_due,
    reserved_alias,
    structure_component_problem,
    totals,
)
from app.services.statutory_profiles import mask_pan

MONTH = date(2026, 11, 1)  # 30 days, 5 Sundays: 25 working days


def full_month(month: date, units: int = 0) -> dict[date, int]:
    day, result = month, {}
    while day.month == month.month:
        result[day] = units
        day += timedelta(days=1)
    return result


def test_zero_activity_summary_includes_every_code():
    summary = monthly_summary(SimpleNamespace(days=[]), {}, {}, [], [], set())
    assert {row.code for row in summary} == {*FIXED_CODES, "CL", "SL", "LOP"}
    assert all(not row.dates and row.used == row.lop_units == 0 for row in summary)
    allowances = {row.code: row.allowance for row in summary}
    assert (allowances["LT"], allowances["EE"], allowances["P"]) == (3, 1, None)


def test_rate_terms_reconcile_midmonth_change_and_partial_employment():
    start, end = date(2026, 11, 4), date(2026, 11, 26)
    change = date(2026, 11, 15)
    rates = {MONTH: {"Basic": 2_500_000}, change: {"Basic": 3_100_000, "mobile_allowance": 50_000}}
    loss = {date(2026, 11, 9): 2, date(2026, 11, 17): 1}
    terms = rate_periods(MONTH, start, end, rates, loss)
    assert [(t.start, t.end) for t in terms["Basic"]] == [
        (start, change - timedelta(days=1)),
        (change, end),
    ]
    assert {
        key: (sum(t.monthly_paise * t.paid_quarters for t in group) + 50) // 100
        for key, group in terms.items()
    } == calculate_month(MONTH, start, end, rates, loss)


def test_structure_allowances_prorate_exactly_like_the_base_salary():
    structure = {
        MONTH: {
            "Basic": 2_500_000,
            "house_rent_allowance": 1_000_000,
            "mobile_allowance": 50_000,
            "petrol_allowance": 125_000,
        }
    }
    full = calculate_month(MONTH, MONTH, None, structure, full_month(MONTH))
    assert full == structure[MONTH]
    # One unpaid Monday (4 quarters) and one late quarter: 5 of the 100 quarters unpaid.
    loss = {**full_month(MONTH), date(2026, 11, 2): 4, date(2026, 11, 3): 1}
    pay = calculate_month(MONTH, MONTH, None, structure, loss)
    # paid = monthly x (100 - 5) / 100 quarters, half up.
    assert pay == {
        "Basic": 2_375_000,
        "house_rent_allowance": 950_000,
        "mobile_allowance": 47_500,
        "petrol_allowance": 118_750,
    }
    # The shared candidate helper gives the same figures the breakdown shows.
    fixed, issue = prorate(MONTH, MONTH, date(2026, 11, 30), structure, loss)
    assert fixed == pay and issue == ""
    _, missing = prorate(MONTH, MONTH, date(2026, 11, 30), structure, {MONTH: 0})
    assert missing == "Resolve missing attendance or loss-of-pay units."


def test_rate_lines_round_half_up_on_gross_without_the_advance():
    assert rate_amount(12_345, 250) == 309  # 308.625
    assert rate_amount(10_000, 75) == 75
    assert rate_amount(0, 75) == 0 and rate_amount(10_000, 0) == 0
    gross, deductions, net = totals(
        {"Basic": 2_000_000, "house_rent_allowance": 500_000},
        {"award": 100_000},
        {"performance_bonus": 33_333},
        {
            "provident_fund": 180_000,
            "professional_tax": 20_000,
            "income_tax": 150_000,
            # Computed lines from an earlier save are always derived again.
            "tds": 1,
            "gst": 2,
            "advance_recovery": 3,
        },
        1_000,
        advances={"adv-1": 1_000_000},
        recoveries={"adv-0": 250_000},
        esi_bps=75,
        gst_bps=1_800,
    )
    base = 2_633_333  # gross without the advance
    assert gross == base + 1_000_000
    assert deductions == {
        "provident_fund": 180_000,
        "professional_tax": 20_000,
        "income_tax": 150_000,
        "esi": 19_750,  # 0.75% of 26,333.33 = 197.4999... rounds to 197.50
        "tds": 263_333,  # 10% of 26,333.33
        "gst": 474_000,  # 18% of 26,333.33 = 4,739.9994
        "advance_recovery": 250_000,
    }
    assert net == gross - sum(deductions.values())


def test_esi_is_a_fixed_amount_unless_a_rate_applies():
    _, fixed, _ = totals({"Basic": 1_000_000}, {}, {}, {"esi": 7_500}, 0)
    assert fixed == {"esi": 7_500}
    _, rated, _ = totals({"Basic": 1_000_000}, {}, {}, {"esi": 7_500}, 0, esi_bps=100)
    assert rated == {"esi": 10_000}
    _, zero, net = totals({"Basic": 1_000_000}, {}, {}, {}, 0, esi_bps=0, gst_bps=0)
    assert zero == {} and net == 1_000_000


def test_advance_recovery_never_exceeds_the_outstanding_balance():
    assert recovery_due(400_000, 1_000_000) == 400_000
    assert recovery_due(400_000, 150_000) == 150_000
    assert recovery_due(400_000, 0) == 0
    assert installments(1_000_000, 400_000) == 3
    assert installments(1_000_000, 1_000_000) == 1
    outstanding, paid = 1_000_000, []
    while outstanding:
        due = recovery_due(400_000, outstanding)
        paid.append(due)
        outstanding -= due
    assert paid == [400_000, 400_000, 200_000] and sum(paid) == 1_000_000
    with pytest.raises(ValueError):
        installments(0, 1)


def test_structure_components_use_named_allowances_and_refuse_deductions():
    assert structure_component_problem("Basic") is None
    assert structure_component_problem("house_rent_allowance") is None
    assert structure_component_problem("Allowance") is None  # historical free label
    assert "named house rent allowance" in structure_component_problem("House Rent Allowance")
    assert "ESI" in structure_component_problem("esi")
    assert "Income Tax" in structure_component_problem("Income tax")
    assert structure_component_problem("Advance") is not None
    with pytest.raises(ValidationError):
        SalaryInput(staff_id=_uuid(), effective_from=MONTH, components={"Mobile allowance": 1})
    with pytest.raises(ValidationError):
        SalaryInput(
            staff_id=_uuid(), effective_from=MONTH, components={"Basic": 1}, esi_paise=1, esi_bps=1
        )
    ok = SalaryInput(
        staff_id=_uuid(),
        effective_from=MONTH,
        components={"Basic": 1, "mobile_allowance": 2},
        esi_bps=75,
        gst_bps=1_800,
    )
    assert ok.esi_bps == 75 and ok.gst_bps == 1_800


@pytest.mark.parametrize(
    ("label", "alias"),
    [
        ("Income tax", "income_tax"),
        ("GST", "gst"),
        ("ESI", "esi"),
        ("Advance recovery", "advance_recovery"),
        ("House rent allowance", "house_rent_allowance"),
        ("mobile-allowance", "mobile_allowance"),
        ("income_tax", None),
        ("Arrears", None),
    ],
)
def test_new_named_fields_cannot_be_imitated_by_free_labels(label, alias):
    assert reserved_alias(label) == alias


def _uuid():
    from uuid import uuid4

    return uuid4()


def candidate(**overrides) -> Candidate:
    data = {
        "key": "salary:demo",
        "recipient_id": _uuid(),
        "name": "Demo Telecaller",
        "amount_paise": 0,
        "role": "telecaller",
        "fixed": {"Basic": 1_000_000},
        "standard_deductions": {"provident_fund": 50_000},
    }
    data.update(overrides)
    return settle(Candidate(**data), {}, data["standard_deductions"], 0)


SALARY_RUN = SimpleNamespace(category="salary")


def test_petrol_and_other_special_allowances_apply_to_every_role():
    item = candidate()
    adjusted = apply_selection(
        SALARY_RUN,
        item,
        Selection(
            key=item.key,
            incentives={"petrol_allowance": 20_000, "house_rent_allowance": 30_000},
            deductions={"provident_fund": 50_000, "income_tax": 10_000},
            reason="November entries",
        ),
    )
    assert adjusted
    assert item.gross_paise == 1_050_000
    assert item.deductions == {"provident_fund": 50_000, "income_tax": 10_000}
    assert item.amount_paise == 990_000


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ({"deductions": {"gst": 1}}, "GST rate"),
        ({"deductions": {"advance_recovery": 1}}, "advance schedule"),
        ({"incentives": {"advance": 1}}, "advance schedule"),
        ({"deductions": {"esi": 1}, "esi_bps": 75}, "rate or an amount"),
        ({"deductions": {"Income tax": 1}}, "named income tax"),
        ({"incentives": {"esi": 1}}, "own section"),
    ],
)
def test_computed_and_scheduled_lines_cannot_be_entered_in_a_run(row, message):
    item = candidate()
    with pytest.raises(HTTPException) as refused:
        apply_selection(SALARY_RUN, item, Selection(key=item.key, reason="x", **row))
    assert refused.value.status_code == 409 and message in refused.value.detail


def test_rates_and_schedule_flow_through_a_reviewed_row():
    item = candidate(
        advances={"adv-1": 500_000},
        recoveries={"adv-0": 100_000},
        standard_esi_bps=75,
        standard_gst_bps=0,
    )
    item = settle(item, {}, item.standard_deductions, 0, 75, 0)
    assert item.deductions == {"provident_fund": 50_000, "esi": 7_500, "advance_recovery": 100_000}
    assert item.gross_paise == 1_500_000 and item.amount_paise == 1_342_500
    # Keeping the pre-filled values needs no reason; changing a rate does.
    assert not apply_selection(SALARY_RUN, item, Selection(key=item.key))
    assert apply_selection(SALARY_RUN, item, Selection(key=item.key, gst_bps=500, reason="x"))
    assert item.deductions["gst"] == 50_000  # 5% of 10,000 (the advance is excluded)


def test_payslip_lines_order_labels_and_special_allowance_group():
    snap = {
        "fixed": {"Basic": 2_375_000, "house_rent_allowance": 950_000},
        "actual": {"Basic": 2_500_000, "house_rent_allowance": 1_000_000},
        "earned_awards": {"award-1": 300_000},
        "incentives": {
            "house_rent_allowance": 10_000,
            "mobile_allowance": 50_000,
            "performance_bonus": 200_000,
            "allowance": 5_000,
            "Arrears": 1_000,
        },
        "advances": {"adv-1": 1_000_000},
        "deductions": {
            "provident_fund": 180_000,
            "gratuity": 10_000,
            "professional_tax": 20_000,
            "esi": 30_000,
            "tds": 300_000,
            "gst": 54_000,
            "income_tax": 25_000,
            "advance_recovery": 250_000,
            "Canteen": 500,
        },
        "tds_bps": 1_000,
        "esi_bps": 75,
        "gst_bps": 180,
    }
    earnings, deductions = payslip_lines(snap)
    assert [(x.key, x.label, x.paid, x.actual, x.group) for x in earnings] == [
        ("salary:Basic", "Basic", 2_375_000, 2_500_000, None),
        (
            "house_rent_allowance",
            "House Rent Allowance",
            960_000,
            1_000_000,
            "special_allowance",
        ),
        ("mobile_allowance", "Mobile Allowance", 50_000, None, "special_allowance"),
        ("performance_bonus", "Performance Bonus", 200_000, None, None),
        ("allowance", "Allowance", 5_000, None, None),
        ("contest_prize", "Contest Prize", 300_000, None, None),
        ("other:Arrears", "Arrears", 1_000, None, None),
        ("advance", "Advance", 1_000_000, None, None),
    ]
    assert [(x.key, x.label) for x in deductions] == [
        ("provident_fund", "Provident Fund"),
        ("gratuity", "Gratuity"),
        ("professional_tax", "Professional Tax"),
        ("esi", "ESI (0.75%)"),
        ("tds", "TDS (10%)"),
        ("gst", "GST (1.8%)"),
        ("income_tax", "Income Tax"),
        ("advance_recovery", "Advance Recovery"),
        ("other:Canteen", "Canteen"),
    ]
    # A legacy snapshot without the new keys still renders; a fixed ESI has no rate.
    legacy = {
        "fixed": {"Basic": 1},
        "earned_awards": {},
        "incentives": {},
        "deductions": {"tds": 1, "esi": 2},
    }
    _, legacy_deductions = payslip_lines(legacy)
    assert [x.label for x in legacy_deductions] == ["ESI", "TDS (0%)"]


def test_advance_schedule_validation():
    base = {
        "staff_id": _uuid(),
        "amount_paise": 1_000_000,
        "paid_month": "2026-11-01",
        "recovery_start_month": "2026-12-01",
        "installment_paise": 400_000,
        "note": "Medical advance",
    }
    assert SalaryAdvanceInput(**base).installment_paise == 400_000
    for change in (
        {"recovery_start_month": "2026-11-01"},
        {"paid_month": "2026-11-02"},
        {"installment_paise": 1_000_001},
        {"installment_paise": 1_000},  # 1,000 installments is beyond five years
        {"amount_paise": 0},
        {"note": "  "},
    ):
        with pytest.raises(ValidationError):
            SalaryAdvanceInput(**{**base, **change})


def test_pan_validation_and_masking():
    assert mask_pan("ABCDE1234F") == "ABCDE****F"
    assert StatutoryProfileInput(pan=" abcde1234f ").pan == "ABCDE1234F"
    for bad in ("ABCD1234F", "ABCDE12345", "1BCDE1234F"):
        with pytest.raises(ValidationError):
            StatutoryProfileInput(pan=bad)
    with pytest.raises(ValidationError):
        StatutoryProfileInput(uan="12345")
    with pytest.raises(ValidationError):
        StatutoryProfileInput()
    cleared = StatutoryProfileInput(pan=None)
    assert cleared.model_fields_set == {"pan"} and cleared.pan is None
