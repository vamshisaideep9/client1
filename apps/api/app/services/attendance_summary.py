"""Explain recorded quarters of LOP without recharging overlapping events."""

from collections.abc import Collection, Mapping, Sequence
from datetime import date, timedelta

from app.schemas.payroll_components import AttendanceCodeSummary, AttendanceRatePeriod
from app.services.attendance_codes import FIXED_CODES, leave_badge, status_code
from app.services.attendance_sessions import (
    DEFAULT_LATE_PENALTY_RULE,
    late_penalty_text,
    late_penalty_units,
)
from app.services.payroll_calculation import SUNDAY, structure_for_month

LATE_RULE_NOTE = "Waived late logins are not counted. Daily LOP is capped at 1 day."
RULES = {
    "P": "Completed working day.",
    "HD": "Credit the covered session and approved paid leave.",
    # Replaced by the month's configured rule; this is the default rule.
    "LT": f"{late_penalty_text(DEFAULT_LATE_PENALTY_RULE)} {LATE_RULE_NOTE}",
    "EE": "One eligible early exit may be approved each month. Approval credits the afternoon.",
    "SD": "Unapproved early exit or short attendance. Each uncovered session costs ½ day.",
    "A": "Each uncovered session costs ½ day.",
    "AL": "An automatic midnight logout counts as absence outside approved leave.",
    "H": "Scheduled holiday.",
    "SUN": "Weekly day off. Sundays are excluded from the salary divisor.",
    "OD": "Approved on-duty attendance credits the working day.",
    "WOH": "Approved work on a holiday or weekly day off.",
    "CO": "Approved compensatory time off for work on a day off.",
}


def late_rule_summary(periods: Sequence[tuple[date, Mapping]]) -> tuple[str, int]:
    """The LT explanation and monthly allowance for the late-login rules in
    force during a month, given as (version start, rule) in order. A month
    with a new rule part way through names the date it changed."""
    merged: list[tuple[date, Mapping]] = []
    for start, rule in periods or [(date.min, DEFAULT_LATE_PENALTY_RULE)]:
        if not merged or merged[-1][1] != rule:
            merged.append((start, rule))
    if len(merged) == 1:
        text = late_penalty_text(merged[0][1])
    else:
        parts = [f"Before {merged[1][0]:%d %b %Y}: {late_penalty_text(merged[0][1])}"]
        parts += [f"From {start:%d %b %Y}: {late_penalty_text(rule)}" for start, rule in merged[1:]]
        text = " ".join(parts)
    return f"{text} {LATE_RULE_NOTE}", merged[-1][1]["free"]


