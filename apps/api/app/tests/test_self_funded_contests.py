"""Round 6: self-funded Team Manager contests (migration f237a2b3c4e5).

A Team Manager authors a team contest for some of their own teams, with item
prizes they give themselves; it needs the usual Admin approval. The company
never pays for it: it never reaches payroll, a payment run, Payouts or a payout
link, and its results can never carry money. Company contests are unchanged
(their own suites cover them). Fictional data only.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

import app.db.session as db_session
from app.models.audit_log import AuditAction, AuditLog
from app.models.contest import Contest, ContestResult
from app.models.profile import StaffProfile, StaffRole, SubAdminAccessProfile
from app.models.staff_team import StaffTeam
from app.schemas.payment_runs import RunPeriod
from app.services import contest_payouts
from app.services import payment_runs as runs
from app.services.contest_lifecycle import end_if_due
from app.services.contests import today_ist
from app.services.payment_candidates import award_query, candidates
from app.tests.contest_support import (
    admin_token,
    as_role,
    headers,
    seed_call,
    seed_contest,
    seed_lead,
    seed_staff,
    seed_team,
    sub_admin_token,
    token_for,
)
from app.tests.payroll_support import attendance_policy, close_month, enroll
from app.tests.payroll_support import unique_month as payroll_month
from app.tests.test_payment_runs import actor

pytestmark = pytest.mark.asyncio

URL = "/api/v1/contests"
LUNCH = {"label": "Team lunch", "details": "Friday at the canteen"}


async def _grant(profile: StaffProfile, *grants: dict[str, Any]) -> None:
    async with db_session.AsyncSessionLocal() as db, db.begin():
        db.add(
            SubAdminAccessProfile(
                staff_profile_uuid=profile.id, status="active", version=1, grants=list(grants)
            )
        )


def _assignment(kind: str, line: str = "loans") -> dict[str, Any]:
    return {"assignment": kind, "business_line": line, "actions": ["view"]}


async def _team_manager(line: str = "loans"):
    """A scoped Sub Admin holding the Team Manager assignment for ``line``,
    managing one Telecaller team with one member."""
    token, user, profile = await sub_admin_token()
    await _grant(profile, _assignment("team_manager", line))
    member_user, member = await seed_staff(StaffRole.TELECALLER, business_line=line)
    team = await seed_team(profile, line, "telecaller", [member])
    return token, user, profile, team, (member_user, member)


def _self_body(team_ids: list[uuid.UUID], **overrides: Any) -> dict[str, Any]:
    start = today_ist() + timedelta(days=1)
    body: dict[str, Any] = {
        "title": "Team lunch sprint",
        "description": "Log your calls this fortnight.",
        "business_line": "loans",
        "audience": "team",
        "team_member_role": "telecaller",
        "metric": "calls_logged",
        "criteria": {"version": 1, "activity": {"calls_logged_at_least": 20}},
        "win_mode": "threshold",
        "prize_kind": "item",
        "member_item_prize": LUNCH,
        "member_min_contribution": 10,
        "funding": "self",
        "team_ids": [str(team_id) for team_id in team_ids],
        "starts_on": start.isoformat(),
        "ends_on": (start + timedelta(days=13)).isoformat(),
    }
    body.update(overrides)
    return body


def _issues(response) -> dict[str, str]:
    """``{"field.path": message}`` from a 422's field issues (first per field)."""
    found: dict[str, str] = {}
    for issue in response.json()["detail"]:
        found.setdefault(".".join(str(part) for part in issue["loc"][1:]), issue["msg"])
    return found


async def _seed_self_contest(maker, teams: list[StaffTeam], **fields: Any) -> Contest:
    values: dict[str, Any] = {
        "audience": "team",
        "team_member_role": "telecaller",
        "metric": "calls_logged",
        "criteria": {"version": 1, "activity": {"calls_logged_at_least": 1}},
        "prize_kind": "item",
        "prize_paise": None,
        "member_item_prize": LUNCH,
        "member_min_contribution": 1,
        "funding": "self",
        "team_ids": [team.id for team in teams],
    }
    values.update(fields)
    return await seed_contest(created_by=maker, **values)


