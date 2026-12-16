"""The Admin-configured late-login loss-of-pay rule (client feedback round 6, S3).

The rule is a dated attendance policy version. Late logins are counted across
the whole calendar month and each one pays by the rule of the version in force
on its day; payroll reads the recorded loss of pay, so salary follows it.
Fictional data only.
"""

import json
from datetime import date, datetime, time, timedelta
from uuid import uuid4

import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

import app.db.session as db_session
from app.models.attendance import AttendanceDay, AttendancePolicy
from app.models.audit_log import AuditLog
from app.models.profile import StaffRole
from app.schemas.attendance import AttendancePolicyInput
from app.services import attendance
from app.services.attendance_sessions import (
    DEFAULT_LATE_PENALTY_RULE,
    IST,
    late_penalty_text,
    late_penalty_units,
)
from app.services.attendance_summary import late_rule_summary
from app.services.payroll_calculation import calculate_month
from app.tests.contest_support import admin_token, headers, seed_staff, sub_admin_token, token_for
from app.tests.payroll_support import (
    attendance_policy,
    close_month,
    enroll,
    last_day,
    unique_month,
)
from app.tests.test_payment_runs import actor
from app.tests.test_payroll_components_db import (
    STRUCTURE,
    account_manager,
    draft_candidate,
    first_monday,
    staff_token,
)

BASE = "/api/v1/attendance"
SESSION_POLICY = {
    "shift_start_minute": 570,
    "shift_minutes": 540,
    "grace_minutes": 15,
    "half_day_minutes": 240,
    "full_day_minutes": 480,
    "weekly_off": [6],
    "leave_quotas": {"sick": 2},
    "session_clock": True,
}
# Four free late logins, then ¼ day for the 5th and 1 day for every later one.
NEW_RULE = {"free": 4, "steps": [1], "then": 4}
NOTE = "Waived late logins are not counted. Daily LOP is capped at 1 day."
DEFAULT_TEXT = (
    "The first 3 late logins each month are free. "
    "The 4th costs 1 day, the 5th ½ day, every later one ¼ day."
)


class Created(list):
    async def newest(self) -> AttendancePolicy:
        """The version a save just created (a revision always takes the next
        number), recorded for removal. The response's ``scheduled`` is not
        used: another suite's version may start later than this one."""
        async with db_session.AsyncSessionLocal() as db:
            policy = await db.scalar(
                select(AttendancePolicy).order_by(AttendancePolicy.version.desc()).limit(1)
            )
        self.append(policy.version)
        return policy


@pytest_asyncio.fixture
async def versions():
    """Policy versions a test creates, removed afterwards with their days, so
    a changed rule never governs another test's dates."""
    created = Created()
    yield created
    if created:
        async with db_session.AsyncSessionLocal() as db:
            await db.execute(delete(AttendanceDay).where(AttendanceDay.policy_version.in_(created)))
            await db.execute(delete(AttendancePolicy).where(AttendancePolicy.version.in_(created)))
            await db.commit()


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        (DEFAULT_LATE_PENALTY_RULE, [0, 0, 0, 4, 2, 1, 1]),
        ({"free": 0, "steps": [], "then": 1}, [1, 1, 1]),
        ({"free": 2, "steps": [0, 4], "then": 2}, [0, 0, 0, 4, 2, 2]),
        ({"free": 1, "steps": [4], "then": 0}, [0, 4, 0, 0]),
    ],
)
def test_late_penalty_units_follow_the_rule(rule, expected):
    assert [late_penalty_units(n, rule) for n in range(1, len(expected) + 1)] == expected


def test_late_penalty_units_at_the_limits():
    rule = {"free": 31, "steps": [4, 4, 4, 4, 4], "then": 0}
    assert [late_penalty_units(n, rule) for n in (31, 32, 36, 37)] == [0, 4, 4, 0]


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        (DEFAULT_LATE_PENALTY_RULE, DEFAULT_TEXT),
        (
            {"free": 1, "steps": [4], "then": 2},
            "The first late login each month is free. The 2nd costs 1 day, every later one ½ day.",
        ),
        (
            {"free": 0, "steps": [], "then": 1},
            "No late login is free. Every late login costs ¼ day.",
        ),
        (
            {"free": 0, "steps": [2], "then": 1},
            "No late login is free. The 1st costs ½ day, every later one ¼ day.",
        ),
        (
            {"free": 10, "steps": [1, 2], "then": 4},
            "The first 10 late logins each month are free. "
            "The 11th costs ¼ day, the 12th ½ day, every later one 1 day.",
        ),
        (
            {"free": 20, "steps": [0, 4], "then": 1},
            "The first 20 late logins each month are free. "
            "The 21st costs nothing, the 22nd 1 day, every later one ¼ day.",
        ),
        ({"free": 3, "steps": [], "then": 0}, "Late logins never cost pay."),
    ],
)
def test_late_penalty_text(rule, expected):
    assert late_penalty_text(rule) == expected


