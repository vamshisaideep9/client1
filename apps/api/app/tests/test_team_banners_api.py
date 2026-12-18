"""Round 5, item 2: team banners follow the creator's current hierarchy.

Seeds real actors (audit and notification rows reference auth_users) and reads
the feed through the API, so the SECURITY DEFINER ``team_banner_feed`` function,
the owner-session service and managed-Admin route authorization are exercised
together. Requires the PostgreSQL + Redis test harness.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select, text

from app.core.security import create_access_token
from app.db import session as database
from app.models.audit_log import AuditLog
from app.models.notification import Notification
from app.models.profile import (
    AgentProfile,
    ProfileStatus,
    StaffProfile,
    StaffRole,
    SubAdminAccessProfile,
)
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.models.team_banner import TeamBanner, TeamBannerMedia
from app.models.user import User
from app.tests.contest_support import (
    headers,
    main_admin_identity,
    seed_agent,
    seed_staff,
    seed_user,
)

API = "/api/v1/team-banners"
YOUTUBE = "dQw4w9WgXcQ"
UUID_TEXT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
FEED_KEYS = {
    "id",
    "title",
    "body",
    "cta_path",
    "cta_label",
    "media_kind",
    "media_url",
    "youtube_video_id",
    "starts_at",
    "ends_at",
}


@pytest.fixture(autouse=True)
async def _no_leftover_banners():
    """The feed is bounded and Main Admin banners reach everyone: start clean."""
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(delete(TeamBanner))
        await db.execute(delete(TeamBannerMedia))
    yield


# ---------------------------------------------------------------------------
# Seeding
# ---------------------------------------------------------------------------


@dataclass
class Person:
    user: User
    profile: object
    headers: dict[str, str]


@dataclass
class World:
    people: dict[str, Person] = field(default_factory=dict)
    teams: dict[str, StaffTeam] = field(default_factory=dict)

    def __getitem__(self, name: str) -> Person:
        return self.people[name]


def _token(user, role, *, line="", scope="line", staff=None, agent=None) -> dict[str, str]:
    claims = {
        "sub": str(user.id),
        "role": role,
        "business_line": line,
        "platform_scope": scope,
        "session_version": user.session_version,
    }
    if staff is not None:
        claims["staff_profile_uuid"] = str(staff.id)
    if agent is not None:
        claims["agent_profile_uuid"] = str(agent.id)
    return headers(create_access_token(claims))


def _staff_headers(user, role, profile, line="") -> dict[str, str]:
    scope = "true" if role in ("admin", "sub_admin") else "line"
    return _token(user, role, line=line, scope=scope, staff=profile)


async def _staff(role: StaffRole, name: str, line: str | None = None) -> Person:
    user, profile = await seed_staff(role, business_line=line, first_name=name)
    return Person(user, profile, _staff_headers(user, role.value, profile, line or ""))


async def _agent(line: str, name: str) -> Person:
    user, profile = await seed_agent(line, first_name=name)
    return Person(user, profile, _token(user, "agent", line=line, agent=profile))


async def _report_to(sub_admin: Person, supervisor: Person) -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            text("UPDATE sub_admin_supervision SET supervisor_id=:sup WHERE staff_id=:id"),
            {"sup": supervisor.profile.id, "id": sub_admin.profile.id},
        )


async def _grants(sub_admin: Person, grants: list[dict], status: str = "active") -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        row = await db.get(SubAdminAccessProfile, sub_admin.profile.id)
        if row is None:
            db.add(
                SubAdminAccessProfile(
                    staff_profile_uuid=sub_admin.profile.id,
                    status=status,
                    version=1,
                    grants=grants,
                )
            )
        else:
            row.status, row.grants, row.version = status, grants, row.version + 1


def _tm(line: str) -> dict:
    return {"assignment": "team_manager", "business_line": line, "actions": ["view"]}


def _rm(line: str, *agents: Person) -> dict:
    return {
        "assignment": "relationship_manager",
        "business_line": line,
        "actions": ["view"],
        "agent_profile_ids": sorted(str(agent.profile.id) for agent in agents),
    }


async def _team(manager: Person, line: str, role: str, name: str, *members: Person) -> StaffTeam:
    async with database.AsyncSessionLocal() as db, db.begin():
        team = StaffTeam(
            name=name,
            business_line=line,
            member_role=role,
            manager_staff_profile_uuid=manager.profile.id,
        )
        db.add(team)
        await db.flush()
        for member in members:
            db.add(
                StaffTeamMember(
                    staff_profile_uuid=member.profile.id, team_uuid=team.id, business_line=line
                )
            )
    return team


async def build_world() -> World:
    """Main Admin -> Additional Admins A (managed grants) and B (legacy) -> Sub Admins.

    tm_a (supervised by A): Team Manager on Loans (telecaller team T1 with
    tele1/tele2, officer team T1e with emp1, and a Real Estate team without a
    Real Estate grant) and Relationship Manager on Loans for agent1.
    tm_b (supervised by B): Team Manager on Loans, team T2 with tele3.
    rm_c (supervised by Main): Relationship Manager on Real Estate for agent_re.
    media_x (supervised by Main): a Media Sub Admin only.
    """
    world = World()
    main_user, main_profile = await main_admin_identity()
    async with database.AsyncSessionLocal() as db:
        main_user = await db.get(User, main_user.id)
    world.people["main"] = Person(
        main_user, main_profile, _staff_headers(main_user, "admin", main_profile)
    )
    world.people["admin_a"] = await _staff(StaffRole.ADMIN, "AdminA")
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            text("UPDATE admin_authorities SET legacy=false, grants='[]' WHERE staff_id=:id"),
            {"id": world["admin_a"].profile.id},
        )
    world.people["admin_b"] = await _staff(StaffRole.ADMIN, "AdminB")
    for name in ("tm_a", "tm_b", "rm_c", "media_x"):
        world.people[name] = await _staff(StaffRole.SUB_ADMIN, name)
    for name, line in (
        ("tele1", "loans"),
        ("tele2", "loans"),
        ("tele3", "loans"),
        ("tele_re", "real_estate"),
    ):
        world.people[name] = await _staff(StaffRole.TELECALLER, name, line)
    world.people["emp1"] = await _staff(StaffRole.EMPLOYEE, "emp1", "loans")
    world.people["agent1"] = await _agent("loans", "agent1")
    world.people["agent2"] = await _agent("loans", "agent2")
    world.people["agent_re"] = await _agent("real_estate", "agentre")
    client_user = await seed_user("Client", "Viewer")
    world.people["client"] = Person(
        client_user,
        None,
        headers(
            create_access_token(
                {"sub": str(client_user.id), "role": "client", "business_line": "loans"}
            )
        ),
    )

    await _report_to(world["tm_a"], world["admin_a"])
    await _report_to(world["tm_b"], world["admin_b"])
    await _report_to(world["rm_c"], world["main"])
    await _report_to(world["media_x"], world["main"])
    await _grants(world["tm_a"], [_rm("loans", world["agent1"]), _tm("loans")])
    await _grants(world["tm_b"], [_tm("loans")])
    await _grants(world["rm_c"], [_rm("real_estate", world["agent_re"])])
    await _grants(
        world["media_x"],
        [{"assignment": "media_sub_admin", "business_line": "loans", "actions": ["view"]}],
    )
    world.teams["t1"] = await _team(
        world["tm_a"], "loans", "telecaller", "T1", world["tele1"], world["tele2"]
    )
    world.teams["t1e"] = await _team(world["tm_a"], "loans", "employee", "T1e", world["emp1"])
    world.teams["tr"] = await _team(
        world["tm_a"], "real_estate", "telecaller", "TR", world["tele_re"]
    )
    world.teams["t2"] = await _team(world["tm_b"], "loans", "telecaller", "T2", world["tele3"])
    return world


def window(start_offset=timedelta(minutes=-5), length=timedelta(days=2)) -> dict[str, str]:
    start = datetime.now(UTC) + start_offset
    return {"starts_at": start.isoformat(), "ends_at": (start + length).isoformat()}


def banner_body(title: str, **extra) -> dict:
    return {"title": title, "youtube_url": f"https://youtu.be/{YOUTUBE}", **window(), **extra}


async def create(client, person: Person, title: str, expected=201, **extra) -> dict:
    response = await client.post(API, json=banner_body(title, **extra), headers=person.headers)
    assert response.status_code == expected, response.text
    return response.json()


def refused_fields(body: dict) -> list[str]:
    """The body fields a 422 names, so the form can show each message there."""
    assert all(issue["loc"][0] == "body" for issue in body["detail"])
    return [".".join(str(part) for part in issue["loc"][1:]) for issue in body["detail"]]


async def feed_titles(client, person: Person) -> set[str]:
    response = await client.get(f"{API}/feed", headers=person.headers)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    return {item["title"] for item in response.json()["items"]}


async def assert_audience(client, world: World, title: str, viewers: set[str]) -> None:
    for name in world.people:
        seen = title in await feed_titles(client, world[name])
        assert seen == (name in viewers), f"{name} {'saw' if seen else 'missed'} {title}"


async def approve(client, reviewer: Person, banner: dict, expected=200, note=None):
    response = await client.post(
        f"{API}/{banner['id']}/approve",
        json={"expected_version": banner["version"], "note": note},
        headers=reviewer.headers,
    )
    assert response.status_code == expected, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Audience matrix
# ---------------------------------------------------------------------------

EVERYONE = {
    "admin_a",
    "admin_b",
    "tm_a",
    "tm_b",
    "rm_c",
    "media_x",
    "tele1",
    "tele2",
    "tele3",
    "tele_re",
    "emp1",
    "agent1",
    "agent2",
    "agent_re",
}


@pytest.mark.asyncio
async def test_creator_audience_matrix(client):
    world = await build_world()

    everyone = await create(client, world["main"], "Main everyone")
    assert everyone["status"] == "approved"
    assert everyone["auto_approved"] is True and everyone["creator_kind"] == "main_admin"
    await assert_audience(client, world, "Main everyone", EVERYONE)

    await create(
        client,
        world["main"],
        "Main loans telecallers and agents",
        audience_roles=["telecaller", "agent"],
        business_line="loans",
    )
    await assert_audience(
        client,
        world,
        "Main loans telecallers and agents",
        {"tele1", "tele2", "tele3", "agent1", "agent2"},
    )
    await create(
        client,
        world["main"],
        "Main estate sub admins",
        audience_roles=["sub_admin"],
        business_line="real_estate",
    )
    await assert_audience(client, world, "Main estate sub admins", {"rm_c"})

    branch = await create(client, world["admin_a"], "Branch A")
    assert branch["creator_kind"] == "admin" and branch["status"] == "approved"
    # Supervised Sub Admin, members of their Loans teams (not the Real Estate team
    # without a Real Estate grant) and their Relationship Manager Agent.
    await assert_audience(client, world, "Branch A", {"tm_a", "tele1", "tele2", "emp1", "agent1"})
    await create(client, world["admin_a"], "Branch A estate", business_line="real_estate")
    await assert_audience(client, world, "Branch A estate", set())
    await create(client, world["admin_b"], "Branch B")
    await assert_audience(client, world, "Branch B", {"tm_b", "tele3"})

    # A Sub Admin holding both grants must say which one the banner is from.
    both = await client.post(
        API, json=banner_body("Ambiguous", business_line="loans"), headers=world["tm_a"].headers
    )
    assert both.status_code == 422
    assert refused_fields(both.json()) == ["as_kind"]
    team = await create(
        client, world["tm_a"], "Team A", as_kind="team_manager", business_line="loans"
    )
    assert team["status"] == "pending_approval" and team["auto_approved"] is False
    some = await create(
        client,
        world["tm_a"],
        "Team A telecallers",
        as_kind="team_manager",
        business_line="loans",
        team_ids=[str(world.teams["t1"].id)],
    )
    agents = await create(
        client, world["tm_a"], "RM A", as_kind="relationship_manager", business_line="loans"
    )
    estate = await create(client, world["rm_c"], "RM C", business_line="real_estate")
    for banner in (team, some, agents, estate):
        await assert_audience(client, world, banner["title"], set())  # pending: nobody
    await approve(client, world["admin_a"], team)
    await approve(client, world["main"], some)
    await approve(client, world["admin_a"], agents)
    await approve(client, world["main"], estate)
    await assert_audience(client, world, "Team A", {"tele1", "tele2", "emp1"})
    await assert_audience(client, world, "Team A telecallers", {"tele1", "tele2"})
    await assert_audience(client, world, "RM A", {"agent1"})
    await assert_audience(client, world, "RM C", {"agent_re"})

    # The feed carries display fields only: no creator, audience or other ids.
    response = await client.get(f"{API}/feed", headers=world["tele1"].headers)
    body = response.json()
    raw = json.dumps(body)
    assert {key for item in body["items"] for key in item} == FEED_KEYS
    assert set(UUID_TEXT.findall(raw)) == {item["id"] for item in body["items"]}
    for creator in ("main", "admin_a", "tm_a"):
        assert str(world[creator].user.id) not in raw
        assert str(world[creator].profile.id) not in raw
    assert str(world.teams["t1"].id) not in raw
    assert all(item["youtube_video_id"] == YOUTUBE for item in body["items"])
    assert all(item["media_url"] is None for item in body["items"])
    # Newest start first, never more than ten.
    starts = [item["starts_at"] for item in body["items"]]
    assert starts == sorted(starts, reverse=True) and len(starts) <= 10


@pytest.mark.asyncio
async def test_who_may_create_and_line_rules(client):
    world = await build_world()
    for name in ("tele1", "emp1", "agent1", "client", "media_x"):
        response = await client.post(API, json=banner_body("Nope"), headers=world[name].headers)
        assert response.status_code == 403, (name, response.text)
        options = await client.get(f"{API}/options", headers=world[name].headers)
        assert options.status_code == 200 and options.json()["kinds"] == []
    # Team Manager and RM banners need a department they hold the grant on.
    no_line = await create(client, world["tm_b"], "No line", expected=422)
    assert refused_fields(no_line) == ["business_line"]
    await create(client, world["tm_b"], "Wrong line", expected=403, business_line="real_estate")
    await create(
        client,
        world["tm_a"],
        "Wrong kind",
        expected=403,
        as_kind="team_manager",
        business_line="real_estate",
    )
    # Audience fields belong to one kind each.
    roles = await create(client, world["admin_a"], "Roles", expected=422, audience_roles=["agent"])
    assert refused_fields(roles) == ["audience_roles"]
    other_team = await create(
        client,
        world["tm_b"],
        "Other team",
        expected=422,
        business_line="loans",
        team_ids=[str(world.teams["t1"].id)],
    )
    rm_teams = await create(
        client,
        world["rm_c"],
        "RM teams",
        expected=422,
        business_line="real_estate",
        team_ids=[str(world.teams["t1"].id)],
    )
    assert refused_fields(other_team) == refused_fields(rm_teams) == ["team_ids"]
    chosen = await create(
        client, world["main"], "Admin chooses kind", expected=422, as_kind="team_manager"
    )
    assert refused_fields(chosen) == ["as_kind"]
    # A button missing one half points at that half.
    for half, missing in (
        ({"cta_path": "/dashboard/leads", "cta_label": None}, "cta_label"),
        ({"cta_path": None, "cta_label": "Open leads"}, "cta_path"),
    ):
        button = await create(client, world["main"], "Half a button", expected=422, **half)
        assert refused_fields(button) == [missing]
    # Windows: end after start, in the future, at most 366 days.
    past = {"starts_at": "2020-01-01T00:00:00Z", "ends_at": "2020-01-02T00:00:00Z"}
    ended = await create(client, world["main"], "Past", expected=422, **past)
    long = window(length=timedelta(days=400))
    too_long = await create(client, world["main"], "Long", expected=422, **long)
    assert refused_fields(ended) == refused_fields(too_long) == ["ends_at"]

    response = await client.get(f"{API}/options", headers=world["tm_a"].headers)
    assert response.headers["cache-control"] == "private, no-store"
    options = response.json()
    kinds = {item["kind"]: item for item in options["kinds"]}
    assert set(kinds) == {"team_manager", "relationship_manager"}
    assert kinds["team_manager"]["lines"] == ["loans"]
    assert {team["name"] for team in kinds["team_manager"]["teams"]} == {"T1", "T1e"}
    assert options["can_review"] is False
    main = (await client.get(f"{API}/options", headers=world["main"].headers)).json()
    assert main["can_review"] is True and main["kinds"][0]["kind"] == "main_admin"
    assert len(main["kinds"][0]["audience_roles"]) == 5


# ---------------------------------------------------------------------------
# Approval
# ---------------------------------------------------------------------------


async def _notifications(user_id, title, about):
    """Notifications to ``user_id`` with ``title`` whose body names banner ``about``
    (the Main Admin is shared by every test, so filter by the banner's title)."""
    async with database.AsyncSessionLocal() as db:
        return (
            await db.scalars(
                select(Notification).where(
                    Notification.user_uuid == user_id,
                    Notification.title == title,
                    Notification.body.contains(about),
                )
            )
        ).all()


async def _audit(banner_id) -> list[AuditLog]:
    async with database.AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(AuditLog)
                    .where(AuditLog.entity_type == "team_banner", AuditLog.entity_uuid == banner_id)
                    .order_by(AuditLog.created_at, AuditLog.id)
                )
            ).all()
        )