async def test_team_manager_creates_a_self_funded_contest_and_an_admin_approves_it(
    client: AsyncClient,
) -> None:
    token, user, _profile, team, _member = await _team_manager()
    options = await client.get(f"{URL}/authoring-options", headers=headers(token))
    assert options.status_code == 200, options.text
    assert options.json()["self_funding"] is True
    assert options.json()["company_funding"] is False
    assert [row["id"] for row in options.json()["teams"]] == [str(team.id)]
    assert options.json()["teams"][0]["member_role"] == "telecaller"

    created = await client.post(URL, json=_self_body([team.id]), headers=headers(token))
    assert created.status_code == 201, created.text
    contest = created.json()
    assert contest["funding"] == "self" and contest["status"] == "draft"
    assert contest["teams"] == [{"id": str(team.id), "name": team.name}]
    assert contest["funded_by_name"] and contest["funded_by_name"] == contest["created_by_name"]
    assert contest["prize_paise"] is None and contest["budget_cap_paise"] is None

    submitted = await client.post(f"{URL}/{contest['id']}/submit", headers=headers(token))
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "pending_approval"

    admin, admin_user = await admin_token()
    queue = await client.get(URL, params={"status": "pending_approval"}, headers=headers(admin))
    queued = next(row for row in queue.json()["contests"] if row["id"] == contest["id"])
    assert queued["funding"] == "self" and queued["funded_by_name"] == contest["created_by_name"]
    approved = await client.post(f"{URL}/{contest['id']}/approve", headers=headers(admin))
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    async with db_session.AsyncSessionLocal() as db:
        entries = list(
            await db.scalars(
                select(AuditLog).where(AuditLog.entity_uuid == uuid.UUID(contest["id"]))
            )
        )
    by_action = {entry.action: entry for entry in entries}
    for action in (
        AuditAction.CONTEST_CREATED,
        AuditAction.CONTEST_SUBMITTED,
        AuditAction.CONTEST_APPROVED,
    ):
        assert by_action[action].detail["funding"] == "self"
        assert by_action[action].detail["team_count"] == 1
    assert by_action[AuditAction.CONTEST_APPROVED].actor_uuid == admin_user.id
    assert by_action[AuditAction.CONTEST_CREATED].actor_uuid == user.id


async def test_a_team_manager_cannot_target_another_managers_team(client: AsyncClient) -> None:
    token, _user, profile, own_team, _member = await _team_manager()
    _other_token, _other_user, other_profile, other_team, _ = await _team_manager()
    employees = await seed_team(profile, "loans", "employee", [])
    # One live team per manager, line and member role; an archived one is a row of its own.
    async with db_session.AsyncSessionLocal() as db, db.begin():
        archived = StaffTeam(
            name=f"Archived {uuid.uuid4().hex[:6]}",
            business_line="loans",
            member_role="telecaller",
            manager_staff_profile_uuid=profile.id,
            archived_at=datetime.now(UTC),
        )
        db.add(archived)

    for team_ids in (
        [other_team.id],
        [own_team.id, other_team.id],
        [employees.id],  # theirs, but not a Telecaller team
        [archived.id],
        [uuid.uuid4()],
    ):
        response = await client.post(URL, json=_self_body(team_ids), headers=headers(token))
        assert response.status_code == 422, response.text
        assert _issues(response)["team_ids"] == (
            "Choose teams you manage in this department for these members."
        )
    assert other_profile.id != profile.id

    # The options never offer another manager's team.
    options = await client.get(f"{URL}/authoring-options", headers=headers(token))
    offered = {row["id"] for row in options.json()["teams"]}
    assert str(other_team.id) not in offered and str(archived.id) not in offered
    assert str(own_team.id) in offered


def _company_team_body() -> dict[str, Any]:
    return {**_self_body([], funding="company"), "team_ids": None}


