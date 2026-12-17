"""Earnings statement periods, GST arithmetic and CSV without a database (round 4 slice 10)."""

import csv
import io
from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas.earnings_statements import StatementRow
from app.schemas.payment_runs import GstRateInput
from app.services import earnings_statements as statements
from app.services import tds
from app.services.pay_documents import income_lines

TODAY = date(2026, 12, 4)


def test_week_month_and_financial_year_bounds():
    assert statements.period_bounds("week", date(2026, 11, 30)) == (
        date(2026, 11, 30),
        date(2026, 12, 7),
    )
    assert statements.period_bounds("month", date(2026, 2, 1)) == (
        date(2026, 2, 1),
        date(2026, 3, 1),
    )
    # December rolls into the next calendar year.
    assert statements.period_bounds("month", date(2026, 12, 1)) == (
        date(2026, 12, 1),
        date(2027, 1, 1),
    )
    # The Indian financial year runs 1 April to 31 March.
    assert statements.period_bounds("year", date(2026, 4, 1)) == (
        date(2026, 4, 1),
        date(2027, 4, 1),
    )
    for period, start in (
        ("week", date(2026, 12, 1)),  # a Tuesday
        ("month", date(2026, 11, 2)),
        ("year", date(2026, 1, 1)),  # a calendar year is not a financial year
        ("quarter", date(2026, 4, 1)),
    ):
        with pytest.raises(ValueError):
            statements.period_bounds(period, start)


def test_labels_name_the_iso_week_the_month_and_the_financial_year():
    assert statements.period_label("week", date(2026, 11, 30)) == (
        "Week 49, 2026 (30 Nov 2026 – 6 Dec 2026)"
    )
    # ISO week 1 of 2026 starts in December 2025.
    assert statements.period_label("week", date(2025, 12, 29)) == (
        "Week 1, 2026 (29 Dec 2025 – 4 Jan 2026)"
    )
    assert statements.period_label("month", date(2026, 11, 1)) == "November 2026"
    assert statements.period_label("year", date(2026, 4, 1)) == "FY 2026-27"
    assert statements.financial_year_label(date(2099, 4, 1)) == "FY 2099-00"


def test_financial_year_rollover_in_april():
    # 31 March 2027 still belongs to FY 2026-27; 1 April 2027 starts FY 2027-28.
    first, end = statements.period_bounds("year", date(2026, 4, 1))
    assert first <= date(2027, 3, 31) < end
    assert date(2027, 4, 1) == end
    assert statements.period_label("year", end) == "FY 2027-28"


def test_validation_returns_422_for_misaligned_early_and_future_periods():
    for period, start, message in (
        ("week", date(2026, 12, 2), "Monday"),
        ("month", date(2026, 11, 15), "1st"),
        ("year", date(2026, 1, 1), "1 April"),
        ("month", date(1999, 12, 1), "2000"),
        ("month", date(2027, 1, 1), "not started"),
    ):
        with pytest.raises(HTTPException) as refused:
            statements.validate_period(period, start, TODAY)
        assert refused.value.status_code == 422
        assert message in refused.value.detail
    # The current period is allowed while it is in progress.
    assert statements.validate_period("week", date(2026, 11, 30), TODAY)[0] == date(2026, 11, 30)
    assert statements.validate_period("year", date(2026, 4, 1), TODAY)[1] == date(2027, 4, 1)


def test_ist_midnight_edges():
    low, high = statements.utc_window(date(2026, 11, 1), date(2026, 12, 1))
    assert low.astimezone(UTC) == datetime(2026, 10, 31, 18, 30, tzinfo=UTC)
    assert high.astimezone(UTC) == datetime(2026, 11, 30, 18, 30, tzinfo=UTC)
    # 23:59:59 IST on 31 October is still October; 00:00 IST on 1 November is not.
    assert statements.paid_on(datetime(2026, 10, 31, 18, 29, 59, tzinfo=UTC)) == date(2026, 10, 31)
    assert statements.paid_on(datetime(2026, 10, 31, 18, 30, tzinfo=UTC)) == date(2026, 11, 1)
    # A naive value is read as UTC.
    assert statements.paid_on(datetime(2026, 10, 31, 18, 30)) == date(2026, 11, 1)
    assert statements.today_ist(datetime(2026, 12, 3, 18, 30, tzinfo=UTC)) == date(2026, 12, 4)


