"""Client feedback round 4, slice 6: attendance codes, comp-off and loss of pay.

- Every day the API returns carries its code: a fixed code (CO, WOH, OD, SUN,
  H, AL, A, EE, LT, HD, P), else its first leave badge, else none (an open
  login). AL is a working day the system closed at midnight; it stays an
  absence with a full day's loss of pay.
- Roster and export filter by repeatable ``code`` (fixed codes and leave
  badges, at most 50); anything else is a 422. Filters never widen reach.
- A comp-off needs approved work on that holiday (WOH). The staff member picks
  the day off: a scheduled working day within 30 days after the day worked,
  by default the next one. Approval shows CO on the worked day above its WOH;
  undoing it restores the WOH. Two-stage approval is unchanged.
- ``lop`` (loss of pay) leave is never quota- or balance-checked and every
  unit is unpaid, so payroll deducts it; Admins cannot configure it as a quota.
"""

from __future__ import annotations

import asyncio
import csv
import io
import uuid
from datetime import UTC, date, datetime, time, timedelta

import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy import delete, select

import app.db.session as db_session
from app.core.deps import CurrentUser
from app.models.attendance import (
    AttendanceDay,
    AttendanceEmployment,
    AttendanceHoliday,
    AttendanceLineHoliday,
    AttendancePolicy,
    AttendanceRecurringHoliday,
    AttendanceRequest,
)
from app.models.profile import StaffRole
from app.schemas.attendance import (
    AttendanceAdjustmentInput,
    AttendanceDayRead,
    AttendanceLeaveBadge,
    AttendancePolicyInput,
    AttendancePolicyRead,
)
from app.services import attendance
from app.services.attendance_codes import (
    FIXED_CODES,
    day_codes,
    leave_badge,
    status_code,
    with_codes,
)
from app.services.payroll_calculation import calculate_month, working_days
from app.tests.contest_support import (
    admin_token,
    headers,
    seed_staff,
    sub_admin_token,
    token_for,
)
from app.tests.test_attendance_session_clock import SESSION_POLICY