def test_late_rule_summary_names_a_change_within_the_month():
    assert late_rule_summary([]) == (f"{DEFAULT_TEXT} {NOTE}", 3)
    same = [
        (date(2026, 12, 1), DEFAULT_LATE_PENALTY_RULE),
        (date(2026, 12, 16), {**DEFAULT_LATE_PENALTY_RULE}),
    ]
    assert late_rule_summary(same) == (f"{DEFAULT_TEXT} {NOTE}", 3)
    text_, allowance = late_rule_summary([*same, (date(2026, 12, 20), NEW_RULE)])
    assert allowance == 4
    assert text_ == (
        f"Before 20 Dec 2026: {DEFAULT_TEXT} From 20 Dec 2026: The first 4 late logins each "
        f"month are free. The 5th costs ¼ day, every later one 1 day. {NOTE}"
    )


def test_policy_input_keeps_the_rule_shape():
    assert AttendancePolicyInput(**SESSION_POLICY).late_penalty_rule.model_dump() == (
        DEFAULT_LATE_PENALTY_RULE
    )
    assert AttendancePolicy.__table__.c.late_penalty_rule.default.arg(None) == (
        DEFAULT_LATE_PENALTY_RULE
    )
    with pytest.raises(ValidationError) as caught:
        AttendancePolicyInput(
            **SESSION_POLICY, late_penalty_rule={"free": -1, "steps": [4, 3], "then": 8}
        )
    assert {error["loc"] for error in caught.value.errors()} == {
        ("late_penalty_rule", "free"),
        ("late_penalty_rule", "steps", 1),
        ("late_penalty_rule", "then"),
    }
    with pytest.raises(ValidationError) as caught:
        AttendancePolicyInput(
            **SESSION_POLICY, late_penalty_rule={"free": 3, "steps": [1] * 6, "then": 1}
        )
    assert [error["loc"] for error in caught.value.errors()] == [("late_penalty_rule", "steps")]


def test_rule_is_kept_without_last_steps_that_cost_the_same_as_every_later_one():
    def kept(steps: list[int], then: int) -> dict:
        rule = {"free": 2, "steps": steps, "then": then}
        return AttendancePolicyInput(**SESSION_POLICY, late_penalty_rule=rule).late_penalty_rule

    assert kept([4, 2], 1).model_dump() == {"free": 2, "steps": [4, 2], "then": 1}
    assert kept([1, 4, 4], 4).steps == [1]
    assert kept([1, 1], 1).steps == []
    assert kept([2, 4], 2).steps == [2, 4]
    # The shorter rule costs exactly the same for every late login.
    for steps, then in (([1, 4, 4], 4), ([1, 1], 1), ([0, 2, 2], 2)):
        rule = kept(steps, then).model_dump()
        longer = {"free": 2, "steps": steps, "then": then}
        assert [late_penalty_units(n, rule) for n in range(1, 10)] == [
            late_penalty_units(n, longer) for n in range(1, 10)
        ]


@pytest.mark.asyncio
async def test_database_refuses_a_rule_of_another_shape(versions):
    """The CHECK guards writes that skip the API, a missing key included."""
    version = await attendance_policy(unique_month(base=1600, span=150, month=3))
    versions.append(version)
    update = text(
        "UPDATE attendance_policies SET late_penalty_rule = CAST(:rule AS jsonb) "
        "WHERE version = :version"
    )
    refused = [
        {"steps": [], "then": 1},
        {"free": 3, "steps": []},
        {"free": 3, "then": 1},
        {"free": 3, "steps": [4, 2], "then": 1, "cap": 4},
        {"free": 32, "steps": [], "then": 1},
        {"free": 3.0, "steps": [], "then": 1},
        {"free": 3, "steps": [3], "then": 1},
        {"free": 3, "steps": [1] * 6, "then": 1},
        {"free": 3, "steps": [4.0], "then": 1},
        {"free": 3, "steps": [], "then": "1"},
    ]
    for rule in refused:
        async with db_session.AsyncSessionLocal() as db:
            with pytest.raises(IntegrityError, match="ck_attendance_policies_late_penalty_rule"):
                await db.execute(update, {"rule": json.dumps(rule), "version": version})
    async with db_session.AsyncSessionLocal() as db:
        rule = {"free": 31, "steps": [4, 4, 4, 4, 4], "then": 0}
        changed = await db.execute(update, {"rule": json.dumps(rule), "version": version})
        assert changed.rowcount == 1
        await db.rollback()


