"""/api/v1/manager and the team-manager RLS reach (CS-019, migration e4f6a8c0b2d5).

API: a Sub Admin manager sees only their own live teams, members' analytics,
members' work and audited lead detail; non-members, other teams, other lines
and line staff are refused; reassignment stays inside the team, only for open
work, and is audited.

RLS (direct, as ``api_user``): reach exists only for the manager's own active
Sub Admin identity and only over members' rows in the team's line; it ends on
member removal, team archive and Sub Admin deactivation; it cannot be forged
with another account's auth uuid; an UPDATE cannot move work to a non-member.

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.security import create_access_token
from app.tests.test_admin_hierarchy_api import _headers, _primary_admin, _sub_admin
from app.tests.test_staff_teams_api import audit_actions, seed_line_staff, seed_team
from conftest import unique_mobile


async def _seed_lead(
    telecaller: uuid.UUID,
    *,
    business_line: str = "loans",
    status: str = "working",
    calls: tuple[str, ...] = (),
    name: str = "Team Lead",
) -> uuid.UUID:
    import app.db.session as session_mod
    from app.models.lead import Lead, LeadOrigin, LeadStatus
    from app.models.lead_activity import CallDisposition, InterestLevel, LeadActivity

    async with session_mod.AsyncSessionLocal() as db:
        lead = Lead(
            name=name,
            mobile=unique_mobile(),
            business_line=business_line,
            status=LeadStatus(status),
            origin=LeadOrigin.DIRECT,
            assigned_telecaller_profile_uuid=telecaller,
        )
        db.add(lead)
        await db.flush()
        for disposition in calls:
            db.add(
                LeadActivity(
                    lead_uuid=lead.id,
                    telecaller_staff_profile_uuid=telecaller,
                    business_line=business_line,
                    disposition=CallDisposition(disposition),
                    interest_level=InterestLevel.WARM if disposition == "connected" else None,
                    notes="Client asked for a callback after salary credit.",
                )
            )
        await db.commit()
        return lead.id


async def _seed_task(
    employee: uuid.UUID, raised_by: uuid.UUID, *, status: str = "in_progress"
) -> tuple[uuid.UUID, uuid.UUID]:
    import app.db.session as session_mod
    from app.models.task import Task, TaskStatus, TaskType

    lead_id = await _seed_lead(raised_by, name="Field Client")
    async with session_mod.AsyncSessionLocal() as db:
        task = Task(
            raised_by_staff_profile_uuid=raised_by,
            assigned_employee_profile_uuid=employee,
            business_line="loans",
            task_type=TaskType.DOCUMENT_COLLECTION,
            lead_uuid=lead_id,
            status=TaskStatus(status),
        )
        db.add(task)
        await db.commit()
        return task.id, lead_id


async def _assignee(lead_id: uuid.UUID) -> uuid.UUID | None:
    import app.db.session as session_mod
    from app.models.lead import Lead

    async with session_mod.AsyncSessionLocal() as db:
        return (await db.get(Lead, lead_id)).assigned_telecaller_profile_uuid


async def _set_profile_status(profile_id: uuid.UUID, status: str) -> None:
    import app.db.session as session_mod
    from app.models.profile import ProfileStatus, StaffProfile

    async with session_mod.AsyncSessionLocal() as db:
        (await db.get(StaffProfile, profile_id)).status = ProfileStatus(status)
        await db.commit()


async def _as_manager(
    auth_uuid: uuid.UUID, profile: uuid.UUID, sql: str, params: dict[str, Any] | None = None
) -> list[tuple]:
    """Run SQL as api_user with a Sub Admin's real RLS context."""
    engine = create_async_engine(
        settings.DATABASE_URL.replace("pgbouncer:5432", "postgres:5432"),
        poolclass=NullPool,
        connect_args={
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4()}__",
        },
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL ROLE api_user"))
            await conn.execute(
                text(
                    "SELECT set_config('app.auth_user_uuid', :auth, true),"
                    "set_config('app.role', 'sub_admin', true),"
                    "set_config('app.business_line', '', true),"
                    "set_config('app.client_profile_uuid', '', true),"
                    "set_config('app.agent_profile_uuid', '', true),"
                    "set_config('app.staff_profile_uuid', :profile, true),"
                    "set_config('app.platform_scope', 'true', true)"
                ),
                {"auth": str(auth_uuid), "profile": str(profile)},
            )
            result = await conn.execute(text(sql), params or {})
            return list(result.fetchall()) if result.returns_rows else [(result.rowcount,)]
    finally:
        await engine.dispose()