def test_gst_split_rounds_half_up_in_paise_on_the_gross():
    split = tds.split(12_345, 250, 180)
    # TDS 2.5 % of 123.45 = 3.086… → 309 paise; GST 1.8 % = 2.2221 → 222 paise.
    assert (split.tds, split.gst, split.net) == (309, 222, 11_814)
    assert split.deductions == {"tds": 309, "gst": 222}
    assert tds.split(110, 0, 500).gst == 6  # 5.5 paise rounds half up
    assert tds.split(105, 0, 500).gst == 5  # 5.25 paise rounds down
    assert tds.split(3, 0, 5_000).gst == 2  # 1.5 paise rounds half up
    # No GST rate keeps the CS-034 split exactly as before.
    assert tds.split(100_000, 1_000) == tds.Withholding(gross=100_000, bps=1_000, tds=10_000)
    assert tds.split(100_000, 1_000).deductions == {"tds": 10_000}
    with pytest.raises(ValidationError):
        GstRateInput(rate_bps=200)  # a person's rate needs a reason
    with pytest.raises(ValidationError):
        GstRateInput(rate_bps=10_001, note="Too high")
    assert GstRateInput(rate_bps=None).rate_bps is None  # removal needs no reason


def test_receipts_show_gst_and_legacy_rows_read_as_no_gst():
    payout = SimpleNamespace(
        type="commission",
        amount_paise=88_000,
        gross_amount_paise=100_000,
        tds_paise=10_000,
        tds_bps=1_000,
        gst_paise=2_000,
        gst_bps=200,
    )
    lines = income_lines(payout)
    assert lines["deductions_paise"] == 12_000
    assert [(x.label, x.paid) for x in lines["deduction_lines"]] == [
        ("TDS (10%)", 10_000),
        ("GST (2%)", 2_000),
    ]
    legacy = SimpleNamespace(
        type="referral_bonus",
        amount_paise=9_000,
        gross_amount_paise=10_000,
        tds_paise=1_000,
        tds_bps=1_000,
    )
    assert income_lines(legacy)["deductions_paise"] == 1_000


def _row(category, paid_on, gross, tds_bps=0, tds_paise=0, gst_bps=0, gst_paise=0, refs=()):
    return StatementRow(
        payout_id=uuid4(),
        paid_on=paid_on,
        category=category,
        description=statements.ROW_LABELS[category],
        references=list(refs),
        receipt_reference="pout_test_fixture",
        gross_paise=gross,
        tds_bps=tds_bps,
        tds_paise=tds_paise,
        gst_bps=gst_bps,
        gst_paise=gst_paise,
        net_paise=gross - tds_paise - gst_paise,
    )


def _subject(role, name="Asha Rao", code="AG-0001"):
    return statements.Subject(
        user_id=UUID(int=7),
        name=name,
        role=role,
        code=code,
        line="loans",
        lines=["loans"],
    )


