"""Calendar-day salary proration. All amounts are integer paise."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta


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
        for label, paise in components.items():
            if not label.strip() or type(paise) is not int or paise < 0:
                raise ValueError("Enter valid salary components in paise.")
            weighted[label] += paise * (4 - loss)
        day += timedelta(days=1)
    denominator = 4 * days
    return {label: (value + denominator // 2) // denominator for label, value in weighted.items()}