@pytest.mark.asyncio
async def test_review_rules_notifications_and_audit(client):
    world = await build_world()
    tag = uuid.uuid4().hex[:8]
    title, renamed, rejected_title = f"Needs review {tag}", f"Reviewed {tag}", f"Reject {tag}"
    banner = await create(
        client,
        world["tm_a"],
        title,
        as_kind="team_manager",
        business_line="loans",
        body="Monthly targets",
    )
    review_href = "/dashboard/campaign-approvals?tab=team-banners"
    for reviewer in ("admin_a", "main"):
        (note,) = await _notifications(
            world[reviewer].user.id, "Team banner awaiting approval", title
        )
        assert note.href == review_href and note.type.value == "team_banner_submitted"
    assert not await _notifications(world["admin_b"].user.id, "Team banner awaiting approval", tag)
    assert not await _notifications(world["tm_a"].user.id, "Team banner awaiting approval", tag)

    queue_a = await client.get(f"{API}/review", headers=world["admin_a"].headers)
    assert queue_a.status_code == 200, queue_a.text
    assert [item["id"] for item in queue_a.json()] == [banner["id"]]
    assert queue_a.json()[0]["creator_role_label"] == "Team Manager"
    assert (await client.get(f"{API}/review", headers=world["admin_b"].headers)).json() == []
    assert banner["id"] in {
        item["id"]
        for item in (await client.get(f"{API}/review", headers=world["main"].headers)).json()
    }
    assert (await client.get(f"{API}/review", headers=world["tm_a"].headers)).status_code == 403

    # The creator cannot decide; an unsupervising Admin cannot see it.
    await approve(client, world["tm_a"], banner, expected=403)
    await approve(client, world["admin_b"], banner, expected=404)
    # Reject needs a note; stale versions conflict.
    reject = await client.post(
        f"{API}/{banner['id']}/reject",
        json={"expected_version": 1},
        headers=world["admin_a"].headers,
    )
    assert reject.status_code == 422
    stale = await client.post(
        f"{API}/{banner['id']}/approve",
        json={"expected_version": 9},
        headers=world["admin_a"].headers,
    )
    assert stale.status_code == 409

    # Edits only while pending, with the version.
    edit = await client.patch(
        f"{API}/{banner['id']}",
        json={"expected_version": 1, "title": renamed, "body": None},
        headers=world["tm_a"].headers,
    )
    assert edit.status_code == 200, edit.text
    edited = edit.json()
    assert edited["version"] == 2 and edited["title"] == renamed and edited["body"] is None
    stale_edit = await client.patch(
        f"{API}/{banner['id']}",
        json={"expected_version": 1, "title": "Lost"},
        headers=world["tm_a"].headers,
    )
    assert stale_edit.status_code == 409
    other_edit = await client.patch(
        f"{API}/{banner['id']}",
        json={"expected_version": 2, "title": "Hijack"},
        headers=world["tm_b"].headers,
    )
    assert other_edit.status_code == 404

    decided = await approve(client, world["admin_a"], edited)
    assert decided["status"] == "approved" and decided["version"] == 3
    (told,) = await _notifications(world["tm_a"].user.id, "Team banner approved", renamed)
    assert told.href == "/dashboard/team-banners" and told.type.value == "team_banner_reviewed"
    late_edit = await client.patch(
        f"{API}/{banner['id']}",
        json={"expected_version": 3, "title": "Too late"},
        headers=world["tm_a"].headers,
    )
    assert late_edit.status_code == 409
    await approve(client, world["main"], decided, expected=409)

    rejected = await create(client, world["rm_c"], rejected_title, business_line="real_estate")
    response = await client.post(
        f"{API}/{rejected['id']}/reject",
        json={"expected_version": 1, "note": "Wrong offer dates"},
        headers=world["main"].headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["decision_note"] == "Wrong offer dates"
    (told,) = await _notifications(world["rm_c"].user.id, "Team banner rejected", rejected_title)
    assert "Wrong offer dates" in told.body
    assert rejected_title not in await feed_titles(client, world["agent_re"])

    actions = [entry.action.value for entry in await _audit(uuid.UUID(banner["id"]))]
    assert actions == ["team_banner_created", "team_banner_updated", "team_banner_approved"]
    entries = await _audit(uuid.UUID(rejected["id"]))
    assert [entry.action.value for entry in entries] == [
        "team_banner_created",
        "team_banner_rejected",
    ]
    assert entries[-1].actor_uuid == world["main"].user.id

    auto = await create(client, world["admin_a"], "Auto")
    (entry,) = await _audit(uuid.UUID(auto["id"]))
    assert entry.action.value == "team_banner_created" and entry.detail["auto_approved"] is True
    async with database.AsyncSessionLocal() as db:
        row = await db.get(TeamBanner, uuid.UUID(auto["id"]))
        assert row.reviewer_user_uuid is None and row.decided_at is not None

    # Withdrawal: creator only, pending or approved, and it stops being served.
    assert renamed in await feed_titles(client, world["tele1"])
    foreign = await client.post(
        f"{API}/{banner['id']}/withdraw",
        json={"expected_version": 3},
        headers=world["admin_a"].headers,
    )
    assert foreign.status_code == 404
    withdrawn = await client.post(
        f"{API}/{banner['id']}/withdraw",
        json={"expected_version": 3},
        headers=world["tm_a"].headers,
    )
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "withdrawn"
    assert renamed not in await feed_titles(client, world["tele1"])
    mine = await client.get(f"{API}/mine", headers=world["tm_a"].headers)
    assert [item["status"] for item in mine.json()] == ["withdrawn"]
    assert (await client.get(f"{API}/mine", headers=world["tele1"].headers)).status_code == 403


# ---------------------------------------------------------------------------
# The audience is read from the creator's current hierarchy (fail closed)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_hierarchy_changes_apply_on_the_next_read(client):
    world = await build_world()
    await create(client, world["admin_a"], "Branch A")
    team = await create(
        client, world["tm_a"], "Team A", as_kind="team_manager", business_line="loans"
    )
    agents = await create(
        client, world["tm_a"], "RM A", as_kind="relationship_manager", business_line="loans"
    )
    await approve(client, world["admin_a"], team)
    await approve(client, world["admin_a"], agents)
    estate = await create(client, world["rm_c"], "RM C", business_line="real_estate")
    await approve(client, world["main"], estate)
    assert "Team A" in await feed_titles(client, world["tele2"])

    # A member removed from the team stops seeing it.
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            delete(StaffTeamMember).where(
                StaffTeamMember.staff_profile_uuid == world["tele2"].profile.id
            )
        )
    assert {"Team A", "Branch A"}.isdisjoint(await feed_titles(client, world["tele2"]))

    # Reassigned to Admin B: Admin A's banner no longer reaches tm_a or its team,
    # Admin B's does, and a new pending banner is B's to decide, not A's.
    await _report_to(world["tm_a"], world["admin_b"])
    assert "Branch A" not in await feed_titles(client, world["tm_a"])
    assert "Branch A" not in await feed_titles(client, world["tele1"])
    await create(client, world["admin_b"], "Branch B")
    assert "Branch B" in await feed_titles(client, world["tele1"])
    pending = await create(
        client, world["tm_a"], "After move", as_kind="team_manager", business_line="loans"
    )
    await approve(client, world["admin_a"], pending, expected=404)
    await approve(client, world["admin_b"], pending)

    # The creator loses the Team Manager grant: team banners stop, RM ones stay.
    await _grants(world["tm_a"], [_rm("loans", world["agent1"])])
    assert {"Team A", "After move"}.isdisjoint(await feed_titles(client, world["tele1"]))
    assert "RM A" in await feed_titles(client, world["agent1"])
    # The Agent leaves the RM grant: gone too.
    await _grants(world["tm_a"], [_rm("loans")])
    assert "RM A" not in await feed_titles(client, world["agent1"])

    # A deactivated creator's banners stop.
    assert "RM C" in await feed_titles(client, world["agent_re"])
    async with database.AsyncSessionLocal() as db, db.begin():
        (await db.get(StaffProfile, world["rm_c"].profile.id)).status = ProfileStatus.INACTIVE
    assert "RM C" not in await feed_titles(client, world["agent_re"])

    # An inactive Agent or Additional Admin sees nothing; Clients always get nothing.
    async with database.AsyncSessionLocal() as db, db.begin():
        (await db.get(AgentProfile, world["agent2"].profile.id)).status = ProfileStatus.INACTIVE
    await create(client, world["main"], "Main everyone")
    assert await feed_titles(client, world["agent2"]) == set()
    client_feed = await client.get(f"{API}/feed", headers=world["client"].headers)
    assert client_feed.status_code == 200 and client_feed.json()["items"] == []
    # An Additional Admin who loses the admin role loses their banners' reach.
    branch_b = "Branch B"
    assert branch_b in await feed_titles(client, world["tm_b"])
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            text("DELETE FROM admin_authorities WHERE staff_id=:id"),
            {"id": world["admin_b"].profile.id},
        )
    assert branch_b not in await feed_titles(client, world["tm_b"])