def monthly_summary(
    breakdown,
    rows,
    reads,
    balances,
    requests,
    session_days: Collection[date],
    late_rules: Mapping[date, Mapping] | None = None,
    rule_periods: Sequence[tuple[date, Mapping]] = (),
):
    """``late_rules`` gives the late-login rule in force on each session-clock
    day and ``rule_periods`` the rules of the month for its explanation; both
    default to the rule used before it could be configured."""
    fixed = {
        code: AttendanceCodeSummary(code=code, label=label, rule=RULES[code])
        for code, label in FIXED_CODES.items()
    }
    fixed["LT"].rule, fixed["LT"].allowance = late_rule_summary(rule_periods)
    fixed["EE"].allowance = 1
    late_rules = late_rules or {}
    leaves = {}

    def leave(kind):
        if kind not in leaves:
            badge = leave_badge(kind)
            leaves[kind] = AttendanceCodeSummary(
                code=badge.code,
                label=badge.label,
                unit="days",
                rule="Approved paid leave."
                if kind != "lop"
                else "Every approved half day costs ½ day of pay.",
            )
        return leaves[kind]

    for kind in ("casual", "sick", "lop"):
        if not any(leave_badge(b.leave_type).code == leave_badge(kind).code for b in balances):
            leave(kind)
    for balance in balances:
        summary = leave(balance.leave_type)
        if balance.month:
            summary.allowance = balance.allocated_units / 2
        elif balance.paid:
            summary.rule += f" Annual allowance: {balance.allocated_units / 2:g} days."

    early = {}
    employed = {d.day for d in breakdown.days if d.employed}
    unpaid = {}
    for request in requests:
        if request.adjustment_type == "early_exit":
            early[request.start_day] = request.status
        if request.kind != "leave" or request.status != "approved" or not request.leave_type:
            continue
        summary = leave(request.leave_type)
        for iso, units in {**request.approved_units, **request.monthly_charges}.items():
            day = date.fromisoformat(iso)
            if day in employed:
                if day not in summary.dates:
                    summary.dates.append(day)
                summary.used += units / 2
                if request.leave_type == "lop":
                    unpaid[day] = unpaid.get(day, 0) + units * 2

    ordinal = 0
    for d in breakdown.days:
        row = rows.get(d.day)
        if not d.employed or row is None:
            continue
        read = reads[row.staff_profile_id, d.day]
        primary = status_code(read)
        markers = [primary] if primary else []
        notes = []
        total = d.lop_units or 0
        leave_loss = min(total, unpaid.get(d.day, 0))
        if leave_loss:
            leave("lop").lop_units += leave_loss
        remaining = total - leave_loss
        uncovered = min(remaining, row.uncovered_units or 0)
        late_loss = 0
        if row.late:
            if "LT" not in markers:
                markers.append("LT")
            if "late_waiver" in row.adjustments:
                notes.append("Late login waived")
            elif d.day in session_days:
                ordinal += 1
                rule = late_rules.get(d.day, DEFAULT_LATE_PENALTY_RULE)
                late_loss = min(remaining - uncovered, late_penalty_units(ordinal, rule))
                if d.lop_units is None:
                    notes.append(f"LT #{ordinal}: deduction pending completed attendance")
                else:
                    notes.append(f"LT #{ordinal}: {late_loss / 4:g} day added after daily cap")
                fixed["LT"].used += 1
            else:
                notes.append("Late login recorded")
        fixed["LT"].lop_units += late_loss
        if row.early_exit:
            decision = (
                "approved" if "early_exit" in row.adjustments else early.get(d.day, "no request")
            )
            notes.append(f"Early exit: {decision}")
        if "missed_punch" in row.adjustments:
            notes.append("Missed/wrong punch approved: present, punches unchanged")
        if row.morning_covered is not None:
            sessions = int(bool(row.morning_covered)) + int(bool(row.afternoon_covered))
            notes.append(f"{sessions}/2 sessions worked, {row.leave_units / 2:g} day on leave")
        coverage_loss = remaining - late_loss
        if coverage_loss:
            reason = primary
            if not reason or reason == "LT":
                reason = "HD" if coverage_loss <= 2 else "A"
                markers.append(reason)
            fixed[reason].lop_units += coverage_loss
        for code in dict.fromkeys(markers):
            fixed[code].dates.append(d.day)
            if code != "LT":
                fixed[code].used += 1
        d.codes = list(dict.fromkeys([*markers, *d.codes]))
        d.explanation = ". ".join(notes)
    for summary in leaves.values():
        summary.dates.sort()
    return [*fixed.values(), *leaves.values()]


def rate_periods(month, first, end, rates, loss):
    """One term per effective rate, rounded only after summing the terms."""
    periods = {}
    day = first
    while day <= end:
        active = structure_for_month(rates, month, day)
        if active:
            quarters = (0 if day.weekday() == SUNDAY else 4) - (loss.get(day) or 0)
            for key, amount in active[1].items():
                terms = periods.setdefault(key, [])
                if (
                    not terms
                    or terms[-1].monthly_paise != amount
                    or terms[-1].end != day - timedelta(days=1)
                ):
                    terms.append(
                        AttendanceRatePeriod(
                            start=day, end=day, monthly_paise=amount, paid_quarters=0
                        )
                    )
                terms[-1].end = day
                terms[-1].paid_quarters += quarters
        day += timedelta(days=1)
    return periods