@pytest.mark.asyncio
async def test_rule_revision_starts_tomorrow_and_counts_the_whole_month(
    client, monkeypatch, versions
):
    year = 2041 + uuid4().int % 50
    now = datetime(year, 3, 1, 9, tzinfo=IST)
    monkeypatch.setattr(attendance, "utc_now", lambda: now)
    admin, admin_user = await admin_token()
    checker, _ = await admin_token()
    opened = await client.put(f"{BASE}/policy", headers=headers(admin), json=SESSION_POLICY)
    assert opened.status_code == 200, opened.text
    first = await versions.newest()
    assert first.late_penalty_rule == DEFAULT_LATE_PENALTY_RULE
    start = first.effective_from
    user, staff = await seed_staff(StaffRole.EMPLOYEE, created_at=now)
    employee = headers(token_for(user, "employee", business_line="loans", staff_profile=staff))
    workdays = [d for d in (start + timedelta(days=i) for i in range(9)) if d.weekday() != 6][:6]
    assert workdays[-1].month == start.month

    async def late_day(day: date) -> int:
        nonlocal now
        now = datetime.combine(day, time(9, 46), IST)
        login = await client.post(f"{BASE}/check-in", headers=employee)
        assert login.status_code == 200, login.text
        now = datetime.combine(day, time(18, 30), IST)
        logout = await client.post(f"{BASE}/check-out", headers=employee)
        assert logout.status_code == 200, logout.text
        return logout.json()["lop_units"]

    async def recorded() -> dict[date, int]:
        async with db_session.AsyncSessionLocal() as db:
            rows = await db.execute(
                select(AttendanceDay.day, AttendanceDay.lop_units).where(
                    AttendanceDay.staff_profile_id == staff.id
                )
            )
            return dict(rows.all())

    assert [await late_day(day) for day in workdays[:4]] == [0, 0, 0, 4]

    # The Admin changes the rule on the evening of the 4th late login.
    now = datetime.combine(workdays[3], time(19), IST)
    revised = await client.put(
        f"{BASE}/policy",
        headers=headers(admin),
        json={**SESSION_POLICY, "late_penalty_rule": NEW_RULE},
    )
    assert revised.status_code == 200, revised.text
    second = await versions.newest()
    change = workdays[3] + timedelta(days=1)
    assert (second.version, second.effective_from) == (first.version + 1, change)
    assert (second.late_penalty_rule, second.updated_by) == (NEW_RULE, admin_user.id)
    assert revised.json()["active"]["late_penalty_rule"] == DEFAULT_LATE_PENALTY_RULE
    # Nothing recorded changes: the 4th late login keeps the rule of its day.
    assert await recorded() == dict(zip(workdays[:4], [0, 0, 0, 4], strict=True))

    # Later late logins in the same month keep counting: the 5th and 6th pay by
    # the new rule (¼ day, then 1 day) where the old one charged ½ and ¼ day.
    assert [await late_day(day) for day in workdays[4:]] == [1, 4]
    month = {"month": start.month, "year": start.year}
    report = await client.get(f"{BASE}/me", params=month, headers=employee)
    assert report.status_code == 200, report.text
    assert report.json()["policy"]["late_penalty_rule"] == NEW_RULE
    assert sum(row["lop_units"] for row in report.json()["days"]) == 9

    calculation = await client.get(
        "/api/v1/finance/attendance-breakdown",
        params={"month": start.replace(day=1).isoformat()},
        headers=employee,
    )
    assert calculation.status_code == 200, calculation.text
    detail = calculation.json()
    late = next(row for row in detail["summary"] if row["code"] == "LT")
    assert (late["allowance"], late["used"], late["lop_units"]) == (4, 6, 9)
    assert late["rule"] == (
        f"Before {change:%d %b %Y}: {DEFAULT_TEXT} From {change:%d %b %Y}: The first 4 late "
        f"logins each month are free. The 5th costs ¼ day, every later one 1 day. {NOTE}"
    )
    notes = {day["day"]: day["explanation"] for day in detail["days"]}
    assert notes[str(workdays[4])].startswith("LT #5: 0.25 day added after daily cap")
    assert notes[str(workdays[5])].startswith("LT #6: 1 day added after daily cap")

    # Waiving the 2nd late login renumbers the month across both rules: the
    # 4th (old rule) and 5th (new rule) become free and the 6th costs ¼ day.
    submission = await client.post(
        f"{BASE}/regularizations",
        headers=employee,
        json={"day": str(workdays[1]), "adjustment_type": "late_waiver", "reason": "Train delay"},
    )
    assert submission.status_code == 201, submission.text
    endpoint = f"{BASE}/requests/{submission.json()['id']}/decision"
    for token, stage, count in ((admin, "recommendation", 0), (checker, "decision", 1)):
        decided = await client.post(
            endpoint,
            headers=headers(token),
            json={
                "stage": stage,
                "status": "approved",
                "note": "Verified",
                "expected_decisions": count,
            },
        )
        assert decided.status_code == 200, decided.text
    assert await recorded() == dict(zip(workdays, [0, 0, 0, 0, 0, 1], strict=True))

    # The revision is audited with the rule before and after, and nothing else.
    async with db_session.AsyncSessionLocal() as db:
        entries = list(
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.actor_uuid == admin_user.id,
                    AuditLog.entity_type == "staff_attendance",
                )
            )
        )
    details = {
        entry.detail["version"]: entry.detail
        for entry in entries
        if entry.detail.get("operation") == "configure_policy"
    }
    assert details[second.version] == {
        "operation": "configure_policy",
        "version": second.version,
        "effective_from": str(change),
        "late_penalty_rule": {"before": DEFAULT_LATE_PENALTY_RULE, "after": NEW_RULE},
    }
    assert "late_penalty_rule" not in details[first.version]