async def test_only_a_team_manager_may_self_fund(client: AsyncClient) -> None:
    # A scoped Sub Admin without the Team Manager assignment, even managing a
    # team, stays closed to contests (as before round 6).
    token, _user, profile = await sub_admin_token()
    await _grant(profile, _assignment("media_sub_admin"))
    team = await seed_team(profile, "loans", "telecaller", [])
    for body in (_self_body([team.id]), _company_team_body()):
        response = await client.post(URL, json=body, headers=headers(token))
        assert response.status_code == 403, response.text
        assert response.json()["detail"] == "This operation requires a dashboard grant."
    for path in (f"{URL}/authoring-options", URL, "/api/v1/my-contests"):
        assert (await client.get(path, headers=headers(token))).status_code == 403

    # A scoped Team Manager authors self-funded contests only.
    tm_token, _tm_user, _tm, _tm_team, _ = await _team_manager()
    response = await client.post(URL, json=_company_team_body(), headers=headers(tm_token))
    assert response.status_code == 403, response.text
    assert "self-funded contests for your own teams only" in response.json()["detail"]

    # A Sub Admin on legacy access who manages no team: company contests as
    # before, and no team to self-fund.
    legacy_token, _legacy_user, _legacy = await sub_admin_token()
    options = await client.get(f"{URL}/authoring-options", headers=headers(legacy_token))
    assert options.json() == {"company_funding": True, "self_funding": False, "teams": []}
    company = await client.post(URL, json=_company_team_body(), headers=headers(legacy_token))
    assert company.status_code == 201, company.text
    assert company.json()["funding"] == "company" and company.json()["funded_by_name"] is None
    response = await client.post(URL, json=_self_body([team.id]), headers=headers(legacy_token))
    assert response.status_code == 422, response.text
    assert "team_ids" in _issues(response)

    # A legacy Sub Admin who manages a team may self-fund it.
    legacy_tm_token, _u, legacy_tm = await sub_admin_token()
    legacy_team = await seed_team(legacy_tm, "loans", "telecaller", [])
    response = await client.post(
        URL, json=_self_body([legacy_team.id]), headers=headers(legacy_tm_token)
    )
    assert response.status_code == 201, response.text

    # A Team Manager of another department only.
    re_token, _re_user, re_profile = await sub_admin_token()
    await _grant(re_profile, _assignment("team_manager", "real_estate"))
    re_team = await seed_team(re_profile, "loans", "telecaller", [])
    response = await client.post(URL, json=_self_body([re_team.id]), headers=headers(re_token))
    assert response.status_code == 422, response.text
    assert _issues(response)["business_line"] == "You are not a Team Manager in this department."

    # A Telecaller or an Admin cannot author contests at all.
    member_user, member = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    telecaller = token_for(member_user, "telecaller", business_line="loans", staff_profile=member)
    admin, _ = await admin_token()
    for caller in (telecaller, admin):
        response = await client.post(URL, json=_self_body([team.id]), headers=headers(caller))
        assert response.status_code == 403, response.text


async def test_a_self_funded_contest_refuses_money_with_field_issues(client: AsyncClient) -> None:
    token, _user, _profile, team, _member = await _team_manager()
    cash = _self_body(
        [team.id],
        prize_kind="cash",
        member_item_prize=None,
        manager_prize_paise=0,
        member_prize_paise=5_000_00,
        budget_cap_paise=50_000_00,
    )
    response = await client.post(URL, json=cash, headers=headers(token))
    assert response.status_code == 422, response.text
    issues = _issues(response)
    assert issues["prize_kind"] == (
        "A self-funded contest has item prizes only, such as a team lunch."
    )
    for field in ("manager_prize_paise", "member_prize_paise", "budget_cap_paise"):
        assert issues[field] == "A self-funded contest has no cash prize or budget cap."

    item_with_cash = _self_body([team.id], member_prize_paise=1_000_00)
    issues = _issues(await client.post(URL, json=item_with_cash, headers=headers(token)))
    assert issues["member_prize_paise"] == "A self-funded contest has no cash prize or budget cap."

    valued = _self_body([team.id], member_item_prize={**LUNCH, "estimated_value_paise": 2_000_00})
    issues = _issues(await client.post(URL, json=valued, headers=headers(token)))
    assert issues["member_item_prize.estimated_value_paise"].startswith("Leave out the value")

    manager_item = _self_body([team.id], manager_item_prize={"label": "Movie tickets"})
    issues = _issues(await client.post(URL, json=manager_item, headers=headers(token)))
    assert issues["manager_item_prize"].startswith("You run these teams")

    individual = _self_body([team.id], audience="telecaller", team_member_role=None)
    issues = _issues(await client.post(URL, json=individual, headers=headers(token)))
    assert issues["audience"] == "A self-funded contest is for your own teams."

    no_teams = _self_body([])
    issues = _issues(await client.post(URL, json=no_teams, headers=headers(token)))
    assert issues["team_ids"] == "Choose at least one of your teams."

    # Teams belong to a self-funded contest only (a legacy Sub Admin may still
    # author company contests; a scoped Team Manager may not).
    legacy_token, legacy_user, _legacy = await sub_admin_token()
    company_with_teams = _self_body([team.id], funding="company")
    issues = _issues(await client.post(URL, json=company_with_teams, headers=headers(legacy_token)))
    assert issues["team_ids"] == "Teams are chosen only for a self-funded contest."

    # The database refuses the same shapes (ck_contests_funding_shape).
    with pytest.raises(DBAPIError):
        await _seed_self_contest(
            legacy_user, [team], prize_kind="cash", member_item_prize=None, member_prize_paise=1
        )
    with pytest.raises(DBAPIError):
        await seed_contest(created_by=legacy_user, team_ids=[team.id])


