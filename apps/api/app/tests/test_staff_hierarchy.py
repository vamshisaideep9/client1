"""GET /finance/me/hierarchy: each caller's own reporting chain and direct reports."""

import json
import re
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from app.db import session as database
from app.models.profile import (
    AgentProfile,
    ProfileStatus,
    StaffProfile,
    StaffRole,
    SubAdminAccessProfile,
)
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.models.user import User, UserStatus
from app.tests.contest_support import (
    headers,
    main_admin_identity,
    main_admin_token,
    seed_agent,
    seed_staff,
    seed_user,
    token_for,
)

PATH = "/api/v1/finance/me/hierarchy"
UUID_TEXT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
FORBIDDEN_KEYS = {
    "id",
    "email",
    "personal_email",
    "mobile",
    "phone",
    "alternative_number",
    "salary",
    "staff_profile_uuid",
    "auth_user_uuid",
    "agent_profile_ids",
}


def name(user: User) -> str:
    return f"{user.first_name} {user.last_name}"


def level(relation: str, user: User, profile: StaffProfile, role_label: str) -> dict:
    return {
        "relation": relation,
        "name": name(user),
        "role_label": role_label,
        "designation": profile.designation,
        "code": profile.staff_code,
    }


def keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for item in value.values() for k in keys(item)}
    if isinstance(value, list):
        return {k for item in value for k in keys(item)}
    return set()


def assert_minimal(body: dict, *users: User) -> None:
    """Only display fields: no contact keys, no internal ids, no contact values."""
    raw = json.dumps(body)
    assert not keys(body) & FORBIDDEN_KEYS
    assert UUID_TEXT.search(raw) is None
    for user in users:
        assert all(value not in raw for value in (user.mobile, user.email) if value)


async def make_team(manager: StaffProfile, line: str, role: str, team_name: str, *members):
    async with database.AsyncSessionLocal() as db, db.begin():
        team = StaffTeam(
            name=team_name,
            business_line=line,
            member_role=role,
            manager_staff_profile_uuid=manager.id,
        )
        db.add(team)
        await db.flush()
        for member in members:
            db.add(
                StaffTeamMember(staff_profile_uuid=member.id, team_uuid=team.id, business_line=line)
            )
    return team


async def report_to(sub_admin: StaffProfile, supervisor: StaffProfile) -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            text("UPDATE sub_admin_supervision SET supervisor_id=:sup WHERE staff_id=:id"),
            {"sup": supervisor.id, "id": sub_admin.id},
        )


async def set_staff_status(profile: StaffProfile, status: ProfileStatus) -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        (await db.get(StaffProfile, profile.id)).status = status