@pytest.mark.asyncio
async def test_only_admins_change_the_rule_and_errors_name_the_field(client, monkeypatch, versions):
    # A far date, so a saved version never governs another suite's days.
    now = datetime(2200 + uuid4().int % 50, 5, 1, 10, tzinfo=IST)
    monkeypatch.setattr(attendance, "utc_now", lambda: now)
    admin, _ = await admin_token()
    manager, _, _ = await sub_admin_token()
    user, staff = await seed_staff(StaffRole.EMPLOYEE)
    employee = headers(token_for(user, "employee", business_line="loans", staff_profile=staff))
    line_user, line_admin = await seed_staff(StaffRole.ADMIN, first_name="Line")
    line_scoped = headers(
        token_for(line_user, "admin", business_line="loans", staff_profile=line_admin)
    )
    body = {**SESSION_POLICY, "late_penalty_rule": NEW_RULE}
    for denied in (headers(manager), employee, line_scoped):
        refused = await client.put(f"{BASE}/policy", headers=denied, json=body)
        assert refused.status_code == 403, refused.text

    # A delegated Admin needs the Main Admin's grant for policy changes.
    delegated_user, delegated = await seed_staff(StaffRole.ADMIN, first_name="Delegated")

    async def grant(*actions: str) -> None:
        async with db_session.AsyncSessionLocal() as db, db.begin():
            await db.execute(
                text(
                    "UPDATE admin_authorities SET legacy=false, grants=CAST(:grants AS jsonb) "
                    "WHERE staff_id=:id"
                ),
                {
                    "id": delegated.id,
                    "grants": json.dumps([{"action": a, "scope": "platform"} for a in actions]),
                },
            )

    await grant("attendance.get_policy")
    delegate = headers(
        token_for(delegated_user, "admin", platform_scope="true", staff_profile=delegated)
    )
    assert (await client.get(f"{BASE}/policy", headers=delegate)).status_code == 200
    refused = await client.put(f"{BASE}/policy", headers=delegate, json=body)
    assert refused.status_code == 403, refused.text

    invalid = await client.put(
        f"{BASE}/policy",
        headers=headers(admin),
        json={**SESSION_POLICY, "late_penalty_rule": {"free": 32, "steps": [3], "then": 5}},
    )
    assert invalid.status_code == 422, invalid.text
    issues = {tuple(issue["loc"]): issue["msg"] for issue in invalid.json()["detail"]}
    choose = "Value error, Choose none, ¼ day, ½ day or 1 day."
    assert issues == {
        ("body", "late_penalty_rule", "free"): (
            "Value error, Allow between 0 and 31 free late logins a month."
        ),
        ("body", "late_penalty_rule", "steps", 0): choose,
        ("body", "late_penalty_rule", "then"): choose,
    }
    extra = await client.put(
        f"{BASE}/policy",
        headers=headers(admin),
        json={**SESSION_POLICY, "late_penalty_rule": {**NEW_RULE, "cap": 4}},
    )
    assert extra.status_code == 422
    assert [issue["loc"] for issue in extra.json()["detail"]] == [
        ["body", "late_penalty_rule", "cap"]
    ]

    # With the grant, the delegated Admin's change is saved like any Admin's.
    await grant("attendance.get_policy", "attendance.put_policy")
    saved = await client.put(f"{BASE}/policy", headers=delegate, json=body)
    assert saved.status_code == 200, saved.text
    created = await versions.newest()
    assert (created.late_penalty_rule, created.updated_by) == (NEW_RULE, delegated_user.id)
    # A revision never starts on or before the day it is saved.
    assert created.effective_from > now.date()

    # Saving without the rule keeps the latest version's rule.
    kept = await client.put(f"{BASE}/policy", headers=headers(admin), json=SESSION_POLICY)
    assert kept.status_code == 200, kept.text
    assert (await versions.newest()).late_penalty_rule == NEW_RULE