async def test_maker_is_never_the_checker_and_admin_cannot_change_funding(
    client: AsyncClient,
) -> None:
    _token, tm_user, _profile, team, _member = await _team_manager()
    admin, admin_user = await admin_token()
    # A self-funded contest whose maker holds an Admin session.
    own = await _seed_self_contest(
        admin_user,
        [team],
        status="pending_approval",
        starts_on=today_ist() + timedelta(days=2),
        ends_on=today_ist() + timedelta(days=9),
    )
    response = await client.post(f"{URL}/{own.id}/approve", headers=headers(admin))
    assert response.status_code == 403, response.text

    pending = await _seed_self_contest(
        tm_user,
        [team],
        status="pending_approval",
        starts_on=today_ist() + timedelta(days=2),
        ends_on=today_ist() + timedelta(days=9),
    )
    current = (await client.get(f"{URL}/{pending.id}", headers=headers(admin))).json()
    editable = {
        key: current[key]
        for key in (
            "title",
            "description",
            "terms",
            "business_line",
            "audience",
            "team_member_role",
            "metric",
            "criteria",
            "win_mode",
            "top_n",
            "prize_paise",
            "manager_prize_paise",
            "member_prize_paise",
            "member_min_contribution",
            "budget_cap_paise",
            "starts_on",
            "ends_on",
            "start_time",
            "end_time",
            "prize_kind",
            "item_prize",
            "manager_item_prize",
            "member_item_prize",
            "funding",
            "team_ids",
        )
    }
    edit = {**editable, "expected_version": current["version"]}
    response = await client.put(
        f"{URL}/{pending.id}",
        json={**edit, "funding": "company", "team_ids": None, "member_prize_paise": 100},
        headers=headers(admin),
    )
    assert response.status_code == 422, response.text
    assert _issues(response)["funding"] == "Only the organiser can change who funds a contest."
    response = await client.put(
        f"{URL}/{pending.id}", json={**edit, "team_ids": []}, headers=headers(admin)
    )
    assert response.status_code == 422, response.text
    for field, value in (("business_line", "real_estate"), ("team_member_role", "employee")):
        response = await client.put(
            f"{URL}/{pending.id}", json={**edit, field: value}, headers=headers(admin)
        )
        assert response.status_code == 422, response.text
        assert _issues(response)[field] == (
            "Only the organiser can change who takes part in a self-funded contest."
        )
    response = await client.put(
        f"{URL}/{pending.id}", json={**edit, "title": "Team lunch week"}, headers=headers(admin)
    )
    assert response.status_code == 200, response.text
    assert response.json()["title"] == "Team lunch week"
    assert response.json()["funding"] == "self"


