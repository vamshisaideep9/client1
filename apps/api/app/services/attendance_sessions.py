"""Working-session and loss-of-pay arithmetic for the IST attendance clock."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class SessionCoverage:
    morning: bool
    afternoon: bool
    minutes_worked: int
    late: bool
    early_exit: bool


def midnight_after(day: date) -> datetime:
    return datetime.combine(day + timedelta(days=1), time.min, IST)


def late_login(day: date, check_in: datetime) -> bool:
    return check_in >= datetime.combine(day, time(9, 46), IST)


def session_coverage(day: date, check_in: datetime, check_out: datetime) -> SessionCoverage:
    morning_start = datetime.combine(day, time(9, 30), IST)
    morning_end = datetime.combine(day, time(13, 30), IST)
    afternoon_start = datetime.combine(day, time(14, 30), IST)
    afternoon_end = datetime.combine(day, time(18, 30), IST)

    def minutes_in(start: datetime, end: datetime) -> int:
        overlap = min(end, check_out) - max(start, check_in)
        return max(0, int(overlap.total_seconds() // 60))

    return SessionCoverage(
        morning=check_in <= datetime.combine(day, time(11, 30), IST) and check_out >= morning_end,
        afternoon=check_in <= afternoon_start and check_out >= afternoon_end,
        minutes_worked=minutes_in(morning_start, morning_end)
        + minutes_in(afternoon_start, afternoon_end),
        late=late_login(day, check_in),
        early_exit=afternoon_start <= check_out < afternoon_end,
    )


# Loss of pay for unwaived late logins in one calendar month, in quarter days
# (client feedback round 6). The first ``free`` late logins cost nothing, the
# next ones cost ``steps`` in order, and every later one costs ``then``. An
# Admin changes it as a new dated policy version. The default is the rule used
# before it could be changed, and every version from before keeps it.
DEFAULT_LATE_PENALTY_RULE: dict = {"free": 3, "steps": [4, 2], "then": 1}
QUARTER_DAY_LABELS = {0: "nothing", 1: "¼ day", 2: "½ day", 4: "1 day"}


def late_penalty_units(ordinal: int, rule: Mapping) -> int:
    """Quarter days of loss of pay for the month's ``ordinal``-th unwaived late login."""
    free = rule["free"]
    if ordinal <= free:
        return 0
    steps = rule["steps"]
    index = ordinal - free - 1
    return steps[index] if index < len(steps) else rule["then"]


def _nth(number: int) -> str:
    suffix = (
        "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    )
    return f"{number}{suffix}"


def late_penalty_text(rule: Mapping) -> str:
    """The rule in plain words. The web's ``latePenaltyText`` says the same."""
    free, steps, then = rule["free"], list(rule["steps"]), rule["then"]
    if not any(steps) and not then:
        return "Late logins never cost pay."
    if free == 0:
        opening = "No late login is free."
    elif free == 1:
        opening = "The first late login each month is free."
    else:
        opening = f"The first {free} late logins each month are free."
    costs = [
        (f"the {_nth(free + index + 1)}", QUARTER_DAY_LABELS[units])
        for index, units in enumerate(steps)
    ]
    costs.append(
        ("every later one" if steps or free else "every late login", QUARTER_DAY_LABELS[then])
    )
    (subject, amount), *rest = costs
    sentence = f"{subject[0].upper()}{subject[1:]} costs {amount}"
    sentence += "".join(f", {who} {units}" for who, units in rest)
    return f"{opening} {sentence}."