async def _telecaller_team(client: AsyncClient):
    token, manager_auth, manager, _ = await _sub_admin(client)
    _, asha = await seed_line_staff("telecaller", first_name="Asha")
    _, bala = await seed_line_staff("telecaller", first_name="Bala")
    _, outsider = await seed_line_staff("telecaller", first_name="Out")
    team_id = await seed_team(manager, [asha, bala])
    return token, manager_auth, manager, team_id, asha, bala, outsider


@pytest.mark.asyncio
async def test_manager_lists_only_own_live_teams(client: AsyncClient) -> None:
    token, _, _, team_id, _, _, _ = await _telecaller_team(client)
    other_token, _, other_manager, _ = await _sub_admin(client)
    await seed_team(other_manager, [])

    mine = await client.get("/api/v1/manager/teams", headers=_headers(token))
    assert mine.status_code == 200
    assert mine.headers["cache-control"] == "private, no-store"
    assert [t["id"] for t in mine.json()["teams"]] == [str(team_id)]
    assert [m["first_name"] for m in mine.json()["teams"][0]["members"]] == ["Asha", "Bala"]

    no_team_token, *_ = await _sub_admin(client)
    empty = await client.get("/api/v1/manager/teams", headers=_headers(no_team_token))
    assert empty.json() == {"teams": []}
    foreign = await client.get(
        f"/api/v1/manager/teams/{team_id}/overview", headers=_headers(other_token)
    )
    assert foreign.status_code == 404

    tele_auth, tele = await seed_line_staff("telecaller")
    tele_token = create_access_token(
        {
            "sub": str(tele_auth),
            "role": "telecaller",
            "business_line": "loans",
            "platform_scope": "false",
            "staff_profile_uuid": str(tele),
        }
    )
    assert (
        await client.get("/api/v1/manager/teams", headers=_headers(tele_token))
    ).status_code == 403


@pytest.mark.asyncio
async def test_overview_and_member_views_cover_members_only(client: AsyncClient) -> None:
    token, _, _, team_id, asha, bala, outsider = await _telecaller_team(client)
    asha_lead = await _seed_lead(asha, calls=("connected", "busy", "connected"))
    await _seed_lead(bala, calls=("no_answer",))
    await _seed_lead(outsider, calls=("connected",) * 5)

    overview = await client.get(
        f"/api/v1/manager/teams/{team_id}/overview?days=7", headers=_headers(token)
    )
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["range_days"] == 7
    totals = {k["key"]: k["value"] for k in body["totals"]}
    assert totals["calls"] == 4
    assert totals["active_leads"] == 2
    per_member = {
        m["member"]["first_name"]: {k["key"]: k["value"] for k in m["kpis"]}
        for m in body["members"]
    }
    assert per_member["Asha"]["calls"] == 3
    assert per_member["Bala"]["connect_rate"] == 0.0
    # Rates are averaged over members that have one: (66.7 + 0) / 2.
    assert totals["connect_rate"] == pytest.approx(33.35, abs=0.1)

    analytics = await client.get(
        f"/api/v1/manager/teams/{team_id}/members/{asha}/analytics", headers=_headers(token)
    )
    assert analytics.status_code == 200
    assert analytics.json()["trend"]["description"] == "Every call they logged, by outcome."

    work = await client.get(
        f"/api/v1/manager/teams/{team_id}/members/{asha}/work", headers=_headers(token)
    )
    assert work.status_code == 200
    assert work.json()["kind"] == "leads"
    [row] = work.json()["leads"]
    assert row["id"] == str(asha_lead)
    assert row["last_call"]["disposition"] == "connected"

    for path in ("analytics", "work"):
        refused = await client.get(
            f"/api/v1/manager/teams/{team_id}/members/{outsider}/{path}", headers=_headers(token)
        )
        assert refused.status_code == 404


@pytest.mark.asyncio
async def test_lead_detail_is_audited_and_limited_to_team_leads(client: AsyncClient) -> None:
    token, _, _, team_id, asha, _, outsider = await _telecaller_team(client)
    lead_id = await _seed_lead(asha, calls=("connected", "busy"))
    outsider_lead = await _seed_lead(outsider, calls=("connected",))

    detail = await client.get(
        f"/api/v1/manager/teams/{team_id}/leads/{lead_id}", headers=_headers(token)
    )
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["assigned_to"]["first_name"] == "Asha"
    assert len(body["activities"]) == 2
    assert body["activities"][0]["notes"].startswith("Client asked")
    assert await audit_actions(lead_id) == ["team_lead_viewed"]

    hidden = await client.get(
        f"/api/v1/manager/teams/{team_id}/leads/{outsider_lead}", headers=_headers(token)
    )
    assert hidden.status_code == 404
    assert await audit_actions(outsider_lead) == []


