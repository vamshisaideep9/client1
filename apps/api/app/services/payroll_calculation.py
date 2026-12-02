"""Working-day salary proration and payroll totals. All amounts are integer paise.

The per-day rate is the monthly amount divided by the month's working days
(calendar days minus Sundays). Sundays, holidays and approved leave are paid;
only unpaid quarter-days (``lop_units``) and non-Sunday days outside the
employment window reduce pay, so a full month with no loss of pay is exactly
the monthly structure.
"""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

SUNDAY = 6
# Structured payroll fields. Keys are stable API values; labels are display text.
INCENTIVE_KINDS = {
    "performance_bonus": "Performance Bonus",
    "allowance": "Allowance",
    "petrol_allowance": "Petrol Allowance",
}
OFFICER_ONLY_INCENTIVES = frozenset({"petrol_allowance"})
STATUTORY_DEDUCTIONS = {
    "provident_fund": "Provident Fund",
    "gratuity": "Gratuity",
    "professional_tax": "Professional Tax",
}
TDS_KEY = "tds"
RESERVED_KEYS = frozenset({*INCENTIVE_KINDS, *STATUTORY_DEDUCTIONS, TDS_KEY})
MAX_TDS_BPS = 10_000


def normalized_label(label: str) -> str:
    return "_".join(label.casefold().replace("-", " ").split())


def reserved_alias(label: str) -> str | None:
    """Return the structured key a free-text label imitates, if any.

    Free labels stay available for one-off adjustments, but they must not shadow
    a structured field (for example a "Petrol allowance" label for a Telecaller).
    """
    key = normalized_label(label)
    if label in RESERVED_KEYS:
        return None
    for reserved, display in (
        *INCENTIVE_KINDS.items(),
        *STATUTORY_DEDUCTIONS.items(),
        (TDS_KEY, "TDS"),
    ):
        if key in {reserved, normalized_label(display)}:
            return reserved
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


def tds_amount(gross: int, tds_bps: int) -> int:
    if gross <= 0 or tds_bps <= 0:
        return 0
    return (gross * tds_bps + 5_000) // 10_000


def totals(
    fixed: dict[str, int],
    awards: dict[str, int],
    incentives: dict[str, int],
    deductions: dict[str, int],
    tds_bps: int,
) -> tuple[int, dict[str, int], int]:
    """Gross, the complete deduction map (TDS included) and net pay."""
    gross = sum(fixed.values()) + sum(awards.values()) + sum(incentives.values())
    complete = {k: v for k, v in deductions.items() if k != TDS_KEY and v}
    if tax := tds_amount(gross, tds_bps):
        complete[TDS_KEY] = tax
    return gross, complete, gross - sum(complete.values())
