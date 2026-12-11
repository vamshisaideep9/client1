"""Client feedback round 5, slice 4: Attendance Regularization.

A missed or wrong punch replaces the punch correction. It carries a day and a
reason, never times. Approval (two-stage, like every regularization) marks a
past or current scheduled working day present and leaves its recorded punches
unchanged; a late login keeps its late mark and late penalty. It also
regularizes days under the earlier (legacy) clock, undoing it restores the
computed day, and corrections submitted before round 5 still decide and undo.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

import pytest
from sqlalchemy import delete, func, select

import app.db.session as db_session
from app.models.attendance import (
    AttendanceDay,
    AttendanceHoliday,
    AttendanceMonthRevision,
    AttendancePolicy,
    AttendanceRequest,
)
from app.models.profile import StaffProfile, StaffRole
from app.services import attendance as clock
from app.tests.contest_support import admin_token, headers, seed_staff, token_for
from app.tests.test_attendance_session_clock import SESSION_POLICY

BASE = "/api/v1/attendance"
LEGACY_POLICY = {
    "shift_start_minute": 9 * 60,
    "shift_minutes": 480,
    "grace_minutes": 10,
    "half_day_minutes": 180,
    "full_day_minutes": 360,
    "weekly_off": [],
    "leave_quotas": {"casual_leave": 3},
    "session_clock": False,
}
PUNCHES = (
    "check_in",
    "check_out",
    "original_check_in",
    "original_check_out",
    "system_check_out",
    "worked_minutes",
)
pytestmark = pytest.mark.asyncio


class Now:
    def __init__(self, value: datetime) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), clock.IST)


async def add_policy(effective_from: date, values: dict) -> int:
    async with db_session.AsyncSessionLocal() as db:
        version = (await db.scalar(select(func.max(AttendancePolicy.version))) or 0) + 1
        db.add(AttendancePolicy(version=version, effective_from=effective_from, **values))
        await db.commit()
    return version


async def cleanup(version: int, profile_id, *, holidays=(), months=()) -> None:
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(
            delete(AttendanceMonthRevision).where(AttendanceMonthRevision.month.in_(months))
        )
        await db.execute(delete(AttendanceHoliday).where(AttendanceHoliday.day.in_(holidays)))
        # Cascades to the member's attendance days and requests.
        await db.execute(delete(StaffProfile).where(StaffProfile.id == profile_id))
        await db.execute(delete(AttendanceDay).where(AttendanceDay.policy_version == version))
        await db.execute(delete(AttendancePolicy).where(AttendancePolicy.version == version))
        await db.commit()


async def month_days(client, owner: dict, year: int, month: int) -> dict[str, dict]:
    response = await client.get(f"{BASE}/me", headers=owner, params={"year": year, "month": month})
    assert response.status_code == 200, response.text
    return {row["day"]: row for row in response.json()["days"]}


async def missed_punch(client, owner: dict, day: date, **extra):
    body = {"day": str(day), "adjustment_type": "missed_punch", "reason": "Punch was missed"}
    return await client.post(f"{BASE}/regularizations", headers=owner, json={**body, **extra})


async def two_stage(client, request_id: str, status: str, recommender, approver, expected: int):
    """An eligible reviewer recommends, then a different Admin decides."""
    url = f"{BASE}/requests/{request_id}/decision"
    recommendation = await client.post(
        url,
        headers=headers(recommender),
        json={"stage": "recommendation", "status": status, "expected_decisions": expected},
    )
    assert recommendation.status_code == 200, recommendation.text
    return await client.post(
        url,
        headers=headers(approver),
        json={"stage": "decision", "status": status, "expected_decisions": expected + 1},
    )


async def stored(profile_id, day: date) -> AttendanceDay:
    async with db_session.AsyncSessionLocal() as db:
        return await db.get(AttendanceDay, (profile_id, day))


async def test_missed_punch_marks_the_day_present_without_changing_punches(client, monkeypatch):
    now = Now(at(date(2005, 2, 16), 9, 30))
    monkeypatch.setattr(clock, "utc_now", now)
    recommender, _ = await admin_token()
    approver, _ = await admin_token()
    user, profile = await seed_staff(
        StaffRole.EMPLOYEE, business_line="loans", created_at=at(date(2005, 1, 1), 8)
    )
    owner = headers(token_for(user, "employee", business_line="loans", staff_profile=profile))
    version = await add_policy(date(2005, 1, 1), SESSION_POLICY)
    holiday, leave_day, closed = date(2005, 2, 14), date(2005, 2, 15), date(2005, 1, 1)
    leave_id = uuid.uuid4()
    async with db_session.AsyncSessionLocal() as db:
        db.add(AttendanceHoliday(day=holiday, name="Synthetic holiday"))
        db.add(
            AttendanceRequest(
                id=leave_id,
                staff_profile_id=profile.id,
                requester_id=user.id,
                kind="leave",
                status="approved",
                start_day=leave_day,
                end_day=leave_day,
                reason="Approved sick leave",
                leave_type="sick",
                created_at=at(date(2005, 2, 1), 10),
                approved_units={str(leave_day): 2},
                decisions=[],
                two_stage=True,
                business_line="loans",
            )
        )
        await db.flush()
        db.add(
            AttendanceMonthRevision(
                month=closed, version=1, closed_at=at(date(2005, 2, 1), 10), totals=[]
            )
        )
        db.add(
            AttendanceDay(
                staff_profile_id=profile.id,
                day=leave_day,
                policy_version=version,
                status="on_leave",
                source="leave",
                worked_minutes=0,
                late=False,
                leave_units=2,
                leave_request_id=leave_id,
                calendar_status="absent",
                uncovered_units=0,
                lop_units=0,
                business_line="loans",
                adjustments={},
                leave_sessions={},
            )
        )
        await db.commit()
    try:

        async def punch(day: date, start: tuple[int, int], end: tuple[int, int] | None = None):
            now.value = at(day, *start)
            response = await client.post(f"{BASE}/check-in", headers=owner)
            assert response.status_code == 200, response.text
            if end is not None:
                now.value = at(day, *end)
                response = await client.post(f"{BASE}/check-out", headers=owner)
                assert response.status_code == 200, response.text

        early = date(2005, 2, 16)
        await punch(early, (9, 30), (16, 5))  # logout recorded at 4:05 pm: a short day
        auto = date(2005, 3, 1)
        await punch(auto, (9, 30))  # never logs out: the system closes it (AL)
        await punch(date(2005, 3, 3), (9, 35), (18, 35))  # present
        for day in (4, 5, 7, 8):  # four late logins: the fourth costs a full day
            await punch(date(2005, 3, day), (9, 50), (18, 35))
        late = date(2005, 3, 9)
        await punch(late, (12, 0), (18, 35))  # fifth late login, morning missed
        today = date(2005, 3, 10)
        await punch(today, (9, 30))
        now.value = at(today, 14)

        february = await month_days(client, owner, 2005, 2)
        assert (february[str(early)]["code"], february[str(early)]["lop_units"]) == ("SD", 2)
        march = await month_days(client, owner, 2005, 3)
        assert (march[str(auto)]["status"], march[str(auto)]["code"]) == ("absent", "AL")
        assert march[str(auto)]["lop_units"] == 4
        assert (march[str(late)]["status"], march[str(late)]["late"]) == ("half_day", True)
        assert march[str(late)]["lop_units"] == 4  # half a day uncovered + fifth late (½ day)
        before = {day: dict(row) for day, row in {**february, **march}.items()}

        # Day and reason only: times are not part of the request.
        assert (await missed_punch(client, owner, auto, reason="")).status_code == 422
        timed = await missed_punch(client, owner, auto, check_in=at(auto, 9).isoformat())
        assert timed.status_code == 422, timed.text
        retired = await client.post(
            f"{BASE}/corrections",
            headers=owner,
            json={
                "day": str(auto),
                "check_in": at(auto, 9).isoformat(),
                "check_out": at(auto, 18).isoformat(),
                "reason": "Old correction",
            },
        )
        assert retired.status_code in (404, 405), retired.text

        refusals = {
            date(2005, 3, 6): (409, "scheduled working day"),  # weekly off
            holiday: (409, "scheduled working day"),
            leave_day: (409, "full-day leave"),
            date(2005, 3, 3): (409, "already present"),
            today: (409, "still logged in"),
            date(2005, 3, 11): (422, "eligible work date"),  # the future
            date(2005, 1, 10): (409, "reopen"),  # closed month
        }
        for day, (status, message) in refusals.items():
            response = await missed_punch(client, owner, day)
            assert response.status_code == status and message in response.text, (day, response.text)

        # An auto-logout day becomes present; its punches stay as recorded.
        submitted = await missed_punch(client, owner, auto)
        assert submitted.status_code == 201, submitted.text
        request = submitted.json()
        assert request["kind"] == "adjustment" and request["adjustment_type"] == "missed_punch"
        assert request["two_stage"] is True
        assert request["requested_check_in"] is request["requested_check_out"] is None
        inbox = await client.get(
            f"{BASE}/requests", headers=headers(recommender), params={"staff_id": str(profile.id)}
        )
        assert inbox.status_code == 200, inbox.text
        assert [row["adjustment_type"] for row in inbox.json()["requests"]] == ["missed_punch"]
        premature = await client.post(
            f"{BASE}/requests/{request['id']}/decision",
            headers=headers(approver),
            json={"status": "approved", "expected_decisions": 0},
        )
        assert premature.status_code == 409, premature.text
        approved = await two_stage(client, request["id"], "approved", recommender, approver, 0)
        assert approved.status_code == 200 and approved.json()["status"] == "approved", (
            approved.text
        )
        march = await month_days(client, owner, 2005, 3)
        row = march[str(auto)]
        assert (row["status"], row["code"], row["lop_units"]) == ("present", "P", 0)
        assert row["adjustments"] == ["missed_punch"] and row["late"] is False
        assert {key: row[key] for key in PUNCHES} == {
            key: before[str(auto)][key] for key in PUNCHES
        }
        assert row["check_in"] and row["system_check_out"] and row["check_out"] is None
        record = await stored(profile.id, auto)
        assert (record.uncovered_units, record.source) == (0, "clock")
        again = await missed_punch(client, owner, auto)
        assert again.status_code == 409 and "already has an approved" in again.text

        # A late login stays late and keeps its penalty; the missed session is covered.
        submitted = await missed_punch(client, owner, late)
        assert submitted.status_code == 201, submitted.text
        approved = await two_stage(
            client, submitted.json()["id"], "approved", recommender, approver, 0
        )
        assert approved.status_code == 200, approved.text
        row = (await month_days(client, owner, 2005, 3))[str(late)]
        assert (row["status"], row["late"], row["code"]) == ("present", True, "LT")
        assert row["lop_units"] == 2  # only the fifth late login's ½ day
        assert {key: row[key] for key in PUNCHES} == {
            key: before[str(late)][key] for key in PUNCHES
        }
        waiver = await client.post(
            f"{BASE}/regularizations",
            headers=owner,
            json={"day": str(late), "adjustment_type": "late_waiver", "reason": "Traffic"},
        )
        assert waiver.status_code == 201, waiver.text

        # A wrong (early) logout: present, no early exit or short day.
        submitted = await missed_punch(client, owner, early)
        assert submitted.status_code == 201, submitted.text
        approved = await two_stage(
            client, submitted.json()["id"], "approved", recommender, approver, 0
        )
        assert approved.status_code == 200, approved.text
        row = (await month_days(client, owner, 2005, 2))[str(early)]
        assert (row["status"], row["code"], row["early_exit"], row["lop_units"]) == (
            "present",
            "P",
            False,
            0,
        )
        assert {key: row[key] for key in PUNCHES} == {
            key: before[str(early)][key] for key in PUNCHES
        }

        # A working day with no punches gets a present row of its own.
        blank = date(2005, 3, 2)
        assert str(blank) not in before
        submitted = await missed_punch(client, owner, blank)
        assert submitted.status_code == 201, submitted.text
        approved = await two_stage(
            client, submitted.json()["id"], "approved", recommender, approver, 0
        )
        assert approved.status_code == 200, approved.text
        row = (await month_days(client, owner, 2005, 3))[str(blank)]
        assert (row["status"], row["code"], row["lop_units"], row["source"]) == (
            "present",
            "P",
            0,
            "correction",
        )
        assert row["check_in"] is row["check_out"] is None and row["worked_minutes"] == 0
        # On duty cannot stack on a day a missed punch already covers.
        on_duty = await client.post(
            f"{BASE}/regularizations",
            headers=owner,
            json={"day": str(blank), "adjustment_type": "on_duty", "reason": "Client visit"},
        )
        assert on_duty.status_code == 201, on_duty.text
        refused = await two_stage(
            client, on_duty.json()["id"], "approved", recommender, approver, 0
        )
        assert refused.status_code == 409 and "already covers" in refused.text

        # Undo (two-stage cancellation) restores the auto logout.
        undone = await two_stage(client, request["id"], "cancelled", recommender, approver, 2)
        assert undone.status_code == 200 and undone.json()["status"] == "cancelled", undone.text
        row = (await month_days(client, owner, 2005, 3))[str(auto)]
        assert (row["status"], row["code"], row["lop_units"], row["adjustments"]) == (
            "absent",
            "AL",
            4,
            [],
        )
        assert {key: row[key] for key in PUNCHES} == {
            key: before[str(auto)][key] for key in PUNCHES
        }
    finally:
        await cleanup(version, profile.id, holidays=(holiday,), months=(closed,))


async def test_missed_punch_on_legacy_days_and_earlier_corrections_still_decide(
    client, monkeypatch
):
    now = Now(at(date(2006, 1, 2), 9, 30))
    monkeypatch.setattr(clock, "utc_now", now)
    recommender, _ = await admin_token()
    approver, _ = await admin_token()
    user, profile = await seed_staff(
        StaffRole.EMPLOYEE, business_line="loans", created_at=at(date(2006, 1, 1), 8)
    )
    owner = headers(token_for(user, "employee", business_line="loans", staff_profile=profile))
    version = await add_policy(date(2006, 1, 1), LEGACY_POLICY)
    try:
        short, blank, corrected = date(2006, 1, 2), date(2006, 1, 3), date(2006, 1, 4)
        assert (await client.post(f"{BASE}/check-in", headers=owner)).status_code == 200
        now.value = at(short, 11)
        assert (await client.post(f"{BASE}/check-out", headers=owner)).status_code == 200
        now.value = at(corrected, 9, 20)
        assert (await client.post(f"{BASE}/check-in", headers=owner)).status_code == 200
        now.value = at(corrected, 17)
        assert (await client.post(f"{BASE}/check-out", headers=owner)).status_code == 200
        now.value = at(date(2006, 1, 5), 12)
        before = await month_days(client, owner, 2006, 1)
        assert (before[str(short)]["status"], before[str(short)]["late"]) == ("short_day", True)
        assert before[str(short)]["lop_units"] is None

        submitted = await missed_punch(client, owner, short)
        assert submitted.status_code == 201, submitted.text
        request = submitted.json()
        # Two-stage like every regularization, even under the earlier clock.
        assert request["two_stage"] is True
        approved = await two_stage(client, request["id"], "approved", recommender, approver, 0)
        assert approved.status_code == 200, approved.text
        row = (await month_days(client, owner, 2006, 1))[str(short)]
        assert (row["status"], row["late"], row["code"], row["lop_units"]) == (
            "present",
            True,
            "LT",
            None,
        )
        assert {key: row[key] for key in PUNCHES} == {
            key: before[str(short)][key] for key in PUNCHES
        }

        submitted = await missed_punch(client, owner, blank)
        assert submitted.status_code == 201, submitted.text
        blank_id = submitted.json()["id"]
        approved = await two_stage(client, blank_id, "approved", recommender, approver, 0)
        assert approved.status_code == 200, approved.text
        row = (await month_days(client, owner, 2006, 1))[str(blank)]
        assert (row["status"], row["code"], row["lop_units"]) == ("present", "P", None)

        undone = await two_stage(client, request["id"], "cancelled", recommender, approver, 2)
        assert undone.status_code == 200, undone.text
        row = (await month_days(client, owner, 2006, 1))[str(short)]
        assert (row["status"], row["adjustments"]) == ("short_day", [])

        # Corrections submitted before round 5 still decide and undo.
        async with db_session.AsyncSessionLocal() as db:
            earlier = [
                AttendanceRequest(
                    staff_profile_id=profile.id,
                    requester_id=user.id,
                    kind="correction",
                    status="pending",
                    start_day=day,
                    end_day=day,
                    reason="Clock correction",
                    requested_check_in=at(day, 9),
                    requested_check_out=at(day, 18),
                    created_at=now.value,
                    approved_units={},
                    decisions=[],
                )
                for day in (corrected, blank)
            ]
            db.add_all(earlier)
            await db.commit()
        url = f"{BASE}/requests/{earlier[0].id}/decision"
        decision = {"status": "approved", "note": "Verified", "expected_decisions": 0}
        response = await client.post(url, headers=headers(recommender), json=decision)
        assert response.status_code == 200, response.text
        row = (await month_days(client, owner, 2006, 1))[str(corrected)]
        assert (row["worked_minutes"], row["source"], row["status"]) == (
            540,
            "correction",
            "present",
        )
        assert row["original_check_in"] == before[str(corrected)]["original_check_in"]
        rejected = {"status": "rejected", "note": "Original confirmed", "expected_decisions": 1}
        response = await client.post(url, headers=headers(recommender), json=rejected)
        assert response.status_code == 200, response.text
        row = (await month_days(client, owner, 2006, 1))[str(corrected)]
        assert (row["worked_minutes"], row["source"]) == (460, "clock")
        assert row["check_in"] == before[str(corrected)]["check_in"]
        # A correction never changes punches under an approved missed punch.
        response = await client.post(
            f"{BASE}/requests/{earlier[1].id}/decision", headers=headers(recommender), json=decision
        )
        assert response.status_code == 409 and "Reverse the approved" in response.text
    finally:
        await cleanup(version, profile.id)
