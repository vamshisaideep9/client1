"""Working-day salary proration and payroll totals. All amounts are integer paise.

The per-day rate is the monthly amount divided by the month's working days
(calendar days minus Sundays). Sundays, holidays and approved leave are paid;
only unpaid quarter-days (``lop_units``) and non-Sunday days outside the
employment window reduce pay, so a full month with no loss of pay is exactly
the monthly structure.

Round 4 (slice 8) payroll components:

* Special allowances (house rent, mobile, petrol) are named keys. On the salary
  structure they are standing monthly components and prorate exactly like the
  base salary; entered in a run they are that month's amount (not prorated). A
  payslip shows one line per category with both parts added.
* An advance is an earning in the month it is paid. It is a loan, not income, so
  it is excluded from the base that the TDS, ESI and GST rates apply to.
* ESI is a structure rate (basis points of that base) or a fixed amount; GST is a
  rate; income tax is a monthly amount; advance recovery is generated from the
  advance schedule and never exceeds the outstanding balance. No statutory rate is
  encoded here: every rate defaults to zero and is entered by the Account Manager.
"""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

SUNDAY = 6
# Structured payroll fields. Keys are stable API values; labels are display text.
SPECIAL_ALLOWANCES = {
    "house_rent_allowance": "House Rent Allowance",
    "mobile_allowance": "Mobile Allowance",
    "petrol_allowance": "Petrol Allowance",
}
INCENTIVE_KINDS = {
    "performance_bonus": "Performance Bonus",
    "allowance": "Allowance",
    **SPECIAL_ALLOWANCES,
}
STATUTORY_DEDUCTIONS = {
    "provident_fund": "Provident Fund",
    "gratuity": "Gratuity",
    "professional_tax": "Professional Tax",
}
TDS_KEY = "tds"
ESI_KEY = "esi"
GST_KEY = "gst"
INCOME_TAX_KEY = "income_tax"
ADVANCE_KEY = "advance"
ADVANCE_RECOVERY_KEY = "advance_recovery"
CONTEST_PRIZE_KEY = "contest_prize"
# Deductions an Account Manager enters as an amount (ESI only when no ESI rate applies).
ENTERED_DEDUCTIONS = {
    **STATUTORY_DEDUCTIONS,
    ESI_KEY: "ESI",
    INCOME_TAX_KEY: "Income Tax",
}
# Deductions the server always derives: the rates and the advance schedule.
COMPUTED_DEDUCTIONS = frozenset({TDS_KEY, GST_KEY, ADVANCE_RECOVERY_KEY})
DEDUCTION_LABELS = {
    **ENTERED_DEDUCTIONS,
    TDS_KEY: "TDS",
    GST_KEY: "GST",
    ADVANCE_RECOVERY_KEY: "Advance Recovery",
}
RESERVED_KEYS = frozenset({*INCENTIVE_KINDS, *DEDUCTION_LABELS, ADVANCE_KEY, CONTEST_PRIZE_KEY})
MAX_TDS_BPS = 10_000
MAX_RATE_BPS = 10_000


def normalized_label(label: str) -> str:
    return "_".join(label.casefold().replace("-", " ").split())


def reserved_alias(label: str) -> str | None:
    """Return the structured key a free-text label imitates, if any.

    Free labels stay available for one-off adjustments, but they must not shadow
    a structured field (for example an "Income tax" label instead of the named
    income tax deduction).
    """
    key = normalized_label(label)
    if label in RESERVED_KEYS:
        return None
    for reserved, display in (
        *INCENTIVE_KINDS.items(),
        *DEDUCTION_LABELS.items(),
        (ADVANCE_KEY, "Advance"),
        (CONTEST_PRIZE_KEY, "Contest Prize"),
    ):
        if key in {reserved, normalized_label(display)}:
            return reserved
    return None


def structure_component_problem(label: str) -> str | None:
    """Why a salary-structure component name is refused, or None.

    A structure may name the three special allowances by key (they then prorate
    like the base salary); a label imitating one must use the key. Deductions,
    the advance and the contest prize are never structure components. Other
    labels (including the historical "Allowance") stay free text.
    """
    if label in SPECIAL_ALLOWANCES:
        return None
    alias = label if label in RESERVED_KEYS else reserved_alias(label)
    if alias in SPECIAL_ALLOWANCES:
        return f"Use the named {SPECIAL_ALLOWANCES[alias].lower()} field instead of a label."
    if alias in DEDUCTION_LABELS or alias in (ADVANCE_KEY, CONTEST_PRIZE_KEY):
        name = DEDUCTION_LABELS.get(alias) or alias.replace("_", " ").capitalize()
        return f"{name} is not a salary structure component."
    return None