@pytest.mark.asyncio
async def test_chains_downlines_and_privacy(client):
    main_user, main = await main_admin_identity()
    async with database.AsyncSessionLocal() as db:
        main_user = await db.get(User, main_user.id)
    main_level = level("Main Admin", main_user, main, "Main Admin")

    # An Additional Admin on reviewed (empty) grants: the endpoint is personal.
    branch_user, branch = await seed_staff(StaffRole.ADMIN, first_name="Branch")
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            text("UPDATE admin_authorities SET legacy=false, grants='[]' WHERE staff_id=:id"),
            {"id": branch.id},
        )
        (await db.get(StaffProfile, branch.id)).designation = "Regional Head"
    branch.designation = "Regional Head"
    branch_level = level("Supervising Admin", branch_user, branch, "Admin")

    # Team Manager supervised by the Additional Admin, with Team Manager and
    # Relationship Manager grants on Loans only.
    manager_user, manager = await seed_staff(StaffRole.SUB_ADMIN, first_name="Manager")
    await report_to(manager, branch)
    _, amy = await seed_agent("loans", first_name="Amy")
    amy_user = await _user(amy.auth_user_uuid)
    _, zed = await seed_agent("loans", first_name="Zed")
    zed_user = await _user(zed.auth_user_uuid)
    _, idle_agent = await seed_agent("loans", first_name="Idle")
    _, gone_agent = await seed_agent("loans", first_name="Gone")
    _, estate_agent = await seed_agent("real_estate", first_name="Estate")
    async with database.AsyncSessionLocal() as db, db.begin():
        (await db.get(AgentProfile, idle_agent.id)).status = ProfileStatus.INACTIVE
        (await db.get(User, gone_agent.auth_user_uuid)).status = UserStatus.SUSPENDED
        db.add(
            SubAdminAccessProfile(
                staff_profile_uuid=manager.id,
                status="active",
                version=1,
                grants=[
                    {
                        "assignment": "relationship_manager",
                        "business_line": "loans",
                        "actions": ["view"],
                        "agent_profile_ids": [
                            str(agent.id)
                            for agent in (zed, amy, idle_agent, gone_agent, estate_agent)
                        ],
                    },
                    {"assignment": "team_manager", "business_line": "loans", "actions": ["view"]},
                ],
            )
        )

    caller_user, caller = await seed_staff(
        StaffRole.TELECALLER, business_line="loans", first_name="Caller"
    )
    resting_user, resting = await seed_staff(
        StaffRole.TELECALLER, business_line="loans", first_name="Resting"
    )
    _, archived_member = await seed_staff(
        StaffRole.TELECALLER, business_line="loans", first_name="Archived"
    )
    archived = await make_team(manager, "loans", "telecaller", "Archived squad", archived_member)
    async with database.AsyncSessionLocal() as db, db.begin():
        (await db.get(StaffTeam, archived.id)).archived_at = datetime.now(UTC)
    await make_team(manager, "loans", "telecaller", "Hierarchy loans team", caller, resting)
    await set_staff_status(resting, ProfileStatus.INACTIVE)
    # Without a Real Estate Team Manager grant this team is not shown as a report.
    _, estate_member = await seed_staff(StaffRole.EMPLOYEE, business_line="real_estate")
    await make_team(manager, "real_estate", "employee", "Estate officers", estate_member)

    # A Team Manager who reports directly to the Main Admin.
    direct_user, direct = await seed_staff(StaffRole.SUB_ADMIN, first_name="0Direct")
    officer_user, officer = await seed_staff(
        StaffRole.EMPLOYEE, business_line="real_estate", first_name="Officer"
    )
    await make_team(direct, "real_estate", "employee", "Site officers", officer)

    # A Team Manager who is no longer active is skipped, not replaced.
    idle_user, idle = await seed_staff(StaffRole.SUB_ADMIN, first_name="Idle")
    await report_to(idle, branch)
    orphan_user, orphan = await seed_staff(
        StaffRole.TELECALLER, business_line="loans", first_name="Orphan"
    )
    await make_team(idle, "loans", "telecaller", "Idle team", orphan)
    await set_staff_status(idle, ProfileStatus.INACTIVE)

    def staff_auth(user, role, profile, line=""):
        scope = "true" if role in ("admin", "sub_admin") else "line"
        return headers(
            token_for(user, role, business_line=line, platform_scope=scope, staff_profile=profile)
        )

    # Telecaller: team -> Team Manager -> Supervising Admin -> Main Admin.
    res = await client.get(PATH, headers=staff_auth(caller_user, "telecaller", caller, "loans"))
    assert res.status_code == 200, res.text
    assert "no-store" in res.headers["cache-control"]
    body = res.json()
    assert body["me"] == {
        "name": name(caller_user),
        "role_label": "Telecaller",
        "designation": None,
        "code": caller.staff_code,
    }
    assert body["sub_admins"] == []
    assert body["departments"] == [
        {
            "department": "loans",
            "team": "Hierarchy loans team",
            "chain": [
                level("Team Manager", manager_user, manager, "Sub Admin"),
                branch_level,
                main_level,
            ],
            "teams": [],
            "agents": [],
        }
    ]
    assert_minimal(body, caller_user, manager_user, branch_user, main_user)

    # Officer whose manager reports to the Main Admin: Main Admin appears once.
    res = await client.get(
        PATH, headers=staff_auth(officer_user, "employee", officer, "real_estate")
    )
    assert res.status_code == 200, res.text
    (department,) = res.json()["departments"]
    assert department["team"] == "Site officers"
    assert department["chain"] == [
        level("Team Manager", direct_user, direct, "Sub Admin"),
        main_level,
    ]

    # Inactive Team Manager is omitted; the team and the levels above remain.
    res = await client.get(PATH, headers=staff_auth(orphan_user, "telecaller", orphan, "loans"))
    (department,) = res.json()["departments"]
    assert department["team"] == "Idle team"
    assert department["chain"] == [branch_level, main_level]

    # An archived team is not a reporting line.
    archived_user = await _user(archived_member.auth_user_uuid)
    res = await client.get(
        PATH, headers=staff_auth(archived_user, "telecaller", archived_member, "loans")
    )
    assert res.json()["departments"] == [
        {"department": "loans", "team": None, "chain": [main_level], "teams": [], "agents": []}
    ]

    # Sub Admin: Supervising Admin -> Main Admin, with their team and Agents.
    res = await client.get(PATH, headers=staff_auth(manager_user, "sub_admin", manager))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["me"]["role_label"] == "Sub Admin"
    assert body["me"]["code"] == manager.staff_code
    assert body["sub_admins"] == []
    assert body["departments"] == [
        {
            "department": "loans",
            "team": None,
            "chain": [branch_level, main_level],
            "teams": [
                {
                    "name": "Hierarchy loans team",
                    "department": "loans",
                    "member_role": "telecaller",
                    "members": [
                        {
                            "name": name(caller_user),
                            "role_label": "Telecaller",
                            "designation": None,
                            "code": caller.staff_code,
                        }
                    ],
                }
            ],
            "agents": [
                {"name": name(amy_user), "code": amy.agent_code},
                {"name": name(zed_user), "code": zed.agent_code},
            ],
        }
    ]
    assert_minimal(body, manager_user, caller_user, resting_user, amy_user, zed_user)

    # Additional Admin: Main Admin above, supervised active Sub Admins below.
    res = await client.get(PATH, headers=staff_auth(branch_user, "admin", branch))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["me"] == {
        "name": name(branch_user),
        "role_label": "Admin",
        "designation": "Regional Head",
        "code": branch.staff_code,
    }
    assert body["departments"] == [
        {"department": None, "team": None, "chain": [main_level], "teams": [], "agents": []}
    ]
    # Like the supervision roster, direct reports need the roster-viewing grant.
    assert body["sub_admins"] == []
    assert manager.staff_code not in res.text
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            text(
                "UPDATE admin_authorities SET grants="
                """'[{"action":"staff.view","scope":"platform"}]' WHERE staff_id=:id"""
            ),
            {"id": branch.id},
        )
    res = await client.get(PATH, headers=staff_auth(branch_user, "admin", branch))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["sub_admins"] == [
        {
            "name": name(manager_user),
            "code": manager.staff_code,
            "designation": None,
            "assignments": ["relationship_manager", "team_manager"],
        }
    ]
    assert idle.staff_code not in res.text
    assert_minimal(body, branch_user, manager_user, idle_user)

    # Main Admin: top of the chain, with the Sub Admins reporting directly.
    res = await client.get(PATH, headers=headers(await main_admin_token()))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["me"]["role_label"] == "Main Admin"
    assert body["me"]["code"] == main.staff_code
    assert body["departments"][0]["chain"] == []
    assert len(body["sub_admins"]) <= 200
    assert {
        "name": name(direct_user),
        "code": direct.staff_code,
        "designation": None,
        "assignments": [],
    } in body["sub_admins"]
    assert manager.staff_code not in res.text
    assert_minimal(body, main_user, direct_user)


