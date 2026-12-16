"""Attendance day codes: one server-side source for every view, filter and export.

Client feedback round 4. Each day shows at most one fixed code (``AttendanceCode``)
and a badge for each type of approved leave on it. The fixed code follows one
priority: CO, WOH, OD, nothing for an open login, SUN, H, AL, A, EE, SD, LT, HD, P.
WOH needs worked minutes: work on a holiday approved ahead (client feedback
round 6) keeps H or SUN until the day is worked.
AL (auto logout) is a working day with a login that the system closed at
midnight; it stays an absence for leave, loss of pay and payroll, and is only
distinguished here.
"""

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attendance import AttendancePolicy, AttendanceRequest
from app.schemas.attendance import (
    LOP_LEAVE_TYPE,
    AttendanceCode,
    AttendanceCodeRead,
    AttendanceDayRead,
    AttendanceLeaveBadge,
    AttendanceLeaveCode,
    AttendanceLeaveTypeRead,
)
from app.services import attendance as clock

# Fixed codes in legend order, with their meaning.
FIXED_CODES: dict[AttendanceCode, str] = {
    "P": "Present",
    "HD": "Half day",
    "LT": "Late login",
    "EE": "Approved early exit",
    "SD": "Short day",
    "A": "Absent",
    "AL": "Auto logout",
    "H": "Holiday",
    "SUN": "Weekly off",
    "OD": "On duty",
    "WOH": "Work on holiday",
    "CO": "Comp-off",
}

LEAVE_CODES: dict[str, AttendanceLeaveCode] = {
    "casual": "CL",
    "casual_leave": "CL",
    "cl": "CL",
    "sick": "SL",
    "sick_leave": "SL",
    "sl": "SL",
}
_KNOWN_BADGES: dict[AttendanceLeaveCode, str] = {"CL": "Casual leave", "SL": "Sick leave"}
LOP_BADGE = AttendanceLeaveBadge(code="LOP", label="Loss of pay")
# A configured leave type never borrows a fixed code or the loss-of-pay badge.
_RESERVED = frozenset(FIXED_CODES) | {LOP_BADGE.code}


def _unreserved(letters: str) -> str:
    for candidate in ((letters + "LV")[:3], letters[:2] + "L", letters[:1] + "LV"):
        if candidate not in _RESERVED:
            return candidate
    return "LVX"


def leave_badge(leave_type: str) -> AttendanceLeaveBadge:
    """CL and SL as before and LOP for loss-of-pay leave; any other leave type
    gets a code of at most three letters (one word: its initial and "L", as in
    EL; several words: their initials, as in WFH) and its full label. A code
    that would read as a fixed day code or LOP uses the type's first letters
    instead (annual leave: ANN, not AL)."""
    if leave_type == LOP_LEAVE_TYPE:
        return LOP_BADGE
    known = LEAVE_CODES.get(leave_type)
    if known is not None:
        return AttendanceLeaveBadge(code=known, label=_KNOWN_BADGES[known])
    words = [word for word in leave_type.split("_") if word]
    meaningful = [word for word in words if word != "leave"] or words or ["leave"]
    if len(meaningful) == 1:
        code = f"{meaningful[0][0]}L"
        label = f"{meaningful[0].capitalize()} leave"
    else:
        code = "".join(word[0] for word in meaningful[:3])
        label = " ".join(meaningful).capitalize()
    code = code.upper()[:3]
    if code in _RESERVED:
        code = _unreserved("".join(meaningful).upper())
    return AttendanceLeaveBadge(code=code, label=label)


def leave_type_read(leave_type: str) -> AttendanceLeaveTypeRead:
    badge = leave_badge(leave_type)
    return AttendanceLeaveTypeRead(
        leave_type=leave_type,
        code=badge.code,
        label=badge.label,
        paid=leave_type != LOP_LEAVE_TYPE,
    )


def is_auto_logout(day: Any) -> bool:
    """A login closed by the system at midnight without a logout, on a day that
    counts as absent (or as absent beside half-day leave)."""
    return (
        day.status in ("absent", "on_leave")
        and day.check_in is not None
        and day.check_out is None
        and day.system_check_out is not None
    )


def status_code(day: Any) -> AttendanceCode | None:
    """The fixed code of an attendance day (an ORM row or a read model)."""
    adjustments = day.adjustments or ()
    if "comp_off" in adjustments:
        return "CO"
    # Work on a holiday approved ahead (round 6) shows only once worked: until
    # then the day stays H or SUN, and an open login has no code yet.
    if "holiday_work" in adjustments and day.worked_minutes:
        return "WOH"
    if "on_duty" in adjustments:
        return "OD"
    if day.status in ("checked_in", "missing_checkout"):
        return None
    if "week_off" in (day.calendar_status, day.status):
        return "SUN"
    if "holiday" in (day.calendar_status, day.status):
        return "H"
    if is_auto_logout(day):
        return "AL"
    if day.status == "absent":
        return "A"
    if "early_exit" in adjustments:
        return "EE"
    if day.status == "short_day" or day.early_exit:
        return "SD"
    if day.late:
        return "LT"
    if day.status == "half_day":
        return "HD"
    if day.status == "present":
        return "P"
    return None


def day_codes(day: Any, leave_codes: Iterable[str] = ()) -> list[str]:
    """Every code a day shows: its fixed code, then its leave badges."""
    fixed = status_code(day)
    codes: list[str] = [fixed] if fixed else []
    for code in leave_codes:
        if code not in codes:
            codes.append(code)
    return codes


def with_codes(read: AttendanceDayRead) -> AttendanceDayRead:
    read.codes = day_codes(read, [badge.code for badge in read.leave_badges])
    read.code = read.codes[0] if read.codes else None
    return read


def fixed_code_reads() -> list[AttendanceCodeRead]:
    return [AttendanceCodeRead(code=code, label=label) for code, label in FIXED_CODES.items()]


async def known_leave_types(db: AsyncSession) -> list[str]:
    """Leave types any policy configures or any visible approved leave used,
    and loss-of-pay. Runs under the caller's RLS."""
    types = {LOP_LEAVE_TYPE}
    for quotas in await db.scalars(select(AttendancePolicy.leave_quotas)):
        types.update(quotas or {})
    types.update(
        await db.scalars(
            select(AttendanceRequest.leave_type)
            .where(
                AttendanceRequest.kind == "leave",
                AttendanceRequest.status == "approved",
                AttendanceRequest.leave_type.is_not(None),
            )
            .distinct()
        )
    )
    paid = sorted(kind for kind in types if kind != LOP_LEAVE_TYPE)
    return [*paid, LOP_LEAVE_TYPE]


async def requested_codes(db: AsyncSession, values: list[str] | None) -> set[str] | None:
    """Validate a code filter: fixed codes and the badges of known leave types,
    case-insensitive. An unknown code is a 422."""
    if not values:
        return None
    wanted = {value.strip().upper() for value in values}
    allowed = set(FIXED_CODES) | {leave_badge(kind).code for kind in await known_leave_types(db)}
    if not wanted <= allowed:
        raise clock.AttendanceInvalid("Choose attendance codes from the legend.")
    return wanted
