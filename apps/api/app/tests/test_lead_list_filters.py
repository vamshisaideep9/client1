"""Client feedback round 4, slice 3: lead list filters (migration b3d5f7a9c1e4).

- ``leads.reassign_count`` / ``last_reassigned_at`` move by one, in the same
  transaction, on exactly the audited reassignments: an Admin
  release-and-reassign, a resubmitted lead returning to its last Telecaller,
  and a Team Manager moving a lead to a teammate. A plain release and an
  automatic (round-robin) assignment do not count.
- The Telecaller, Admin and Team Manager lead reads carry the Agent window's
  end, both counters and the lead's Officer (name and staff code only).
- ``lead_list_officers`` answers only for leads the caller already reads: a
  platform Admin, the lead's own Telecaller on their line, or a Team Manager
  reaching the lead's Telecaller. Anyone else gets no row.
- The Admin lead lists filter server-side on Resubmitted, Expired,
  Reassigned, product, Telecaller and Officer; staff codes are validated and
  each repeatable filter takes at most 50 values.

Requires the Docker stack (PostgreSQL + Redis) with migrations applied.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

import app.db.session as db_session
from app.models.lead import Lead, LeadOrigin, LeadStatus
from app.models.profile import StaffProfile, StaffRole
from app.models.task import TaskStatus
from app.models.user import User
from app.services.leads import (
    auto_assign_locked_lead,
    release_lead_from_telecaller,
    sticky_assign_locked_lead,
)
from app.tests.contest_support import headers, seed_staff, token_for
from app.tests.test_admin_hierarchy_api import _sub_admin
from app.tests.test_agent_dashboard_history import _call_as, _session, _staff
from app.tests.test_agent_lead_assignees import _assigned_world, _task
from app.tests.test_lead_auto_assignment import (  # noqa: F401 — autouse fixture
    _isolate_eligible_telecallers,
    _seed_telecaller,
)
from app.tests.test_staff_teams_api import seed_line_staff, seed_team
from app.tests.test_team_manager_api import _seed_lead, _telecaller_team
from conftest import unique_mobile

pytestmark = pytest.mark.asyncio

ASSIGNED_URL = "/api/v1/admin/leads/assigned"
OFFICERS_SQL = "SELECT * FROM lead_list_officers(ARRAY[CAST(:id AS uuid)])"


async def _load(lead_id: uuid.UUID) -> Lead:
    async with db_session.AsyncSessionLocal() as db:
        lead = await db.get(Lead, lead_id)
        assert lead is not None
        return lead


async def _assigned_lead(telecaller: StaffProfile | None, **fields) -> Lead:
    fields.setdefault("status", LeadStatus.WORKING)
    fields.setdefault("assigned_telecaller_profile_uuid", telecaller.id if telecaller else None)
    async with db_session.AsyncSessionLocal() as db:
        lead = Lead(
            mobile=unique_mobile(),
            name="Reassigned Client",
            business_line="loans",
            **fields,
        )
        db.add(lead)
        await db.commit()
        return lead


async def _admin_actor() -> uuid.UUID:
    """A real Admin account: audit_log.actor_uuid references auth_users."""
    user, _profile = await seed_staff(StaffRole.ADMIN, first_name="Actor")
    return user.id


async def _admin_headers() -> dict[str, str]:
    user, profile = await seed_staff(StaffRole.ADMIN, first_name="Filter")
    return headers(token_for(user, "admin", platform_scope="true", staff_profile=profile))


# ---------------------------------------------------------------------------
# Counting reassignments
# ---------------------------------------------------------------------------


async def test_admin_release_and_reassign_counts_once_and_plain_release_does_not() -> None:
    first = await _seed_telecaller("loans")
    second = await _seed_telecaller("loans")
    lead = await _assigned_lead(first)
    assert (await _load(lead.id)).reassign_count == 0

    async with db_session.AsyncSessionLocal() as db:
        moved, previous = await release_lead_from_telecaller(
            db,
            lead.id,
            telecaller_staff_profile_uuid=second.id,
            release_reason="Customer asked for another caller.",
            actor_uuid=await _admin_actor(),
            actor_role="admin",
        )
    assert previous == first.id
    after_move = await _load(lead.id)
    assert after_move.assigned_telecaller_profile_uuid == second.id
    assert after_move.reassign_count == 1
    assert after_move.last_reassigned_at is not None
    assert after_move.last_reassigned_at == after_move.released_at

    async with db_session.AsyncSessionLocal() as db:
        await release_lead_from_telecaller(
            db,
            lead.id,
            telecaller_staff_profile_uuid=None,
            release_reason="Back to the pool.",
            actor_uuid=await _admin_actor(),
            actor_role="admin",
        )
    released = await _load(lead.id)
    assert released.status == LeadStatus.RELEASED
    assert released.reassign_count == 1
    assert released.last_reassigned_at == after_move.last_reassigned_at


async def test_return_to_last_telecaller_counts_but_round_robin_does_not() -> None:
    first = await _seed_telecaller("loans")
    lead = await _assigned_lead(first)
    async with db_session.AsyncSessionLocal() as db:
        await release_lead_from_telecaller(
            db,
            lead.id,
            telecaller_staff_profile_uuid=None,
            release_reason="Back to the pool.",
            actor_uuid=await _admin_actor(),
            actor_role="admin",
        )
    assert (await _load(lead.id)).last_telecaller_profile_uuid == first.id

    started = datetime.now(UTC)
    async with db_session.AsyncSessionLocal() as db:
        locked = await db.scalar(select(Lead).where(Lead.id == lead.id).with_for_update())
        assert locked is not None
        notice = await sticky_assign_locked_lead(db, locked)
        await db.commit()
    assert notice is not None
    returned = await _load(lead.id)
    assert returned.assigned_telecaller_profile_uuid == first.id
    assert returned.reassign_count == 1
    assert returned.last_reassigned_at is not None
    assert returned.last_reassigned_at >= started

    fresh = await _assigned_lead(None, status=LeadStatus.NEW)
    async with db_session.AsyncSessionLocal() as db:
        locked = await db.scalar(select(Lead).where(Lead.id == fresh.id).with_for_update())
        assert locked is not None
        assert await auto_assign_locked_lead(db, locked) is not None
        await db.commit()
    automatic = await _load(fresh.id)
    assert automatic.assigned_telecaller_profile_uuid is not None
    assert automatic.reassign_count == 0
    assert automatic.last_reassigned_at is None


async def test_team_manager_move_counts_in_the_confined_function(client: AsyncClient) -> None:
    token, _, _, team_id, asha, bala, _ = await _telecaller_team(client)
    lead_id = await _seed_lead(asha, status="working")

    started = datetime.now(UTC)
    moved = await client.post(
        f"/api/v1/manager/teams/{team_id}/leads/{lead_id}/reassign",
        headers=headers(token),
        json={"to_staff_profile_uuid": str(bala)},
    )
    assert moved.status_code == 200, moved.text
    lead = await _load(lead_id)
    assert lead.assigned_telecaller_profile_uuid == bala
    assert lead.reassign_count == 1
    assert lead.last_reassigned_at is not None and lead.last_reassigned_at >= started

    work = await client.get(f"/api/v1/manager/teams/{team_id}/work", headers=headers(token))
    assert work.status_code == 200, work.text
    row = next(item for item in work.json()["leads"] if item["id"] == str(lead_id))
    assert row["reassign_count"] == 1
    assert row["last_reassigned_at"] is not None
    assert row["resubmit_count"] == 0
    assert row["agent_expired_at"] is None
    assert row["officer"] is None


# ---------------------------------------------------------------------------
# Officer reads and who may make them
# ---------------------------------------------------------------------------


def _officer(world: dict) -> dict:
    return {"name": "Olga Field", "staff_code": world["officer"].staff_code}


async def test_telecaller_list_carries_the_new_fields_and_the_officer(client: AsyncClient) -> None:
    world = await _assigned_world()
    telecaller: StaffProfile = world["telecaller"]
    async with _session() as db:
        tele_user = await db.get(User, telecaller.auth_user_uuid)
        assert tele_user is not None
    token = token_for(tele_user, "telecaller", business_line="loans", staff_profile=telecaller)

    res = await client.get("/api/v1/telecaller/leads", headers=headers(token))
    assert res.status_code == 200, res.text
    row = next(item for item in res.json() if item["id"] == str(world["lead"].id))
    assert row["officer"] == _officer(world)
    assert row["reassign_count"] == 0
    assert row["last_reassigned_at"] is None
    assert row["agent_expired_at"] is None
    assert row["resubmit_count"] == 0
    # Name and staff code only: never the Officer's profile id or mobile.
    assert str(world["officer"].id) not in res.text


async def test_officer_read_is_confined_to_existing_reach(client: AsyncClient) -> None:
    world = await _assigned_world()
    lead_id = str(world["lead"].id)
    telecaller: StaffProfile = world["telecaller"]
    async with _session() as db:
        other = await _staff(db, StaffRole.TELECALLER, "Other", "Caller", "loans")
        admin = await _staff(db, StaffRole.ADMIN, "Plat", "Admin", None)
        await db.commit()

    own = {
        "app.role": "telecaller",
        "app.auth_user_uuid": str(telecaller.auth_user_uuid),
        "app.staff_profile_uuid": str(telecaller.id),
        "app.business_line": "loans",
    }
    (row,) = await _call_as(OFFICERS_SQL, {"id": lead_id}, own)
    assert row.officer_staff_code == world["officer"].staff_code
    assert row.officer_name == "Olga Field"

    platform_admin = {
        "app.role": "admin",
        "app.auth_user_uuid": str(admin.auth_user_uuid),
        "app.staff_profile_uuid": str(admin.id),
        "app.platform_scope": "true",
        "app.business_line": "",
    }
    assert len(await _call_as(OFFICERS_SQL, {"id": lead_id}, platform_admin)) == 1

    refused = (
        # Another Telecaller; a forged account; the wrong line; a line-scoped
        # Admin; a Sub Admin without a team; the introducing Agent; a Client.
        {
            **own,
            "app.auth_user_uuid": str(other.auth_user_uuid),
            "app.staff_profile_uuid": str(other.id),
        },
        {**own, "app.auth_user_uuid": str(other.auth_user_uuid)},
        {**own, "app.business_line": "real_estate"},
        {**platform_admin, "app.platform_scope": "false"},
        {**own, "app.role": "sub_admin", "app.platform_scope": "true"},
        {
            "app.role": "agent",
            "app.auth_user_uuid": str(world["agent"].auth_user_uuid),
            "app.agent_profile_uuid": str(world["agent"].id),
            "app.business_line": "loans",
        },
        {"app.role": "client", "app.auth_user_uuid": str(uuid.uuid4())},
    )
    for context in refused:
        assert await _call_as(OFFICERS_SQL, {"id": lead_id}, context) == []


async def test_team_manager_sees_officers_of_own_team_leads_only(client: AsyncClient) -> None:
    token, manager_auth, manager, team_id, asha, _, outsider = await _telecaller_team(client)
    _, officer = await seed_line_staff("employee", first_name="Ofelia")
    mine = await _seed_lead(asha, status="working")
    theirs = await _seed_lead(outsider, status="working")
    async with _session() as db:
        for lead_id, raised_by in ((mine, asha), (theirs, outsider)):
            lead = await db.get(Lead, lead_id)
            raiser = await db.get(StaffProfile, raised_by)
            employee = await db.get(StaffProfile, officer)
            await _task(db, lead, raiser, employee, TaskStatus.ASSIGNED, datetime.now(UTC))
        await db.commit()
        code = (await db.get(StaffProfile, officer)).staff_code

    work = await client.get(f"/api/v1/manager/teams/{team_id}/work", headers=headers(token))
    assert work.status_code == 200, work.text
    row = next(item for item in work.json()["leads"] if item["id"] == str(mine))
    assert row["officer"] == {"name": "Ofelia Employee", "staff_code": code}
    assert all(item["id"] != str(theirs) for item in work.json()["leads"])

    manager_ctx = {
        "app.role": "sub_admin",
        "app.auth_user_uuid": str(manager_auth),
        "app.staff_profile_uuid": str(manager),
        "app.platform_scope": "true",
        "app.business_line": "",
    }
    assert len(await _call_as(OFFICERS_SQL, {"id": str(mine)}, manager_ctx)) == 1
    assert await _call_as(OFFICERS_SQL, {"id": str(theirs)}, manager_ctx) == []

    # Another manager, with a team of their own, does not reach this lead.
    _, other_auth, other_manager, _ = await _sub_admin(client)
    await seed_team(other_manager, [outsider])
    other_ctx = {
        **manager_ctx,
        "app.auth_user_uuid": str(other_auth),
        "app.staff_profile_uuid": str(other_manager),
    }
    assert await _call_as(OFFICERS_SQL, {"id": str(mine)}, other_ctx) == []
    assert len(await _call_as(OFFICERS_SQL, {"id": str(theirs)}, other_ctx)) == 1


# ---------------------------------------------------------------------------
# Admin server-side filters
# ---------------------------------------------------------------------------


async def _ids(client: AsyncClient, admin: dict[str, str], query: str) -> set[str]:
    res = await client.get(f"{ASSIGNED_URL}?{query}", headers=admin)
    assert res.status_code == 200, res.text
    return {row["id"] for row in res.json()}


async def test_admin_assigned_list_filters_server_side(client: AsyncClient) -> None:
    world = await _assigned_world()
    admin = await _admin_headers()
    lead: Lead = world["lead"]
    plain = await _assigned_lead(world["telecaller"])
    expired = await _assigned_lead(
        world["telecaller"],
        origin=LeadOrigin.AGENT,
        origin_agent_profile_uuid=world["other"].id,
        expires_at=datetime.now(UTC) - timedelta(days=1),
        agent_expired_at=datetime.now(UTC) - timedelta(hours=1),
    )
    async with db_session.AsyncSessionLocal() as db:
        await release_lead_from_telecaller(
            db,
            plain.id,
            telecaller_staff_profile_uuid=world["telecaller"].id,
            release_reason="Rebalanced.",
            actor_uuid=await _admin_actor(),
            actor_role="admin",
        )
    mine = {str(lead.id), str(plain.id), str(expired.id)}
    tele_code = world["telecaller"].staff_code

    res = await client.get(f"{ASSIGNED_URL}?telecaller_code={tele_code}", headers=admin)
    assert res.status_code == 200, res.text
    rows = {row["id"]: row for row in res.json()}
    assert set(rows) == mine
    assert rows[str(lead.id)]["officer"] == _officer(world)
    assert rows[str(lead.id)]["product_id"] == str(world["product"].id)
    assert rows[str(lead.id)]["product_label"] == world["product"].label
    assert rows[str(plain.id)]["reassign_count"] == 1
    assert rows[str(plain.id)]["officer"] is None
    assert rows[str(expired.id)]["agent_expired_at"] is not None

    base = f"telecaller_code={tele_code}"
    assert await _ids(client, admin, f"{base}&reassigned=true") == {str(plain.id)}
    assert await _ids(client, admin, f"{base}&reassigned=false") == mine - {str(plain.id)}
    assert await _ids(client, admin, f"{base}&expired=true") == {str(expired.id)}
    assert await _ids(client, admin, f"{base}&resubmitted=true") == set()
    assert await _ids(client, admin, f"{base}&resubmitted=false") == mine
    officer_code = world["officer"].staff_code
    assert await _ids(client, admin, f"officer_code={officer_code}") == {str(lead.id)}
    product = world["product"].id
    assert await _ids(client, admin, f"{base}&product_id={product}") == {str(lead.id)}
    two = f"{base}&product_id={product}&product_id={uuid.uuid4()}"
    assert await _ids(client, admin, two) == {str(lead.id)}
    assert await _ids(client, admin, f"telecaller_code=TC-NOBODY-{uuid.uuid4().hex[:6]}") == set()


async def test_admin_filters_validate_and_stay_platform_admin_only(client: AsyncClient) -> None:
    admin = await _admin_headers()
    bad = await client.get(f"{ASSIGNED_URL}?officer_code=x%27%20OR%201%3D1", headers=admin)
    assert bad.status_code == 422
    too_many = "&".join(f"product_id={uuid.uuid4()}" for _ in range(51))
    assert (await client.get(f"{ASSIGNED_URL}?{too_many}", headers=admin)).status_code == 422
    assert (
        await client.get("/api/v1/admin/leads?reassigned=maybe", headers=admin)
    ).status_code == 422
    assert (await client.get("/api/v1/admin/leads?expired=true", headers=admin)).status_code == 200

    user, profile = await seed_staff(StaffRole.ADMIN, first_name="Line")
    line_admin = headers(token_for(user, "admin", business_line="loans", staff_profile=profile))
    assert (
        await client.get(f"{ASSIGNED_URL}?reassigned=true", headers=line_admin)
    ).status_code == 403
    telecaller_user, telecaller = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    tele = headers(
        token_for(telecaller_user, "telecaller", business_line="loans", staff_profile=telecaller)
    )
    assert (await client.get(f"{ASSIGNED_URL}?reassigned=true", headers=tele)).status_code == 403