BASE = "/api/v1/attendance"
IST = attendance.IST
LOGIN = datetime(2030, 1, 7, 9, 30, tzinfo=UTC)
CLOSED = datetime(2030, 1, 7, 18, 30, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Day codes (no database)
# ---------------------------------------------------------------------------


def _day(**values) -> AttendanceDayRead:
    base = {
        "staff_profile_id": uuid.uuid4(),
        "day": date(2030, 1, 7),
        "policy_version": 1,
        "status": "present",
        "source": "clock",
        "original_check_in": None,
        "original_check_out": None,
        "check_in": None,
        "check_out": None,
        "worked_minutes": 0,
        "late": False,
        "leave_units": 0,
        "calendar_status": "absent",
    }
    return AttendanceDayRead(**{**base, **values})


AUTO_CLOSED = {"check_in": LOGIN, "original_check_in": LOGIN, "system_check_out": CLOSED}


@pytest.mark.parametrize(
    ("values", "code"),
    [
        # Comp-off first, even above its work-on-holiday mark.
        ({"adjustments": ["comp_off", "holiday_work"], "calendar_status": "week_off"}, "CO"),
        ({"adjustments": ["comp_off"], "status": "on_leave", "leave_units": 2}, "CO"),
        (
            {"adjustments": ["holiday_work"], "calendar_status": "holiday", "worked_minutes": 480},
            "WOH",
        ),
        # Work on holiday approved ahead (round 6) shows WOH only once worked:
        # before that the day off keeps its code, and an open login has none.
        ({"adjustments": ["holiday_work"], "calendar_status": "holiday", "status": "holiday"}, "H"),
        ({"adjustments": ["holiday_work"], "calendar_status": "week_off"}, "SUN"),
        (
            {"adjustments": ["holiday_work"], "calendar_status": "week_off", **AUTO_CLOSED},
            "SUN",
        ),
        (
            {
                "adjustments": ["holiday_work"],
                "calendar_status": "week_off",
                "status": "checked_in",
                "check_in": LOGIN,
            },
            None,
        ),
        ({"adjustments": ["on_duty"], "late": True}, "OD"),
        # An open login has no code yet.
        ({"status": "checked_in", "check_in": LOGIN}, None),
        ({"status": "checked_in", "calendar_status": "week_off"}, None),
        ({"status": "missing_checkout"}, None),
        ({"calendar_status": "week_off"}, "SUN"),
        ({"status": "week_off", "calendar_status": None}, "SUN"),
        ({"status": "holiday", "calendar_status": "holiday"}, "H"),
        # A holiday closed by the system is still a holiday.
        ({"status": "holiday", "calendar_status": "holiday", **AUTO_CLOSED}, "H"),
        ({"status": "absent", **AUTO_CLOSED}, "AL"),
        # Half-day leave beside a login closed at midnight.
        ({"status": "on_leave", "leave_units": 1, **AUTO_CLOSED}, "AL"),
        ({"status": "absent"}, "A"),
        ({"status": "absent", "check_in": LOGIN, "check_out": CLOSED}, "A"),
        ({"status": "short_day", "check_in": LOGIN, "check_out": CLOSED}, "SD"),
        # Early exit wins over a late login.
        ({"status": "half_day", "early_exit": True, "late": True}, "SD"),
        ({"status": "present", "early_exit": True, "adjustments": ["early_exit"]}, "EE"),
        ({"status": "present", "late": True}, "LT"),
        ({"status": "half_day", "late": True}, "LT"),
        ({"status": "half_day"}, "HD"),
        ({"status": "present"}, "P"),
        ({"status": "on_leave", "leave_units": 2}, None),
    ],
)
def test_fixed_code_priority(values: dict, code: str | None) -> None:
    assert status_code(_day(**values)) == code


def test_codes_add_leave_badges_after_the_fixed_code() -> None:
    present = _day(status="present", leave_units=1, leave_sessions=["morning"])
    assert day_codes(present, ["CL"]) == ["P", "CL"]
    leave = _day(status="on_leave", leave_units=2)
    assert day_codes(leave, ["LOP", "SL"]) == ["LOP", "SL"]
    assert day_codes(_day(status="checked_in"), []) == []

    read = _day(status="on_leave", leave_units=2)
    read.leave_badges = [AttendanceLeaveBadge(code="LOP", label="Loss of pay")]
    with_codes(read)
    assert (read.code, read.codes) == ("LOP", ["LOP"])
    open_login = with_codes(_day(status="checked_in", check_in=LOGIN))
    assert (open_login.code, open_login.codes) == (None, [])


def test_fixed_codes_are_unique_and_in_legend_order() -> None:
    assert list(FIXED_CODES) == [
        "P",
        "HD",
        "LT",
        "EE",
        "SD",
        "A",
        "AL",
        "H",
        "SUN",
        "OD",
        "WOH",
        "CO",
    ]
    assert FIXED_CODES["CO"] == "Comp-off"
    assert FIXED_CODES["EE"] == "Approved early exit"
    assert FIXED_CODES["AL"] == "Auto logout"


@pytest.mark.parametrize(
    ("leave_type", "code", "label"),
    [
        ("lop", "LOP", "Loss of pay"),
        ("casual", "CL", "Casual leave"),
        ("earned", "EL", "Earned leave"),
        # Would read as Auto logout, Comp-off, On duty, Early exit or Half day.
        ("annual", "ANN", "Annual leave"),
        ("comp_off", "COM", "Comp off"),
        ("on_duty", "OND", "On duty"),
        ("early_exit", "EAR", "Early exit"),
        ("half_day", "HAL", "Half day"),
        ("loss_of_pay", "LOS", "Loss of pay"),
    ],
)
def test_leave_badges_never_borrow_a_reserved_code(leave_type, code, label) -> None:
    badge = leave_badge(leave_type)
    assert (badge.code, badge.label) == (code, label)


@pytest.mark.parametrize(
    "leave_type",
    ["a", "a_l", "c_o", "o_d", "e_e", "h_d", "l_t", "s_u_n", "w_o_h", "l_o_p", "p_leave"],
)
def test_no_configured_leave_type_produces_a_reserved_code(leave_type: str) -> None:
    code = leave_badge(leave_type).code
    assert code not in FIXED_CODES and code != "LOP"
    assert 1 <= len(code) <= 3


def test_lop_is_reserved_as_a_quota_key_but_stored_policies_still_read() -> None:
    policy = {key: value for key, value in SESSION_POLICY.items() if key != "leave_quotas"}
    with pytest.raises(ValidationError, match="reserved"):
        AttendancePolicyInput(**policy, leave_quotas={"sick": 2, "lop": 4})
    with pytest.raises(ValidationError, match="reserved"):
        AttendancePolicyInput(
            **policy,
            leave_quotas={"sick": 2},
            monthly_leave_rules={"lop": {"accrual_units": 2}},
        )
    stored = AttendancePolicyRead(
        **policy, leave_quotas={"lop": 4}, version=1, effective_from=date(2030, 1, 1)
    )
    assert stored.leave_quotas == {"lop": 4}


def test_comp_off_date_input_rules() -> None:
    day = date(2030, 1, 6)
    values = {"day": day, "reason": "Worked on Sunday"}
    assert AttendanceAdjustmentInput(
        **values, adjustment_type="comp_off", end_day=day + timedelta(days=30)
    ).end_day == day + timedelta(days=30)
    assert AttendanceAdjustmentInput(**values, adjustment_type="comp_off").end_day is None
    for end_day in (day, day - timedelta(days=1), day + timedelta(days=31)):
        with pytest.raises(ValidationError, match="within 30 days"):
            AttendanceAdjustmentInput(**values, adjustment_type="comp_off", end_day=end_day)
    with pytest.raises(ValidationError, match="only for a comp-off"):
        AttendanceAdjustmentInput(
            **values, adjustment_type="holiday_work", end_day=day + timedelta(days=1)
        )


# ---------------------------------------------------------------------------
# PostgreSQL-backed journeys
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def attendance_world():
    """Policies, staff and holidays a journey creates, removed afterwards."""
    world = {"versions": [], "staff": [], "holidays": []}
    yield world
    async with db_session.AsyncSessionLocal() as db:
        if world["holidays"]:
            await db.execute(
                delete(AttendanceHoliday).where(AttendanceHoliday.day.in_(world["holidays"]))
            )
        if world["versions"]:
            await db.execute(
                delete(AttendanceDay).where(AttendanceDay.policy_version.in_(world["versions"]))
            )
        if world["staff"]:
            await db.execute(
                delete(AttendanceDay).where(AttendanceDay.staff_profile_id.in_(world["staff"]))
            )
            await db.execute(
                delete(AttendanceRequest).where(
                    AttendanceRequest.staff_profile_id.in_(world["staff"])
                )
            )
        if world["versions"]:
            await db.execute(
                delete(AttendancePolicy).where(AttendancePolicy.version.in_(world["versions"]))
            )
        await db.commit()


async def _session_policy(client, admin: str, world: dict, **overrides) -> date:
    response = await client.put(
        f"{BASE}/policy", headers=headers(admin), json={**SESSION_POLICY, **overrides}
    )
    assert response.status_code == 200, response.text
    scheduled = response.json()["scheduled"] or response.json()["active"]
    world["versions"].append(scheduled["version"])
    return date.fromisoformat(scheduled["effective_from"])


async def _staff(world: dict, now: datetime):
    user, staff = await seed_staff(StaffRole.EMPLOYEE, business_line="loans", created_at=now)
    world["staff"].append(staff.id)
    return staff, headers(token_for(user, "employee", business_line="loans", staff_profile=staff))


async def _decide(
    client, request_id: str, admin: str, checker: str, *, status="approved", decisions=0
):
    """Two-stage review: a final decision first is refused, the recommender
    cannot also decide, and a different Admin gives the final decision."""
    endpoint = f"{BASE}/requests/{request_id}/decision"
    final = {"stage": "decision", "note": "Final decision", "status": status}
    premature = await client.post(
        endpoint, headers=headers(checker), json={**final, "expected_decisions": decisions}
    )
    assert premature.status_code == 409, premature.text
    recommended = await client.post(
        endpoint,
        headers=headers(admin),
        json={
            "stage": "recommendation",
            "note": "Checked",
            "status": status,
            "expected_decisions": decisions,
        },
    )
    assert recommended.status_code == 200, recommended.text
    own = await client.post(
        endpoint, headers=headers(admin), json={**final, "expected_decisions": decisions + 1}
    )
    assert own.status_code == 403, own.text
    return await client.post(
        endpoint, headers=headers(checker), json={**final, "expected_decisions": decisions + 1}
    )


async def _month(client, staff_headers, day: date) -> dict:
    response = await client.get(
        f"{BASE}/me", headers=staff_headers, params={"year": day.year, "month": day.month}
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _days(client, staff_headers, day: date) -> dict[str, dict]:
    return {row["day"]: row for row in (await _month(client, staff_headers, day))["days"]}


async def _members(client, token: str, start: date, end: date, staff_id, **filters):
    params = {"start": str(start), "end": str(end), "staff_id": str(staff_id), **filters}
    response = await client.get(f"{BASE}/roster", headers=headers(token), params=params)
    assert response.status_code == 200, response.text
    return [member["staff_profile_id"] for member in response.json()["members"]]


async def _punch(client, staff_headers, day: date, login: time, logout: time | None) -> dict:
    global_now["value"] = datetime.combine(day, login, IST)
    response = await client.post(f"{BASE}/check-in", headers=staff_headers)
    assert response.status_code == 200, response.text
    if logout is None:
        return response.json()
    global_now["value"] = datetime.combine(day, logout, IST)
    response = await client.post(f"{BASE}/check-out", headers=staff_headers)
    assert response.status_code == 200, response.text
    return response.json()


global_now: dict[str, datetime] = {}


@pytest.fixture
def clock_at(monkeypatch):
    """Drive the attendance clock from ``global_now['value']``."""
    monkeypatch.setattr(attendance, "utc_now", lambda: global_now["value"])
    return global_now


@pytest.mark.asyncio
async def test_auto_logout_codes_filters_and_export(client, clock_at, attendance_world) -> None:
    clock_at["value"] = datetime(2039, 1, 3, 9, tzinfo=IST)
    admin, _ = await admin_token()
    outsider, _, _ = await sub_admin_token()
    first = await _session_policy(client, admin, attendance_world)
    monday = first + timedelta(days=(7 - first.weekday()) % 7)
    tuesday, wednesday, thursday, friday, saturday = (
        monday + timedelta(days=offset) for offset in range(1, 6)
    )
    staff, employee = await _staff(attendance_world, clock_at["value"])
    other, _ = await _staff(attendance_world, clock_at["value"])

    opened = await _punch(client, employee, monday, time(9, 30), None)
    # An open login has no code yet.
    assert opened["code"] is None and opened["codes"] == []
    # The next login closes Monday at midnight without a logout.
    await _punch(client, employee, tuesday, time(9, 30), time(18, 30))
    await _punch(client, employee, wednesday, time(9, 50), time(18, 30))
    await _punch(client, employee, thursday, time(9, 30), time(16, 0))
    await _punch(client, employee, friday, time(9, 30), time(13, 45))
    async with db_session.AsyncSessionLocal() as db:
        version = attendance_world["versions"][0]
        sick = AttendanceRequest(
            staff_profile_id=staff.id,
            kind="leave",
            status="approved",
            start_day=saturday,
            end_day=saturday,
            reason="Synthetic sick leave",
            leave_type="sick",
            approved_units={saturday.isoformat(): 2},
            created_at=datetime.combine(friday, time(19), IST),
            business_line="loans",
            two_stage=True,
        )
        db.add(sick)
        await db.flush()
        db.add_all(
            [
                AttendanceDay(
                    staff_profile_id=staff.id,
                    day=saturday,
                    policy_version=version,
                    status="on_leave",
                    source="leave",
                    worked_minutes=0,
                    late=False,
                    leave_units=2,
                    leave_request_id=sick.id,
                    leave_sessions={"morning": str(sick.id), "afternoon": str(sick.id)},
                    calendar_status="absent",
                    business_line="loans",
                    uncovered_units=0,
                    lop_units=0,
                    adjustments={},
                ),
                # A plain absence (no login) for the other member.
                AttendanceDay(
                    staff_profile_id=other.id,
                    day=monday,
                    policy_version=version,
                    status="absent",
                    source="rollover",
                    worked_minutes=0,
                    late=False,
                    leave_units=0,
                    calendar_status="absent",
                    business_line="loans",
                    uncovered_units=4,
                    lop_units=4,
                    adjustments={},
                    leave_sessions={},
                ),
            ]
        )
        await db.commit()
    clock_at["value"] = datetime.combine(saturday, time(20), IST)

    days = await _days(client, employee, monday)
    auto = days[str(monday)]
    assert (auto["code"], auto["status"], auto["lop_units"]) == ("AL", "absent", 4)
    assert auto["check_out"] is None and auto["system_check_out"] is not None
    assert [days[str(day)]["code"] for day in (tuesday, wednesday, thursday, friday)] == [
        "P",
        "LT",
        "SD",
        "HD",
    ]
    assert (days[str(saturday)]["code"], days[str(saturday)]["codes"]) == ("SL", ["SL"])

    start, end = monday, saturday
    for codes, expected in (
        (["AL"], True),
        (["al"], True),
        (["A"], False),
        (["SD"], True),
        (["EE"], False),
        (["SL"], True),
        (["CO", "WOH"], False),
        (["SUN", "LT"], True),
    ):
        found = await _members(client, admin, start, end, staff.id, code=codes)
        assert found == ([str(staff.id)] if expected else []), codes
    # A plain absence is A, not AL.
    assert await _members(client, admin, start, end, other.id, code=["A"]) == [str(other.id)]
    assert await _members(client, admin, start, end, other.id, code=["AL"]) == []
    # The deprecated status filter still works: an auto logout is still absent.
    assert await _members(client, admin, start, end, staff.id, status="absent") == [str(staff.id)]
    # Filters never widen a reviewer's reach.
    assert await _members(client, outsider, start, end, staff.id, code=["AL"]) == []
    for invalid in (["Q"], ["ZZZZ"], ["P"] * 51):
        response = await client.get(
            f"{BASE}/roster",
            headers=headers(admin),
            params={"start": str(start), "end": str(end), "code": invalid},
        )
        assert response.status_code == 422, (invalid, response.text)

    legend = await client.get(f"{BASE}/codes", headers=headers(admin))
    assert legend.status_code == 200, legend.text
    assert [entry["code"] for entry in legend.json()["codes"]] == list(FIXED_CODES)
    leave_types = {entry["leave_type"]: entry for entry in legend.json()["leave_types"]}
    assert leave_types["sick"] == {
        "leave_type": "sick",
        "code": "SL",
        "label": "Sick leave",
        "paid": True,
    }
    assert legend.json()["leave_types"][-1] == {
        "leave_type": "lop",
        "code": "LOP",
        "label": "Loss of pay",
        "paid": False,
    }
    assert (await client.get(f"{BASE}/codes", headers=employee)).status_code == 403

    export = await client.get(
        f"{BASE}/export",
        headers=headers(admin),
        params={"start": str(start), "end": str(end), "staff_id": str(staff.id), "code": "AL"},
    )
    assert export.status_code == 200, export.text
    rows = list(csv.DictReader(io.StringIO(export.text.lstrip("﻿"))))
    assert [(row["date"], row["status"], row["code"]) for row in rows] == [
        (str(monday), "absent", "AL")
    ]
    export = await client.get(
        f"{BASE}/export",
        headers=headers(admin),
        params=[
            ("start", str(start)),
            ("end", str(end)),
            ("staff_id", str(staff.id)),
            ("code", "SL"),
            ("code", "HD"),
        ],
    )
    assert export.status_code == 200, export.text
    rows = list(csv.DictReader(io.StringIO(export.text.lstrip("﻿"))))
    assert [(row["date"], row["code"], row["leave_codes"]) for row in rows] == [
        (str(friday), "HD", ""),
        (str(saturday), "SL", "SL"),
    ]
    bad_export = await client.get(
        f"{BASE}/export",
        headers=headers(admin),
        params={"start": str(start), "end": str(end), "code": "Q"},
    )
    assert bad_export.status_code == 422, bad_export.text

    # Month totals count the auto logout and keep it among the absences.
    report = await client.get(f"{BASE}/months/{monday.replace(day=1)}", headers=headers(admin))
    assert report.status_code == 200, report.text
    (loans,) = [line for line in report.json()["totals"] if line["business_line"] == "loans"]
    assert loans["auto_logouts"] >= 1
    assert loans["absences"] >= 2


@pytest.mark.asyncio
async def test_only_one_early_exit_approval_credits_the_month(client, clock_at, attendance_world):
    clock_at["value"] = datetime(2035, 1, 1, 9, tzinfo=IST)
    admin, _ = await admin_token()
    checker, _ = await admin_token()
    first = await _session_policy(client, admin, attendance_world)
    monday = first + timedelta(days=(7 - first.weekday()) % 7)
    _, employee = await _staff(attendance_world, clock_at["value"])
    requests = []
    for i in range(3):
        day = monday + timedelta(days=i)
        punched = await _punch(client, employee, day, time(9, 50), time(16))
        assert punched["status"] == "short_day" and punched["code"] == "SD"
        assert punched["lop_units"] == 2
        response = await client.post(
            f"{BASE}/regularizations",
            headers=employee,
            json={
                "day": str(day),
                "adjustment_type": "early_exit",
                "reason": "Personal appointment",
            },
        )
        assert response.status_code == 201, response.text
        requests.append(response.json()["id"])
    denied = await _decide(client, requests.pop(), admin, checker, status="rejected")
    assert denied.status_code == 200, denied.text
    for request_id in requests:
        response = await client.post(
            f"{BASE}/requests/{request_id}/decision",
            headers=headers(admin),
            json={"stage": "recommendation", "status": "approved", "expected_decisions": 0},
        )
        assert response.status_code == 200, response.text
    decisions = await asyncio.gather(
        *[
            client.post(
                f"{BASE}/requests/{request_id}/decision",
                headers=headers(checker),
                json={"stage": "decision", "status": "approved", "expected_decisions": 1},
            )
            for request_id in requests
        ]
    )
    assert sorted(response.status_code for response in decisions) == [200, 409]
    calculation = await client.get(
        "/api/v1/finance/attendance-breakdown",
        headers=employee,
        params={"month": str(monday.replace(day=1))},
    )
    assert calculation.status_code == 200, calculation.text
    totals = {entry["code"]: entry for entry in calculation.json()["summary"]}
    assert (totals["EE"]["used"], totals["SD"]["used"], totals["LT"]["used"]) == (1, 2, 3)
    assert totals["SD"]["lop_units"] == calculation.json()["lop_units"] == 4
    assert totals["EE"]["lop_units"] == totals["LT"]["lop_units"] == 0
    days = [entry for entry in calculation.json()["days"] if entry["status"]]
    assert all("LT" in entry["codes"] for entry in days)
    assert sorted(entry["lop_units"] for entry in days) == [0, 2, 2]
    assert "rejected" in days[-1]["explanation"]


@pytest.mark.asyncio
async def test_comp_off_needs_approved_holiday_work(client, clock_at, attendance_world) -> None:
    clock_at["value"] = datetime(2038, 1, 1, 9, tzinfo=IST)
    admin, _ = await admin_token()
    checker, _ = await admin_token()
    outsider, _, _ = await sub_admin_token()
    first = await _session_policy(client, admin, attendance_world)
    sunday = first + timedelta(days=(6 - first.weekday()) % 7)
    monday = sunday + timedelta(days=1)
    tuesday, wednesday = sunday + timedelta(days=2), sunday + timedelta(days=3)
    staff, employee = await _staff(attendance_world, clock_at["value"])
    _, colleague = await _staff(attendance_world, clock_at["value"])

    worked = await _punch(client, employee, sunday, time(9, 30), time(18, 30))
    assert (worked["code"], worked["worked_minutes"]) == ("SUN", 480)

    async def regularize(kind: str, day: date, who=employee, **extra):
        return await client.post(
            f"{BASE}/regularizations",
            headers=who,
            json={"day": str(day), "adjustment_type": kind, "reason": "Worked on Sunday", **extra},
        )

    refused = await regularize("comp_off", sunday)
    assert refused.status_code == 409 and "approved" in refused.json()["detail"], refused.text
    # A colleague has no approved work on that day.
    assert (await regularize("comp_off", sunday, colleague)).status_code == 409

    woh = await regularize("holiday_work", sunday)
    assert woh.status_code == 201, woh.text
    # Pending work on a holiday is not enough.
    assert (await regularize("comp_off", sunday)).status_code == 409
    approved = await _decide(client, woh.json()["id"], admin, checker)
    assert approved.status_code == 200 and approved.json()["status"] == "approved", approved.text
    mine = await _month(client, employee, sunday)
    assert {row["day"]: row["code"] for row in mine["days"]}[str(sunday)] == "WOH"
    assert mine["comp_off_days"] == [str(sunday)]

    # The day off: after the day worked, within 30 days, a scheduled working day.
    holiday = await client.put(
        f"{BASE}/holidays/{tuesday}", headers=headers(admin), json={"name": "Synthetic holiday"}
    )
    assert holiday.status_code == 204, holiday.text
    attendance_world["holidays"].append(tuesday)
    for end_day in (sunday, sunday + timedelta(days=31), sunday + timedelta(days=7), tuesday):
        response = await regularize("comp_off", sunday, end_day=str(end_day))
        assert response.status_code == 422, (end_day, response.text)
        assert [issue["loc"] for issue in response.json()["detail"]] == [["body", "end_day"]]

    # By default, the next scheduled working day.
    default = await regularize("comp_off", sunday)
    assert default.status_code == 201, default.text
    assert default.json()["end_day"] == str(monday)
    assert (await _month(client, employee, sunday))["comp_off_days"] == []
    duplicate = await regularize("comp_off", sunday, end_day=str(wednesday))
    assert duplicate.status_code == 409, duplicate.text
    cancelled = await client.post(
        f"{BASE}/requests/{default.json()['id']}/cancel", headers=employee
    )
    assert cancelled.status_code == 200, cancelled.text

    chosen = await regularize("comp_off", sunday, end_day=str(wednesday))
    assert chosen.status_code == 201, chosen.text
    assert (chosen.json()["start_day"], chosen.json()["end_day"]) == (str(sunday), str(wednesday))
    # Staff never decide requests.
    staff_decision = await client.post(
        f"{BASE}/requests/{chosen.json()['id']}/decision",
        headers=employee,
        json={"status": "approved", "expected_decisions": 0},
    )
    assert staff_decision.status_code == 403
    approved = await _decide(client, chosen.json()["id"], admin, checker)
    assert approved.status_code == 200 and approved.json()["status"] == "approved", approved.text

    mine = await _month(client, employee, sunday)
    days = {row["day"]: row for row in mine["days"]}
    assert days[str(sunday)]["adjustments"] == ["comp_off", "holiday_work"]
    assert (days[str(sunday)]["code"], days[str(sunday)]["codes"]) == ("CO", ["CO"])
    day_off = days[str(wednesday)]
    assert (day_off["status"], day_off["code"], day_off["adjustments"]) == (
        "on_leave",
        "CO",
        ["comp_off"],
    )
    assert (day_off["leave_units"], day_off["lop_units"]) == (2, 0)
    assert mine["comp_off_days"] == []
    # The worked day is already used, so this stays a state conflict.
    again = await regularize("comp_off", sunday, end_day=str(sunday + timedelta(days=4)))
    assert again.status_code == 409 and "already" in again.json()["detail"], again.text

    week = (sunday, sunday + timedelta(days=6))
    assert await _members(client, admin, *week, staff.id, code=["CO"]) == [str(staff.id)]
    assert await _members(client, admin, *week, staff.id, code=["WOH"]) == []
    assert await _members(client, outsider, *week, staff.id, code=["CO"]) == []

    # The WOH cannot be cancelled while its comp-off stands.
    blocked = await _decide(
        client, woh.json()["id"], admin, checker, status="cancelled", decisions=2
    )
    assert blocked.status_code == 409 and "comp-off" in blocked.json()["detail"], blocked.text

    # Undoing the comp-off restores the WOH and frees the day off.
    undone = await _decide(
        client, chosen.json()["id"], admin, checker, status="cancelled", decisions=2
    )
    assert undone.status_code == 200 and undone.json()["status"] == "cancelled", undone.text
    mine = await _month(client, employee, sunday)
    days = {row["day"]: row for row in mine["days"]}
    assert (days[str(sunday)]["adjustments"], days[str(sunday)]["code"]) == (
        ["holiday_work"],
        "WOH",
    )
    assert str(wednesday) not in days
    assert mine["comp_off_days"] == [str(sunday)]
    assert await _members(client, admin, *week, staff.id, code=["WOH"]) == [str(staff.id)]

    # Now the earlier cancellation of the WOH goes through.
    final = await client.post(
        f"{BASE}/requests/{woh.json()['id']}/decision",
        headers=headers(checker),
        json={"stage": "decision", "status": "cancelled", "note": "", "expected_decisions": 3},
    )
    assert final.status_code == 200 and final.json()["status"] == "cancelled", final.text
    days = await _days(client, employee, sunday)
    assert (days[str(sunday)]["adjustments"], days[str(sunday)]["code"]) == ([], "SUN")


@pytest.mark.asyncio
async def test_work_on_holiday_requested_ahead(client, clock_at, attendance_world) -> None:
    """Client feedback round 6: work on a future holiday or weekly off can be
    requested and approved (two-stage) ahead. The day keeps H or SUN until it
    is worked, then shows WOH; a comp-off still needs a full shift; undoing
    it before the day removes its row; a future working day is refused; and
    no calendar change can turn such a day into a working day."""
    clock_at["value"] = datetime(2041, 1, 1, 9, tzinfo=IST)
    admin, _ = await admin_token()
    checker, _ = await admin_token()
    first = await _session_policy(client, admin, attendance_world)
    monday = first + timedelta(days=(7 - first.weekday()) % 7)
    thursday, friday, sunday = (monday + timedelta(days=offset) for offset in (3, 4, 6))
    wednesday, line_day = monday + timedelta(days=2), monday + timedelta(days=8)
    next_sunday = sunday + timedelta(days=7)
    clock_at["value"] = datetime.combine(monday, time(10), IST)
    staff, employee = await _staff(attendance_world, clock_at["value"])
    leaver, leaver_headers = await _staff(attendance_world, clock_at["value"])
    series_ids: list = []
    async with db_session.AsyncSessionLocal() as db:
        db.add(
            AttendanceEmployment(
                staff_profile_id=leaver.id,
                start_day=monday,
                end_day=wednesday,
                business_line="loans",
            )
        )
        await db.commit()

    async def regularize(kind: str, day: date, who=employee):
        return await client.post(
            f"{BASE}/regularizations",
            headers=who,
            json={"day": str(day), "adjustment_type": kind, "reason": "Month-end visit"},
        )

    async def holiday(day: date, *, line: str | None = None, yearly: bool = False):
        params = {"business_line": line} if line else {}
        response = await client.put(
            f"{BASE}/holidays/{day}",
            headers=headers(admin),
            params=params,
            json={"name": "Synthetic holiday", "repeat_yearly": yearly},
        )
        assert response.status_code == 204, response.text

    async def approved_ahead(day: date) -> str:
        submitted = await regularize("holiday_work", day)
        assert submitted.status_code == 201, submitted.text
        assert submitted.json()["two_stage"] is True
        decided = await _decide(client, submitted.json()["id"], admin, checker)
        assert decided.status_code == 200 and decided.json()["status"] == "approved", decided.text
        return submitted.json()["id"]

    def refusal_names(response, *days: date) -> None:
        assert response.status_code == 409, response.text
        detail = response.json()["detail"]
        assert "Cancel those work-on-holiday approvals first" in detail, detail
        for day in days:
            assert f"{day:%d %b %Y}" in detail, detail

    try:
        await holiday(thursday)
        attendance_world["holidays"].append(thursday)
        await holiday(line_day, line="loans")
        await holiday(friday, yearly=True)
        occurrence = await client.get(
            f"{BASE}/holidays",
            headers=headers(admin),
            params={"start": str(friday), "end": str(friday)},
        )
        assert occurrence.status_code == 200, occurrence.text
        series_ids.append(occurrence.json()[0]["recurring_id"])

        # A future working day is refused; other regularizations still need the day done.
        working = await regularize("holiday_work", wednesday)
        assert working.status_code == 422, working.text
        (refusal,) = working.json()["detail"]
        assert refusal["loc"] == ["body", "day"]
        assert "only for a holiday or weekly off" in refusal["msg"]
        early = await regularize("late_waiver", sunday)
        assert early.status_code == 422
        assert [(issue["loc"], issue["msg"]) for issue in early.json()["detail"]] == [
            (["body", "day"], "Choose an eligible work date.")
        ]
        # Ahead work stays inside the recorded employment period.
        outside = await regularize("holiday_work", sunday, leaver_headers)
        assert outside.status_code == 422 and "employment period" in outside.text, outside.text
        assert [issue["loc"] for issue in outside.json()["detail"]] == [["body", "day"]]
        for start, end, field in (
            (monday, sunday, "end_day"),
            (wednesday, thursday, "end_day"),
            (monday - timedelta(days=1), monday, "start_day"),
        ):
            refused = await client.post(
                f"{BASE}/leave",
                headers=leaver_headers,
                json={
                    "start_day": str(start),
                    "end_day": str(end),
                    "leave_type": "lop",
                    "half_day": False,
                    "reason": "Synthetic leave",
                },
            )
            assert refused.status_code == 422, refused.text
            assert [i["loc"] for i in refused.json()["detail"]] == [["body", field]], refused.text

        sunday_request = await approved_ahead(sunday)
        thursday_request = await approved_ahead(thursday)
        await approved_ahead(line_day)
        await approved_ahead(friday)

        # Approved but not worked: SUN or H, no loss of pay, no comp-off yet.
        days = await _days(client, employee, sunday)
        row = days[str(sunday)]
        assert (row["status"], row["code"], row["codes"]) == ("week_off", "SUN", ["SUN"])
        assert (row["adjustments"], row["worked_minutes"], row["lop_units"]) == (
            ["holiday_work"],
            0,
            0,
        )
        assert row["check_in"] is None
        assert (await _days(client, employee, thursday))[str(thursday)]["code"] == "H"
        assert (await _month(client, employee, sunday))["comp_off_days"] == []
        # A comp-off is never requested ahead; it needs the full shift worked first.
        early = await regularize("comp_off", sunday)
        assert early.status_code == 422 and "eligible work date" in early.text, early.text
        again = await regularize("holiday_work", sunday)
        assert again.status_code == 409 and "already approved" in again.json()["detail"]
        assert await _members(client, admin, sunday, sunday, staff.id, code=["WOH"]) == []

        # The calendar cannot turn those days into working days underneath them.
        refusal_names(
            await client.delete(f"{BASE}/holidays/{thursday}", headers=headers(admin)), thursday
        )
        refusal_names(
            await client.delete(
                f"{BASE}/holidays/{line_day}",
                headers=headers(admin),
                params={"business_line": "loans"},
            ),
            line_day,
        )
        refusal_names(
            await client.delete(
                f"{BASE}/holidays/recurring/{series_ids[0]}", headers=headers(admin)
            ),
            friday,
        )
        # Every session-clock version keeps Sunday off, so the API refuses a
        # weekly-off change outright; should that rule relax, the service still
        # refuses one that makes an approved day a working day.
        no_weekly_off = {**SESSION_POLICY, "weekly_off": []}
        invalid = await client.put(f"{BASE}/policy", headers=headers(admin), json=no_weekly_off)
        assert invalid.status_code == 422 and "Sunday weekly off" in invalid.text, invalid.text
        user, profile = await seed_staff(StaffRole.ADMIN, first_name="Policy")
        actor = CurrentUser(
            id=user.id,
            role="admin",
            mobile="",
            jti="synthetic",
            exp=0,
            platform_scope="true",
            staff_profile_uuid=profile.id,
        )
        with pytest.raises(attendance.AttendanceError) as weekly_off:
            await attendance.configure_policy(
                actor, AttendancePolicyInput.model_construct(**no_weekly_off)
            )
        assert weekly_off.value.status == 409
        detail = str(weekly_off.value)
        assert f"{sunday:%d %b %Y}" in detail and "Cancel those" in detail, detail
        # Days that stay off are not named.
        assert f"{thursday:%d %b %Y}" not in detail and f"{friday:%d %b %Y}" not in detail

        # Undone before the day: its row goes, and the holiday can then be removed.
        undone = await _decide(
            client, thursday_request, admin, checker, status="cancelled", decisions=2
        )
        assert undone.status_code == 200 and undone.json()["status"] == "cancelled", undone.text
        assert str(thursday) not in await _days(client, employee, thursday)
        removed = await client.delete(f"{BASE}/holidays/{thursday}", headers=headers(admin))
        assert removed.status_code == 204, removed.text

        # A partly worked holiday shows WOH but earns no comp-off.
        partial = await _punch(client, employee, friday, time(9, 30), time(13, 0))
        assert partial["code"] == "WOH" and 0 < partial["worked_minutes"] < 480, partial
        assert str(friday) not in (await _month(client, employee, friday))["comp_off_days"]
        short = await regularize("comp_off", friday)
        assert short.status_code == 409 and "complete shift" in short.json()["detail"], short.text

        # On the day, Login and Logout work on the approved row; WOH once worked.
        opened = await _punch(client, employee, sunday, time(9, 30), None)
        assert (opened["status"], opened["code"]) == ("checked_in", None)
        clock_at["value"] = datetime.combine(sunday, time(18, 30), IST)
        closed = await client.post(f"{BASE}/check-out", headers=employee)
        assert closed.status_code == 200, closed.text
        assert (closed.json()["code"], closed.json()["worked_minutes"]) == ("WOH", 480)
        assert closed.json()["lop_units"] == 0
        assert (await _month(client, employee, sunday))["comp_off_days"] == [str(sunday)]
        assert await _members(client, admin, sunday, sunday, staff.id, code=["WOH"]) == [
            str(staff.id)
        ]
        async with db_session.AsyncSessionLocal() as db:
            stored = await db.get(AttendanceDay, (staff.id, sunday))
            assert stored.adjustments == {"holiday_work": sunday_request}
            assert stored.source == "clock"

        # Approval on the day itself still needs completed attendance.
        later = await regularize("holiday_work", next_sunday)
        assert later.status_code == 201, later.text
        clock_at["value"] = datetime.combine(next_sunday, time(9), IST)
        refused = await _decide(client, later.json()["id"], admin, checker)
        assert refused.status_code == 409 and "completed attendance" in refused.text, refused.text
    finally:
        async with db_session.AsyncSessionLocal() as db:
            await db.execute(
                delete(AttendanceLineHoliday).where(
                    AttendanceLineHoliday.business_line == "loans",
                    AttendanceLineHoliday.day == line_day,
                )
            )
            if series_ids:
                await db.execute(
                    delete(AttendanceRecurringHoliday).where(
                        AttendanceRecurringHoliday.id.in_(series_ids)
                    )
                )
            await db.execute(
                delete(AttendanceEmployment).where(
                    AttendanceEmployment.staff_profile_id == leaver.id
                )
            )
            await db.commit()


@pytest.mark.asyncio
async def test_loss_of_pay_leave_is_unpaid_and_never_quota_checked(
    client, clock_at, attendance_world
) -> None:
    clock_at["value"] = datetime(2037, 1, 1, 9, tzinfo=IST)
    admin, _ = await admin_token()
    checker, _ = await admin_token()
    reserved = await client.put(
        f"{BASE}/policy",
        headers=headers(admin),
        json={**SESSION_POLICY, "leave_quotas": {"sick": 2, "lop": 4}},
    )
    assert reserved.status_code == 422, reserved.text
    first = await _session_policy(client, admin, attendance_world)
    monday = first + timedelta(days=(7 - first.weekday()) % 7)
    week = [monday + timedelta(days=offset) for offset in range(5)]
    next_monday = monday + timedelta(days=7)
    staff, employee = await _staff(attendance_world, clock_at["value"])
    clock_at["value"] = datetime.combine(monday, time(8), IST)

    async def request_leave(start: date, end: date, kind: str, session: str | None = None):
        response = await client.post(
            f"{BASE}/leave",
            headers=employee,
            json={
                "start_day": str(start),
                "end_day": str(end),
                "leave_type": kind,
                "half_day": session is not None,
                "leave_session": session,
                "reason": "Synthetic leave",
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    async def refused_leave(start: date, kind: str, **extra) -> list[list[str]]:
        response = await client.post(
            f"{BASE}/leave",
            headers=employee,
            json={
                "start_day": str(start),
                "end_day": str(start),
                "leave_type": kind,
                "half_day": False,
                "reason": "Synthetic leave",
                **extra,
            },
        )
        assert response.status_code == 422, response.text
        return [issue["loc"] for issue in response.json()["detail"]]

    yesterday = clock_at["value"].astimezone(IST).date() - timedelta(days=1)
    assert await refused_leave(yesterday, "lop") == [["body", "start_day"]]
    assert await refused_leave(week[0], "unknown_leave") == [["body", "leave_type"]]
    assert await refused_leave(week[0], "lop", half_day=True) == [["body", "leave_session"]]

    # Ten units of unpaid leave with no lop quota at all; sick allows only two.
    unpaid_week = await request_leave(week[0], week[-1], "lop")
    unpaid_morning = await request_leave(next_monday, next_monday, "lop", "morning")
    sick_afternoon = await request_leave(next_monday, next_monday, "sick", "afternoon")
    too_much_sick = await request_leave(
        next_monday + timedelta(days=1), next_monday + timedelta(days=2), "sick"
    )

    clock_at["value"] = datetime.combine(next_monday + timedelta(days=1), time(9), IST)
    for request_id in (unpaid_week, unpaid_morning, sick_afternoon):
        decided = await _decide(client, request_id, admin, checker)
        assert decided.status_code == 200 and decided.json()["status"] == "approved", decided.text
    # Paid leave is still balance-checked.
    over = await _decide(client, too_much_sick, admin, checker)
    assert over.status_code == 409 and "balance" in over.json()["detail"], over.text

    mine = await _month(client, employee, monday)
    days = await _days(client, employee, monday)
    days.update(await _days(client, employee, next_monday))
    for day in week:
        row = days[str(day)]
        assert (row["status"], row["leave_units"], row["lop_units"]) == ("on_leave", 2, 4)
        assert (row["code"], row["leave_badges"]) == (
            "LOP",
            [{"code": "LOP", "label": "Loss of pay"}],
        )
    # Unpaid morning, paid afternoon: half a day lost.
    mixed = days[str(next_monday)]
    assert (mixed["leave_units"], mixed["lop_units"], mixed["codes"]) == (2, 2, ["LOP", "SL"])
    balances = {balance["leave_type"]: balance for balance in mine["balances"]}
    assert balances["lop"] == {
        "leave_type": "lop",
        "allocated_units": 0,
        "used_units": 11,
        "paid": False,
    }
    assert balances["sick"] == {
        "leave_type": "sick",
        "allocated_units": 2,
        "used_units": 1,
        "paid": True,
    }
    assert mine["leave_types"] == [
        {"leave_type": "sick", "code": "SL", "label": "Sick leave", "paid": True},
        {"leave_type": "lop", "code": "LOP", "label": "Loss of pay", "paid": False},
    ]

    # Cancelling the paid half leaves the unpaid half and an uncovered half.
    undone = await _decide(client, sick_afternoon, admin, checker, status="cancelled", decisions=2)
    assert undone.status_code == 200, undone.text
    mixed = (await _days(client, employee, next_monday))[str(next_monday)]
    assert (mixed["leave_units"], mixed["lop_units"], mixed["codes"]) == (1, 4, ["LOP"])

    # Payroll deducts every unpaid quarter-day.
    month = monday.replace(day=1)
    async with db_session.AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(AttendanceDay.day, AttendanceDay.lop_units).where(
                    AttendanceDay.staff_profile_id == staff.id,
                    AttendanceDay.day >= month,
                    AttendanceDay.day < (month.replace(day=28) + timedelta(days=4)).replace(day=1),
                )
            )
        ).all()
    loss = {day: units for day, units in rows}
    assert all(loss[day] == 4 for day in week if day.month == month.month)
    lost = sum(loss.values())
    assert lost >= 4 * sum(1 for day in week if day.month == month.month)
    salary = working_days(month) * 100_000
    assert calculate_month(month, month, None, {month: {"Basic": salary}}, loss) == {
        "Basic": salary - 25_000 * lost
    }