def test_agent_statement_totals_commission_contest_prize_tds_and_gst():
    rows = [
        _row("commission", date(2026, 11, 3), 100_000, 1_000, 10_000, 200, 2_000, ["LD-00000012"]),
        _row("commission", date(2026, 11, 9), 50_005, 500, 2_500, 200, 1_000),
        _row("contest_reward", date(2026, 11, 20), 25_000, 1_000, 2_500),
    ]
    doc = statements.assemble(
        _subject("agent"), "month", date(2026, 11, 1), date(2026, 12, 1), rows
    )
    assert doc.label == "November 2026" and doc.end == date(2026, 11, 30)
    assert [(g.category, len(g.rows), g.subtotal_paise) for g in doc.earnings] == [
        ("commission", 2, 150_005),
        ("contest_reward", 1, 25_000),
    ]
    assert [(d.label, d.paise) for d in doc.deductions] == [
        ("TDS (5%)", 2_500),
        ("TDS (10%)", 12_500),
        ("GST (2%)", 3_000),
    ]
    assert doc.total_earnings_paise == 175_005
    assert (doc.total_tds_paise, doc.total_gst_paise) == (15_000, 3_000)
    assert doc.total_deductions_paise == 18_000
    assert doc.net_paid_paise == 157_005 == doc.total_earnings_paise - doc.total_deductions_paise


def test_client_statement_always_shows_referral_and_contest_groups_and_zero_deductions():
    doc = statements.assemble(
        _subject("client", code="CL-0001"),
        "year",
        date(2026, 4, 1),
        date(2027, 4, 1),
        [_row("referral_bonus", date(2026, 6, 1), 30_000)],
    )
    assert [g.category for g in doc.earnings] == ["referral_bonus", "contest_reward"]
    assert [(d.key, d.label, d.bps, d.paise) for d in doc.deductions] == [
        ("tds", "TDS", None, 0),
        ("gst", "GST", None, 0),
    ]
    assert doc.label == "FY 2026-27" and doc.net_paid_paise == 30_000
    # Cashback appears only when the person was paid one.
    empty = statements.assemble(_subject("client"), "month", date(2026, 6, 1), date(2026, 7, 1), [])
    assert [g.category for g in empty.earnings] == ["referral_bonus", "contest_reward"]
    assert empty.total_earnings_paise == empty.net_paid_paise == 0


def test_csv_is_exact_and_neutralises_spreadsheet_formulas():
    rows = [
        _row("commission", date(2026, 11, 3), 100_000, 1_000, 10_000, 200, 2_000, ["LD-1"]),
        _row("contest_reward", date(2026, 11, 2), 50_005, refs=['=HYPERLINK("x")']),
    ]
    doc = statements.assemble(
        _subject("agent", name="=cmd|' /C calc'!A0", code="AG-../x"),
        "month",
        date(2026, 11, 1),
        date(2026, 12, 1),
        rows,
    )
    text = statements.csv_text(doc)
    assert text.startswith("\ufeff")
    table = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    assert table[1] == ["Name", "'=cmd|' /C calc'!A0"]
    header = table.index(
        [
            "Date",
            "Earning",
            "Reference",
            "Payment reference",
            "Gross income (INR)",
            "TDS rate (%)",
            "TDS (INR)",
            "GST rate (%)",
            "GST (INR)",
            "Net paid (INR)",
        ]
    )
    # Rows are in date order; amounts are exact rupees from paise.
    assert table[header + 1] == [
        "2026-11-02",
        "Contest prize",
        '\'=HYPERLINK("x")',
        "pout_test_fixture",
        "500.05",
        "0",
        "0.00",
        "0",
        "0.00",
        "500.05",
    ]
    assert table[header + 2][:2] == ["2026-11-03", "Commission"]
    assert table[header + 2][4:] == ["1000.00", "10", "100.00", "2", "20.00", "880.00"]
    assert ["Total earnings", "1500.05"] in table
    assert ["TDS (10%)", "100.00"] in table and ["GST (2%)", "20.00"] in table
    assert ["Total deductions", "120.00"] in table
    assert table[-1] == ["Net paid", "1380.05"]
    assert statements.csv_filename(doc) == "earnings-statement-AG-x-loans-month-2026-11-01.csv"


def test_rupees_are_exact():
    assert statements.rupees(1_234_505) == "12345.05"
    assert statements.rupees(5) == "0.05"
    assert statements.rupees(-5) == "-0.05"
    assert statements.rupees(0) == "0.00"