def working_days(month: date) -> int:
    days = monthrange(month.year, month.month)[1]
    return sum(1 for d in range(days) if (month + timedelta(days=d)).weekday() != SUNDAY)


def eligible_working_days(month: date, start: date, end: date) -> int:
    first = max(start, month)
    last = min(end, month.replace(day=monthrange(month.year, month.month)[1]))
    return sum(
        1 for d in range((last - first).days + 1) if (first + timedelta(days=d)).weekday() != SUNDAY
    )


def calculate_month(
    month: date,
    start: date,
    end: date | None,
    structures: dict[date, dict[str, int]],
    loss_by_day: dict[date, int],
) -> dict[str, int]:
    if month.day != 1 or (end and end < start):
        raise ValueError("Invalid employment or payroll dates.")
    days = monthrange(month.year, month.month)[1]
    through = min(month.replace(day=days), end or date.max)
    day = max(start, month)
    weighted = defaultdict(int)
    schedules = iter(sorted(structures.items()))
    upcoming = next(schedules, None)
    components = None
    while day <= through:
        while upcoming and upcoming[0] <= day:
            components = upcoming[1]
            upcoming = next(schedules, None)
        if not components:
            raise ValueError("Enter a salary structure covering the employment period.")
        loss = loss_by_day.get(day, 0)
        if type(loss) is not int or not 0 <= loss <= 4:
            raise ValueError("Resolve invalid loss-of-pay units.")
        sunday = day.weekday() == SUNDAY
        for label, paise in components.items():
            if not label.strip() or type(paise) is not int or paise < 0:
                raise ValueError("Enter valid salary components in paise.")
            # A working day pays its unlost quarters; a Sunday is outside the
            # divisor and only an unpaid quarter recorded on it reduces pay.
            weighted[label] += -paise * loss if sunday else paise * (4 - loss)
        day += timedelta(days=1)
    denominator = 4 * working_days(month)
    return {
        label: max(0, (value + denominator // 2) // denominator)
        for label, value in weighted.items()
    }


def structure_for_month(
    structures: dict[date, dict[str, int]], month: date, end: date | None = None
) -> tuple[date, dict[str, int]] | None:
    """The structure in force on the last employed day of the month."""
    last = month.replace(day=monthrange(month.year, month.month)[1])
    through = min(last, end) if end else last
    applicable = [(day, value) for day, value in sorted(structures.items()) if day <= through]
    return applicable[-1] if applicable else None


def rate_amount(base: int, bps: int) -> int:
    """``base`` × ``bps`` / 10,000 in paise, rounded half up; zero for no base or rate."""
    if base <= 0 or bps <= 0:
        return 0
    return (base * bps + 5_000) // 10_000


def tds_amount(gross: int, tds_bps: int) -> int:
    return rate_amount(gross, tds_bps)


def recovery_due(installment: int, outstanding: int) -> int:
    """This month's advance recovery: the installment, never more than what is owed."""
    if installment <= 0 or outstanding <= 0:
        return 0
    return min(installment, outstanding)


def installments(amount: int, installment: int) -> int:
    """How many monthly recoveries repay ``amount`` at ``installment`` (the last may be smaller)."""
    if amount <= 0 or installment <= 0:
        raise ValueError("Enter a positive advance and installment.")
    return -(-amount // installment)


def totals(
    fixed: dict[str, int],
    awards: dict[str, int],
    incentives: dict[str, int],
    deductions: dict[str, int],
    tds_bps: int,
    *,
    advances: dict[str, int] | None = None,
    recoveries: dict[str, int] | None = None,
    esi_bps: int = 0,
    gst_bps: int = 0,
) -> tuple[int, dict[str, int], int]:
    """Gross, the complete deduction map (computed lines included) and net pay.

    ``deductions`` may be a previously completed map: computed lines (TDS, GST,
    advance recovery, and ESI when an ESI rate applies) are always derived again.
    """
    advance = sum((advances or {}).values())
    gross = sum(fixed.values()) + sum(awards.values()) + sum(incentives.values()) + advance
    # An advance is a loan paid out, not income: rates apply to the rest of gross.
    base = gross - advance
    complete = {k: v for k, v in deductions.items() if k not in COMPUTED_DEDUCTIONS and v}
    if esi_bps:
        complete.pop(ESI_KEY, None)
        if esi := rate_amount(base, esi_bps):
            complete[ESI_KEY] = esi
    if tax := rate_amount(base, tds_bps):
        complete[TDS_KEY] = tax
    if gst := rate_amount(base, gst_bps):
        complete[GST_KEY] = gst
    if recovered := sum((recoveries or {}).values()):
        complete[ADVANCE_RECOVERY_KEY] = recovered
    return gross, complete, gross - sum(complete.values())