@pytest.mark.asyncio
async def test_reassign_lead_inside_team_only(client: AsyncClient) -> None:
    token, _, _, team_id, asha, bala, outsider = await _telecaller_team(client)
    lead_id = await _seed_lead(asha, status="working")
    closed = await _seed_lead(asha, status="closed")
    base = f"/api/v1/manager/teams/{team_id}/leads"

    to_outsider = await client.post(
        f"{base}/{lead_id}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(outsider)},
    )
    assert to_outsider.status_code == 422
    to_self = await client.post(
        f"{base}/{lead_id}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(asha)},
    )
    assert to_self.status_code == 422
    finished = await client.post(
        f"{base}/{closed}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(bala)},
    )
    assert finished.status_code == 409

    moved = await client.post(
        f"{base}/{lead_id}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(bala)},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json() == {
        "id": str(lead_id),
        "assigned_staff_profile_uuid": str(bala),
        "status": "assigned",
    }
    assert await _assignee(lead_id) == bala
    assert await audit_actions(lead_id) == ["team_lead_reassigned"]

    await _set_profile_status(asha, "suspended")
    back_to_suspended = await client.post(
        f"{base}/{lead_id}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(asha)},
    )
    assert back_to_suspended.status_code == 422


@pytest.mark.asyncio
async def test_employee_team_tasks_and_reassignment(client: AsyncClient) -> None:
    token, _, manager, _ = await _sub_admin(client)
    _, raiser = await seed_line_staff("telecaller")
    _, emp_a = await seed_line_staff("employee", first_name="Chitra")
    _, emp_b = await seed_line_staff("employee", first_name="Dev")
    team_id = await seed_team(manager, [emp_a, emp_b], member_role="employee")
    task_id, _ = await _seed_task(emp_a, raiser, status="in_progress")

    work = await client.get(
        f"/api/v1/manager/teams/{team_id}/members/{emp_a}/work", headers=_headers(token)
    )
    assert work.status_code == 200
    [row] = work.json()["tasks"]
    assert row["id"] == str(task_id)
    assert row["lead_name"] == "Field Client"

    overview = await client.get(
        f"/api/v1/manager/teams/{team_id}/overview", headers=_headers(token)
    )
    assert {k["key"]: k["value"] for k in overview.json()["totals"]}["open_tasks"] == 1

    moved = await client.post(
        f"/api/v1/manager/teams/{team_id}/tasks/{task_id}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(emp_b)},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "assigned"
    assert await audit_actions(task_id) == ["team_task_reassigned"]

    no_leads_here = await client.post(
        f"/api/v1/manager/teams/{team_id}/leads/{uuid.uuid4()}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(emp_b)},
    )
    assert no_leads_here.status_code == 404


@pytest.mark.asyncio
async def test_rls_reach_is_live_line_bound_and_unforgeable(client: AsyncClient) -> None:
    _, manager_auth, manager, _ = await _sub_admin(client)
    _, dual = await seed_line_staff("telecaller", "both")
    _, outsider = await seed_line_staff("telecaller")
    team_id = await seed_team(manager, [dual])
    loans_lead = await _seed_lead(dual, calls=("connected",))
    estate_lead = await _seed_lead(dual, business_line="real_estate", calls=("busy",))
    outsider_lead = await _seed_lead(outsider, calls=("connected",))
    ids = {"ids": [loans_lead, estate_lead, outsider_lead]}
    leads_sql = "SELECT id FROM leads WHERE id = ANY(:ids)"
    calls_sql = "SELECT lead_uuid FROM lead_activities WHERE lead_uuid = ANY(:ids)"

    assert await _as_manager(manager_auth, manager, leads_sql, ids) == [(loans_lead,)]
    assert await _as_manager(manager_auth, manager, calls_sql, ids) == [(loans_lead,)]
    names = await _as_manager(
        manager_auth, manager, "SELECT staff_code FROM staff_profiles WHERE id = :id", {"id": dual}
    )
    assert len(names) == 1
    # Member auth rows (password hash, email, income) stay closed; names come
    # only from the roster function and only for reached members.
    hidden = await _as_manager(
        manager_auth,
        manager,
        "SELECT a.id FROM auth_users a JOIN staff_profiles s ON s.auth_user_uuid = a.id "
        "WHERE s.id = :id",
        {"id": dual},
    )
    assert hidden == []
    roster = await _as_manager(
        manager_auth,
        manager,
        "SELECT staff_profile_uuid, first_name FROM team_roster_names(:ids)",
        {"ids": [dual, outsider]},
    )
    assert roster == [(dual, "Team")]

    # Another account cannot borrow the manager's staff profile id.
    forged = await _as_manager(uuid.uuid4(), manager, leads_sql, ids)
    assert forged == []

    # A manager has no UPDATE policy: a direct write matches nothing.
    for lead_id in (loans_lead, outsider_lead):
        untouched = await _as_manager(
            manager_auth,
            manager,
            "UPDATE leads SET assigned_telecaller_profile_uuid = :to WHERE id = :id",
            {"to": outsider, "id": lead_id},
        )
        assert untouched == [(0,)]
    # The confined function refuses a non-member target and a non-team lead.
    with pytest.raises(DBAPIError, match="not another active member"):
        await _as_manager(
            manager_auth,
            manager,
            "SELECT team_manager_reassign_lead(:id, :to)",
            {"id": loans_lead, "to": outsider},
        )
    with pytest.raises(DBAPIError, match="not in the caller's team"):
        await _as_manager(
            manager_auth,
            manager,
            "SELECT team_manager_reassign_lead(:id, :to)",
            {"id": outsider_lead, "to": dual},
        )
    assert await _assignee(loans_lead) == dual

    # Sub Admin deactivation ends reach at once, reactivation restores it.
    await _set_profile_status(manager, "suspended")
    assert await _as_manager(manager_auth, manager, leads_sql, ids) == []
    await _set_profile_status(manager, "active")
    assert await _as_manager(manager_auth, manager, leads_sql, ids) == [(loans_lead,)]

    # Removing the member ends reach without any token change.
    import app.db.session as session_mod
    from app.models.staff_team import StaffTeamMember

    async with session_mod.AsyncSessionLocal() as db:
        await db.delete(await db.get(StaffTeamMember, (team_id, dual)))
        await db.commit()
    assert await _as_manager(manager_auth, manager, leads_sql, ids) == []


@pytest.mark.asyncio
async def test_archived_team_and_teamless_sub_admin_reach_nothing(client: AsyncClient) -> None:
    _, manager_auth, manager, _ = await _sub_admin(client)
    _, member = await seed_line_staff("telecaller")
    team_id = await seed_team(manager, [member])
    lead_id = await _seed_lead(member)
    sql = "SELECT id FROM leads WHERE id = :id"

    _, other_auth, other_manager, _ = await _sub_admin(client)
    assert await _as_manager(other_auth, other_manager, sql, {"id": lead_id}) == []
    assert await _as_manager(manager_auth, manager, sql, {"id": lead_id}) == [(lead_id,)]

    import app.db.session as session_mod
    from app.models.staff_team import StaffTeam

    async with session_mod.AsyncSessionLocal() as db:
        team = await db.get(StaffTeam, team_id)
        team.archived_at = team.created_at
        await db.commit()
    assert await _as_manager(manager_auth, manager, sql, {"id": lead_id}) == []


def _member(team: dict, profile: uuid.UUID) -> dict:
    return next(m for m in team["members"] if m["staff_profile_uuid"] == str(profile))


@pytest.mark.asyncio
async def test_admin_team_reads_count_open_work_in_the_team_line(client: AsyncClient) -> None:
    """Admin reads and the add-member picker carry each person's open leads
    (Telecaller teams) or open tasks (Officer teams) in the team's line."""
    main_token, _, _ = await _primary_admin(client)
    manager_token, _, manager, _ = await _sub_admin(client)
    _, dual = await seed_line_staff("telecaller", "both", first_name="Dual")
    _, idle = await seed_line_staff("telecaller", first_name="Idle")
    _, officer = await seed_line_staff("employee", first_name="Officer")
    _, free_caller = await seed_line_staff("telecaller", first_name="Free")
    _, raiser = await seed_line_staff("telecaller", first_name="Raiser")
    callers = await seed_team(manager, [dual, idle])
    officers = await seed_team(manager, [officer], member_role="employee")
    await _seed_lead(dual, status="assigned")
    await _seed_lead(dual, status="working")
    await _seed_lead(dual, status="converted")
    await _seed_lead(dual, status="closed")
    await _seed_lead(dual, business_line="real_estate", status="working")
    await _seed_lead(free_caller, status="working")
    await _seed_task(officer, raiser, status="in_progress")
    await _seed_task(officer, raiser, status="blocked")
    await _seed_task(officer, raiser, status="completed")

    listed = await client.get("/api/v1/admin/teams", headers=_headers(main_token))
    assert listed.status_code == 200, listed.text
    teams = {team["id"]: team for team in listed.json()["teams"]}
    caller_team, officer_team = teams[str(callers)], teams[str(officers)]
    # Only assigned and working leads on the team's line count.
    assert _member(caller_team, dual)["open_leads"] == 2
    assert _member(caller_team, idle)["open_leads"] == 0
    assert _member(caller_team, dual)["open_tasks"] is None
    assert caller_team["manager"]["open_leads"] is None
    assert _member(officer_team, officer)["open_tasks"] == 2
    assert _member(officer_team, officer)["open_leads"] is None

    eligible = await client.get(
        "/api/v1/admin/teams/eligible?business_line=loans&member_role=telecaller",
        headers=_headers(main_token),
    )
    assert eligible.status_code == 200, eligible.text
    free = next(
        p for p in eligible.json()["members"] if p["staff_profile_uuid"] == str(free_caller)
    )
    assert free["open_leads"] == 1

    # The manager's own view of the team does not carry the Admin counts.
    manager_view = await client.get("/api/v1/manager/teams", headers=_headers(manager_token))
    assert manager_view.status_code == 200, manager_view.text
    mine = {team["id"]: team for team in manager_view.json()["teams"]}
    assert _member(mine[str(callers)], dual)["open_leads"] is None


@pytest.mark.asyncio
async def test_a_one_department_delegate_reads_only_that_departments_teams(
    client: AsyncClient,
) -> None:
    """Round 6 S5: an Admin granted the Teams page for Loans alone reads only
    Loans teams (and their open-work counts); a platform Admin reads both."""
    from app.tests.test_admin_hierarchy_api import _additional_admin, _grant_powers

    main_token, _, _ = await _primary_admin(client)
    _, _, manager, _ = await _sub_admin(client)
    _, loans_caller = await seed_line_staff("telecaller", first_name="LoansOnly")
    _, estate_caller = await seed_line_staff("telecaller", "real_estate", first_name="EstateOnly")
    loans_team = await seed_team(manager, [loans_caller])
    estate_team = await seed_team(manager, [estate_caller], business_line="real_estate")
    await _seed_lead(loans_caller, status="working")
    await _seed_lead(estate_caller, business_line="real_estate", status="working")

    everything = await client.get("/api/v1/admin/teams", headers=_headers(main_token))
    assert everything.status_code == 200, everything.text
    assert {str(loans_team), str(estate_team)} <= {t["id"] for t in everything.json()["teams"]}

    delegate_token, _, delegate = await _additional_admin(client)
    main = _headers(main_token)
    await _grant_powers(
        client, main, delegate, [{"action": "admin_teams.get_teams", "scope": "loans"}]
    )
    scoped = await client.get("/api/v1/admin/teams", headers=_headers(delegate_token))
    assert scoped.status_code == 200, scoped.text
    teams = {team["id"]: team for team in scoped.json()["teams"]}
    assert str(loans_team) in teams
    assert str(estate_team) not in teams
    assert {team["business_line"] for team in teams.values()} == {"loans"}
    assert _member(teams[str(loans_team)], loans_caller)["open_leads"] == 1

    # Both departments granted: both teams again.
    await _grant_powers(
        client,
        main,
        delegate,
        [
            {"action": "admin_teams.get_teams", "scope": "loans"},
            {"action": "admin_teams.get_teams", "scope": "real_estate"},
        ],
    )
    both = await client.get("/api/v1/admin/teams", headers=_headers(delegate_token))
    assert {str(loans_team), str(estate_team)} <= {t["id"] for t in both.json()["teams"]}
    await _grant_powers(client, main, delegate, [])

    # The service filter holds on its own, without the RLS policy behind it
    # (an owner session bypasses RLS).
    import app.db.session as session_mod
    from app.services.staff_teams import list_teams

    async with session_mod.AsyncSessionLocal() as db:
        loans_only = {t.id for t in await list_teams(db, include_archived=False, lines={"loans"})}
        every = {t.id for t in await list_teams(db, include_archived=False)}
    assert loans_team in loans_only and estate_team not in loans_only
    assert {loans_team, estate_team} <= every


@pytest.mark.asyncio
async def test_moving_a_telecaller_keeps_their_leads_and_moves_manager_reach(
    client: AsyncClient,
) -> None:
    """Round 6 decision: leads stay with an employee who changes team. The old
    team's manager loses read access to them at once and the new team's
    manager gains it, through the real RLS reach and the manager API."""
    main_token, _, _ = await _primary_admin(client)
    old_token, old_auth, old_manager, _ = await _sub_admin(client)
    new_token, new_auth, new_manager, _ = await _sub_admin(client)
    _, mover = await seed_line_staff("telecaller", first_name="Mover")
    _, stayer = await seed_line_staff("telecaller", first_name="Stayer")
    team_a = await seed_team(old_manager, [mover, stayer])
    team_b = await seed_team(new_manager, [])
    assigned = await _seed_lead(mover, status="assigned", calls=("connected",))
    working = await _seed_lead(mover, status="working")
    closed = await _seed_lead(mover, status="closed")
    stayer_lead = await _seed_lead(stayer, status="working")
    mover_leads = {assigned, working, closed}
    ids = {"ids": [*mover_leads, stayer_lead]}
    leads_sql = "SELECT id FROM leads WHERE id = ANY(:ids)"
    calls_sql = "SELECT lead_uuid FROM lead_activities WHERE lead_uuid = ANY(:ids)"

    async def reads(auth: uuid.UUID, profile: uuid.UUID, sql: str = leads_sql) -> set:
        return {row[0] for row in await _as_manager(auth, profile, sql, ids)}

    before = await client.get("/api/v1/admin/teams", headers=_headers(main_token))
    old_team = next(t for t in before.json()["teams"] if t["id"] == str(team_a))
    assert _member(old_team, mover)["open_leads"] == 2
    assert await reads(old_auth, old_manager) == mover_leads | {stayer_lead}
    assert await reads(new_auth, new_manager) == set()

    # The Main Admin moves the Telecaller: remove from A, then add to B.
    removed = await client.delete(
        f"/api/v1/admin/teams/{team_a}/members/{mover}", headers=_headers(main_token)
    )
    assert removed.status_code == 200, removed.text
    assert [m["staff_profile_uuid"] for m in removed.json()["members"]] == [str(stayer)]
    added = await client.post(
        f"/api/v1/admin/teams/{team_b}/members/{mover}", headers=_headers(main_token)
    )
    assert added.status_code == 200, added.text
    assert _member(added.json(), mover)["open_leads"] == 2

    # The leads are untouched: same Telecaller, same status.
    import app.db.session as session_mod
    from app.models.lead import Lead

    async with session_mod.AsyncSessionLocal() as db:
        stored = list(await db.scalars(select(Lead).where(Lead.id.in_(mover_leads))))
    assert {lead.assigned_telecaller_profile_uuid for lead in stored} == {mover}
    assert {lead.status.value for lead in stored} == {"assigned", "working", "closed"}
    assert len(stored) == 3

    # RLS: the old manager keeps only the member who stayed; the new manager
    # reads every lead of the member who joined, and their calls.
    assert await reads(old_auth, old_manager) == {stayer_lead}
    assert await reads(new_auth, new_manager) == mover_leads
    assert await reads(old_auth, old_manager, calls_sql) == set()
    assert await reads(new_auth, new_manager, calls_sql) == {assigned}

    # Manager API: the new manager works the open leads, the old one cannot.
    work = await client.get(
        f"/api/v1/manager/teams/{team_b}/members/{mover}/work?scope=open",
        headers=_headers(new_token),
    )
    assert work.status_code == 200, work.text
    assert {row["id"] for row in work.json()["leads"]} == {str(assigned), str(working)}
    detail = await client.get(
        f"/api/v1/manager/teams/{team_b}/leads/{assigned}", headers=_headers(new_token)
    )
    assert detail.status_code == 200, detail.text
    gone = await client.get(
        f"/api/v1/manager/teams/{team_a}/members/{mover}/work", headers=_headers(old_token)
    )
    assert gone.status_code == 404
    hidden = await client.get(
        f"/api/v1/manager/teams/{team_a}/leads/{assigned}", headers=_headers(old_token)
    )
    assert hidden.status_code == 404
    old_work = await client.get(
        f"/api/v1/manager/teams/{team_a}/work?scope=all", headers=_headers(old_token)
    )
    assert {row["id"] for row in old_work.json()["leads"]} == {str(stayer_lead)}