@pytest.mark.asyncio
async def test_payroll_pays_by_the_rule_of_each_late_day(client, monkeypatch, versions):
    month = unique_month(base=1800, span=150, month=7)
    change = month.replace(day=15)
    old_rule = {"free": 1, "steps": [4], "then": 2}
    new_rule = {"free": 0, "steps": [], "then": 1}
    policy = await attendance_policy(month, old_rule)
    versions += [policy, await attendance_policy(change, new_rule)]
    checker = await actor(StaffRole.ADMIN)
    manager, _ = await account_manager("loans")
    tele = await enroll(
        StaffRole.TELECALLER, month, policy, checker, entered_by=checker, components=STRUCTURE
    )
    monday = first_monday(month)
    after = change + timedelta(days=1 if change.weekday() == 6 else 0)
    lates = [monday, monday + timedelta(days=1), monday + timedelta(days=2), after]
    # Days recorded before the revision existed keep its number; the rule comes
    # from the version in force on the day.
    async with db_session.AsyncSessionLocal() as db, db.begin():
        for row in await db.scalars(
            select(AttendanceDay).where(AttendanceDay.staff_profile_id == tele.staff_profile_uuid)
        ):
            row.uncovered_units = 0
            row.late = row.day in lates
    async with db_session.AsyncSessionLocal() as db:
        await attendance.lock_staff(db, tele.staff_profile_uuid)
        await attendance.recalculate_late_penalties(db, tele.staff_profile_uuid, month)
        await db.commit()

    async def losses() -> dict[date, int]:
        async with db_session.AsyncSessionLocal() as db:
            rows = await db.execute(
                select(AttendanceDay.day, AttendanceDay.lop_units).where(
                    AttendanceDay.staff_profile_id == tele.staff_profile_uuid
                )
            )
            return dict(rows.all())

    loss = await losses()
    # 1st free, 2nd 1 day, 3rd ½ day by the old rule; from the 15th ¼ day each.
    assert [loss[day] for day in lates] == [0, 4, 2, 1]
    assert sum(loss.values()) == 7

    await close_month(month)
    item, again = await draft_candidate(manager, month, tele.id)
    assert item.issue == "" and item.loss_units == again.loss_units == 7
    assert item.fixed == calculate_month(month, month, last_day(month), {month: STRUCTURE}, loss)

    explained = await client.get(
        f"/api/v1/finance/attendance-breakdown?line=loans&month={month.isoformat()}",
        headers=headers(staff_token(tele)),
    )
    assert explained.status_code == 200, explained.text
    detail = explained.json()
    assert detail["lop_units"] == 7
    assert {c["key"]: c["paid_paise"] for c in detail["components"]} == item.fixed
    late = next(row for row in detail["summary"] if row["code"] == "LT")
    assert (late["allowance"], late["used"], late["lop_units"]) == (0, 4, 7)
    assert late["rule"] == (
        f"Before {change:%d %b %Y}: The first late login each month is free. The 2nd costs "
        f"1 day, every later one ½ day. From {change:%d %b %Y}: No late login is free. "
        f"Every late login costs ¼ day. {NOTE}"
    )

    # A later rule change never reaches the closed month.
    admin, _ = await admin_token()
    now = datetime.combine(last_day(month) + timedelta(days=10), time(10), IST)
    monkeypatch.setattr(attendance, "utc_now", lambda: now)
    changed = await client.put(
        f"{BASE}/policy",
        headers=headers(admin),
        json={**SESSION_POLICY, "late_penalty_rule": {"free": 31, "steps": [], "then": 0}},
    )
    assert changed.status_code == 200, changed.text
    assert (await versions.newest()).effective_from > last_day(month)
    assert await losses() == loss
    item, _ = await draft_candidate(manager, month, tele.id)
    assert item.loss_units == 7