async def test_lost_teams_block_submit_and_approval(client: AsyncClient) -> None:
    token, _user, profile, team, _member = await _team_manager()
    created = await client.post(URL, json=_self_body([team.id]), headers=headers(token))
    assert created.status_code == 201, created.text
    contest_id = created.json()["id"]
    submitted = await client.post(f"{URL}/{contest_id}/submit", headers=headers(token))
    assert submitted.status_code == 200, submitted.text

    # The team moves to another manager while the contest waits for review.
    _, successor = await seed_staff(StaffRole.SUB_ADMIN)
    async with db_session.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            update(StaffTeam)
            .where(StaffTeam.id == team.id)
            .values(manager_staff_profile_uuid=successor.id)
        )
    admin, _ = await admin_token()
    response = await client.post(f"{URL}/{contest_id}/approve", headers=headers(admin))
    assert response.status_code == 422, response.text
    assert "no longer manages" in response.json()["detail"]
    response = await client.post(f"{URL}/{contest_id}/withdraw", headers=headers(token))
    assert response.status_code == 409, response.text
    cancelled = await client.post(
        f"{URL}/{contest_id}/cancel", json={"reason": "Team moved"}, headers=headers(token)
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert profile.id != successor.id


async def test_self_funded_contests_are_visible_only_to_their_teams(client: AsyncClient) -> None:
    token, tm_user, tm, team, (member_user, member) = await _team_manager()
    (
        _other_token,
        _other_user,
        other_tm,
        other_team,
        (stranger_user, stranger),
    ) = await _team_manager()
    legacy_token, legacy_user, _legacy = await sub_admin_token()
    contest = await _seed_self_contest(tm_user, [team], status="live")
    company = await seed_contest(created_by=legacy_user, status="live")

    async def visible(**context: Any) -> set[uuid.UUID]:
        rows = await as_role("SELECT id FROM contests", **context)
        return {row[0] for row in rows}

    tm_sees = await visible(user_uuid=tm_user.id, role="sub_admin", staff_profile_uuid=tm.id)
    assert contest.id in tm_sees and company.id in tm_sees
    other_sees = await visible(
        user_uuid=_other_user.id, role="sub_admin", staff_profile_uuid=other_tm.id
    )
    assert contest.id not in other_sees and company.id in other_sees
    member_sees = await visible(
        user_uuid=member_user.id,
        role="telecaller",
        business_line="loans",
        staff_profile_uuid=member.id,
    )
    assert contest.id in member_sees
    stranger_sees = await visible(
        user_uuid=stranger_user.id,
        role="telecaller",
        business_line="loans",
        staff_profile_uuid=stranger.id,
    )
    assert contest.id not in stranger_sees

    # Through the API: a scoped Team Manager lists and opens only their own
    # contests; a legacy Sub Admin keeps every company contest but not
    # another manager's self-funded one.
    def ids(response) -> set[uuid.UUID]:
        assert response.status_code == 200, response.text
        return {uuid.UUID(row["id"]) for row in response.json()["contests"]}

    assert ids(await client.get(URL, headers=headers(token))) == {contest.id}
    assert not ids(await client.get(URL, headers=headers(_other_token)))
    legacy_ids = ids(await client.get(URL, params={"limit": 200}, headers=headers(legacy_token)))
    assert company.id in legacy_ids and contest.id not in legacy_ids
    for caller, contest_id in (
        (_other_token, contest.id),
        (_other_token, company.id),
        (token, company.id),
        (legacy_token, contest.id),
    ):
        response = await client.get(f"{URL}/{contest_id}", headers=headers(caller))
        assert response.status_code == 404, response.text
    assert (await client.get(f"{URL}/{contest.id}", headers=headers(token))).status_code == 200

    # The organising scoped Team Manager follows the contest in My team.
    managed = await client.get("/api/v1/my-contests", headers=headers(token))
    assert managed.status_code == 200, managed.text
    row = next(row for row in managed.json()["contests"] if row["id"] == str(contest.id))
    assert row["my_role"] == "team_manager" and row["funding"] == "self"

    member_token = token_for(member_user, "telecaller", business_line="loans", staff_profile=member)
    mine = await client.get("/api/v1/my-contests", headers=headers(member_token))
    summary = next(row for row in mine.json()["contests"] if row["id"] == str(contest.id))
    assert summary["funding"] == "self" and summary["my_role"] == "team_member"
    assert summary["funded_by_name"]
    stranger_token = token_for(
        stranger_user, "telecaller", business_line="loans", staff_profile=stranger
    )
    theirs = await client.get("/api/v1/my-contests", headers=headers(stranger_token))
    assert str(contest.id) not in {row["id"] for row in theirs.json()["contests"]}
    response = await client.get(
        f"/api/v1/my-contests/{contest.id}", headers=headers(stranger_token)
    )
    assert response.status_code == 404

    # The database refuses a self-funded row for a team the author does not manage.
    insert = (
        "INSERT INTO contests (title, business_line, audience, team_member_role, metric, "
        "criteria, win_mode, prize_kind, member_item_prize, member_min_contribution, "
        "starts_on, ends_on, status, created_by_uuid, funding, team_ids) VALUES ("
        "'Lunch', 'loans', 'team', 'telecaller', 'calls_logged', "
        '\'{"version": 1, "activity": {"calls_logged_at_least": 1}}\', \'threshold\', '
        "'item', '{\"label\": \"Lunch\"}', 1, CURRENT_DATE + 1, CURRENT_DATE + 5, 'draft', "
        "CAST(:maker AS uuid), 'self', ARRAY[CAST(:team AS uuid)])"
    )
    with pytest.raises(DBAPIError):
        await as_role(
            insert,
            user_uuid=_other_user.id,
            role="sub_admin",
            staff_profile_uuid=other_tm.id,
            params={"maker": str(_other_user.id), "team": str(team.id)},
        )
    await as_role(
        insert,
        user_uuid=_other_user.id,
        role="sub_admin",
        staff_profile_uuid=other_tm.id,
        params={"maker": str(_other_user.id), "team": str(other_team.id)},
    )


def _inside_window() -> datetime:
    day = today_ist() - timedelta(days=2)
    return datetime.combine(day, time(12), tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(UTC)


async def _results(contest_id: uuid.UUID) -> list[ContestResult]:
    async with db_session.AsyncSessionLocal() as db:
        return list(
            await db.scalars(select(ContestResult).where(ContestResult.contest_uuid == contest_id))
        )


async def test_a_won_self_funded_contest_never_reaches_payouts(client: AsyncClient) -> None:
    _token, tm_user, tm, team, (_member_user, member) = await _team_manager()
    # Another manager's team works too, but is not in the contest.
    _o, _ou, _op, foreign_team, (_bystander_user, bystander) = await _team_manager()
    for caller in (member, bystander):
        lead = await seed_lead("loans", telecaller=caller)
        await seed_call(caller, lead, at=_inside_window())
    contest = await _seed_self_contest(
        tm_user,
        [team],
        status="live",
        starts_on=today_ist() - timedelta(days=10),
        ends_on=today_ist() - timedelta(days=1),
    )
    async with db_session.AsyncSessionLocal() as session:
        locked = await session.get(Contest, contest.id, with_for_update=True)
        assert await end_if_due(session, locked, datetime.now(UTC))
        await session.commit()
    rows = await _results(contest.id)
    # Only the chosen team takes part, and the organiser has no prize row.
    assert {row.team_uuid for row in rows} == {team.id}
    assert foreign_team.id != team.id and tm.id != _op.id
    assert {row.kind for row in rows} == {"team", "team_member"}

    admin, _ = await admin_token()
    response = await client.post(f"{URL}/{contest.id}/finalize", headers=headers(admin))
    assert response.status_code == 200, response.text
    won = next(row for row in await _results(contest.id) if row.kind == "team_member")
    assert won.won and won.prize_paise == 0 and won.item_prize["label"] == "Team lunch"
    assert won.payment_status == "unpaid" and won.staff_profile_uuid == member.id
    standings = await client.get(f"{URL}/{contest.id}/standings", headers=headers(admin))
    assert standings.json()["prize_total_paise"] == 0

    payout = await client.post(
        f"{URL}/{contest.id}/results/{won.id}/payout",
        json={"destination_type": "vpa", "destination": {"vpa": "winner@okhdfc"}},
        headers=headers(admin),
    )
    assert payout.status_code == 409, payout.text
    assert "self-funded" in payout.json()["detail"]
    assert not await contest_payouts.attach_payout(result_id=won.id, payout_id=uuid.uuid4())

    # The results can never carry money (trg_contest_results_self_funded_no_money).
    for values in (
        {"item_prize": None, "prize_paise": 500_00},
        {"payroll_item_id": uuid.uuid4()},
    ):
        with pytest.raises(DBAPIError, match="self-funded"):
            async with db_session.AsyncSessionLocal() as db, db.begin():
                await db.execute(
                    update(ContestResult).where(ContestResult.id == won.id).values(**values)
                )

    # The Team Manager hands over the lunch; the Admin records it, without money.
    awarded = await client.post(
        f"{URL}/{contest.id}/results/{won.id}/mark-paid",
        json={"reference": "Lunch on Friday"},
        headers=headers(admin),
    )
    assert awarded.status_code == 200, awarded.text
    final = next(row for row in await _results(contest.id) if row.id == won.id)
    assert final.payout_uuid is None and final.payroll_item_id is None
    assert final.payout_txn_uuid is None and final.prize_paise == 0


async def test_self_funded_prizes_never_reach_payroll_or_contest_reward_runs() -> None:
    """Source-query exclusion, proven without the trigger: inside one rolled
    back transaction the trigger is disabled and a self-funded result is forced
    to look like an owed cash prize; neither the payroll candidates nor the
    contest_reward candidates pick it up, while a company prize still flows."""
    manager, checker = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    month = payroll_month()
    policy = await attendance_policy(month)
    member = await enroll(
        StaffRole.TELECALLER,
        month,
        policy,
        checker,
        entered_by=checker,
        components={"Basic": 2_000_000},
    )
    await close_month(month)
    tm_user, tm = await seed_staff(StaffRole.SUB_ADMIN)
    async with db_session.AsyncSessionLocal() as db:
        member_profile = await db.get(StaffProfile, member.staff_profile_uuid)
    team = await seed_team(tm, "loans", "telecaller", [member_profile])
    window = {"starts_on": month, "ends_on": month + timedelta(days=9)}
    company = await seed_contest(
        created_by=tm_user,
        status="finalized",
        audience="telecaller",
        metric="calls_logged",
        criteria={"version": 1, "activity": {"calls_logged_at_least": 1}},
        prize_paise=500_00,
        **window,
    )
    self_funded = await _seed_self_contest(tm_user, [team], status="finalized", **window)
    async with db_session.AsyncSessionLocal() as db, db.begin():
        company_prize = ContestResult(
            contest_uuid=company.id,
            business_line="loans",
            kind="individual",
            staff_profile_uuid=member.staff_profile_uuid,
            recipient_user_uuid=member.id,
            won=True,
            qualified=True,
            prize_paise=500_00,
            payment_status="unpaid",
        )
        self_prize = ContestResult(
            contest_uuid=self_funded.id,
            business_line="loans",
            kind="team_member",
            team_uuid=team.id,
            staff_profile_uuid=member.staff_profile_uuid,
            recipient_user_uuid=member.id,
            won=True,
            qualified=True,
            prize_paise=0,
            item_prize=LUNCH,
            payment_status="unpaid",
        )
        db.add_all([company_prize, self_prize])

    async with db_session.AsyncSessionLocal() as db:
        await db.begin()
        await db.execute(
            text(
                "ALTER TABLE contest_results "
                "DISABLE TRIGGER trg_contest_results_self_funded_no_money"
            )
        )
        await db.execute(
            update(ContestResult)
            .where(ContestResult.id == self_prize.id)
            .values(item_prize=None, prize_paise=700_00)
        )
        owed = {reward.id for reward, _ in (await db.execute(award_query("loans"))).all()}
        assert company_prize.id in owed and self_prize.id not in owed

        start = await runs.claim(
            db, manager, RunPeriod(month=month, category="salary", business_line="loans")
        )
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        salary = next(x for x in await candidates(db, run) if x.recipient_id == member.id)
        assert salary.earned_awards == {str(company_prize.id): 500_00}
        assert salary.gross_paise >= 500_00
        await db.rollback()

    async with db_session.AsyncSessionLocal() as db:
        restored = await db.get(ContestResult, self_prize.id)
        assert restored.prize_paise == 0 and restored.item_prize == LUNCH
        enabled = await db.scalar(
            text(
                "SELECT tgenabled::text FROM pg_trigger "
                "WHERE tgname = 'trg_contest_results_self_funded_no_money'"
            )
        )
        assert enabled == "O"