@pytest.mark.asyncio
async def test_agents_clients_and_unbound_sessions_are_refused(client):
    agent_user, agent = await seed_agent("loans")
    agent_auth = token_for(agent_user, "agent", business_line="loans", agent_profile=agent)
    assert (await client.get(PATH, headers=headers(agent_auth))).status_code == 403
    client_user = await seed_user("Hierarchy", "Client")
    client_auth = token_for(client_user, "client", business_line="loans")
    assert (await client.get(PATH, headers=headers(client_auth))).status_code == 403

    # A staff token is honoured only for its own live profile and role.
    user, staff = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    other_user, _ = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    stolen = token_for(other_user, "telecaller", business_line="loans", staff_profile=staff)
    assert (await client.get(PATH, headers=headers(stolen))).status_code == 403
    wrong_role = token_for(user, "employee", business_line="loans", staff_profile=staff)
    assert (await client.get(PATH, headers=headers(wrong_role))).status_code == 403
    missing = token_for(user, "telecaller", business_line="loans")
    assert (await client.get(PATH, headers=headers(missing))).status_code == 403
    own = headers(token_for(user, "telecaller", business_line="loans", staff_profile=staff))
    # The endpoint takes no lookup input: a query naming someone else is ignored.
    other = await client.get(PATH, headers=own, params={"staff_id": str(uuid.uuid4())})
    assert other.status_code == 200 and other.json()["me"]["code"] == staff.staff_code
    await set_staff_status(staff, ProfileStatus.INACTIVE)
    assert (await client.get(PATH, headers=own)).status_code == 403


async def _user(user_id) -> User:
    async with database.AsyncSessionLocal() as db:
        return await db.get(User, user_id)
