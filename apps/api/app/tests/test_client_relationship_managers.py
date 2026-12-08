"""Client feedback round 4, slice 11: Relationship Managers for Clients.

- A client profile gets one Relationship Manager (RM) on its department when
  it has its first record there: the introducing Agent's RM, else the active
  RM with the fewest clients (ties: least recently assigned, then staff id).
  No RM leaves the client unassigned; two first records assign once.
- Removing an RM's grant, or deactivating the RM, moves their clients to the
  least-loaded remaining RM or leaves them unassigned, audited.
- The Main Admin sets or clears a client's RM; Sub Admins cannot.
- An RM lists and reads only their own clients (other RMs, other departments:
  404), read-only records without KYC or documents, and adds follow-up notes.
- A Client sees their own RM's name and staff code, never a phone number.
- The backfill job is idempotent and repairs clients of unavailable RMs.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text

from app.models.audit_log import AuditAction, AuditLog
from app.models.client_relationship import ClientRelationshipManager
from app.models.lead import Lead, LeadOrigin, LeadStatus
from app.models.profile import ClientProfile, StaffProfile
from app.models.user import User
from app.schemas.client_relationships import (
    MyRelationshipManager,
    RelationshipClient,
    RelationshipClientRecord,
)
from app.services import client_relationships
from app.services.client_relationships import ManagerCandidate, choose_least_loaded
from app.tests.test_admin_hierarchy_api import _headers, _primary_admin, _sub_admin
from app.tests.test_relationship_manager_assignment import _agent, _rm
from conftest import full_registration, loan_application_payload, unique_mobile

_MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "alembic"
    / "versions"
    / "c4e8a2d6f0b3_client_relationship_managers.py"
)


def _session():
    import app.db.session as session_mod

    return session_mod.AsyncSessionLocal()


# ---------------------------------------------------------------------------
# Database-free checks
# ---------------------------------------------------------------------------


def _candidate(count: int, last: datetime | None, suffix: int) -> ManagerCandidate:
    return ManagerCandidate(
        staff_profile_id=uuid.UUID(int=suffix),
        name=None,
        staff_code=f"SUB{suffix}",
        client_count=count,
        last_assigned_at=last,
    )


def test_least_loaded_orders_by_count_then_oldest_assignment_then_id() -> None:
    now = datetime.now(UTC)
    busy = _candidate(3, None, 1)
    recent = _candidate(1, now, 2)
    older = _candidate(1, now - timedelta(days=1), 3)
    never_b = _candidate(1, None, 5)
    never_a = _candidate(1, None, 4)
    pool = [busy, recent, older, never_b, never_a]

    assert choose_least_loaded(pool) == never_a
    assert choose_least_loaded([busy, recent, older]) == older
    assert choose_least_loaded([recent, older], exclude=[older.staff_profile_id]) == recent
    assert choose_least_loaded([]) is None
    assert choose_least_loaded([busy], exclude=[busy.staff_profile_id]) is None


def test_relationship_lines_need_an_active_access_state() -> None:
    from app.schemas.sub_admin_access import SubAdminGrant

    grants = [
        SubAdminGrant(assignment="relationship_manager", business_line="loans", actions=["view"]),
        SubAdminGrant(assignment="account_manager", business_line="real_estate", actions=["view"]),
    ]
    assert client_relationships.relationship_lines(grants, "active") == {"loans"}
    assert client_relationships.relationship_lines(grants, "inactive") == set()


def test_client_and_records_payloads_carry_no_private_fields() -> None:
    private = {"pan", "kyc", "kyc_status", "documents", "bank", "answers", "email", "address"}
    assert set(MyRelationshipManager.model_fields) == {"business_line", "name", "staff_code"}
    assert not private & set(RelationshipClient.model_fields)
    assert not private & set(RelationshipClientRecord.model_fields)
    assert "mobile" not in RelationshipClientRecord.model_fields


def test_migration_is_additive_confined_and_rls_scanned() -> None:
    import sys

    repo_root = _MIGRATION.parents[4]
    sys.path.insert(0, str(repo_root / "scripts"))
    try:
        import check_migration_rls
    finally:
        sys.path.pop(0)

    relative = _MIGRATION.relative_to(repo_root).as_posix()
    assert check_migration_rls.scan([relative], repo_root) == {}

    source = _MIGRATION.read_text(encoding="utf-8")
    assert 'down_revision = "f219d4b6a8c1"' in source
    namespace: dict[str, object] = {}
    exec(compile(source, str(_MIGRATION), "exec"), namespace)  # noqa: S102 - our own file
    upgrade = inspect.getsource(namespace["upgrade"])  # type: ignore[arg-type]
    # No existing policy is replaced, altered or dropped (nothing widened).
    assert "DROP POLICY" not in upgrade and "ALTER POLICY" not in upgrade
    for signature, sql in namespace["_FUNCTIONS"]:  # type: ignore[union-attr]
        assert "SECURITY DEFINER" in sql
        assert "SET search_path = pg_catalog, public, pg_temp" in sql
        assert signature
    assert "REVOKE ALL ON FUNCTION public.{signature} FROM PUBLIC" in upgrade
    assert "GRANT EXECUTE ON FUNCTION public.{signature} TO api_user" in upgrade
    assert "REVOKE ALL ON {_TABLE} FROM PUBLIC" in upgrade


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------


@pytest.fixture
async def only_new_relationship_managers() -> AsyncIterator[None]:
    """Temporarily take every existing Relationship Manager out of the pool so
    least-loaded choices only see the RMs a test creates. Their rows are not
    touched (no release runs), and the access state is restored afterwards."""
    # ck_sub_admin_access_valid_grants: only an active row may hold grants, so a
    # paused row is set inactive with no grants, and both are restored afterwards.
    async with _session() as db:
        paused = (
            await db.execute(
                text("""
                    WITH targets AS (
                        SELECT staff_profile_uuid, grants FROM sub_admin_access
                        WHERE status = 'active'
                          AND grants @> '[{"assignment": "relationship_manager"}]'::jsonb
                        FOR UPDATE
                    )
                    UPDATE sub_admin_access AS access
                    SET status = 'inactive', grants = '[]'::jsonb
                    FROM targets
                    WHERE access.staff_profile_uuid = targets.staff_profile_uuid
                    RETURNING targets.staff_profile_uuid, targets.grants
                """)
            )
        ).all()
        await db.commit()
    try:
        yield
    finally:
        async with _session() as db:
            for staff_id, grants in paused:
                await db.execute(
                    text(
                        "UPDATE sub_admin_access "
                        "SET status = 'active', grants = CAST(:grants AS jsonb) "
                        "WHERE staff_profile_uuid = :id"
                    ),
                    {"id": staff_id, "grants": json.dumps(grants)},
                )
            await db.commit()


async def _profile(mobile: str, line: str = "loans") -> uuid.UUID:
    async with _session() as db:
        profile_id = await db.scalar(
            select(ClientProfile.id)
            .join(User, User.id == ClientProfile.auth_user_uuid)
            .where(User.mobile == mobile, ClientProfile.business_line == line)
        )
    assert profile_id is not None
    return profile_id


async def _assignment(profile_id: uuid.UUID) -> ClientRelationshipManager | None:
    async with _session() as db:
        return await db.get(ClientRelationshipManager, profile_id)


async def _audits(profile_id: uuid.UUID) -> list[AuditLog]:
    async with _session() as db:
        return list(
            (
                await db.scalars(
                    select(AuditLog)
                    .where(
                        AuditLog.action == AuditAction.CLIENT_RELATIONSHIP_MANAGER_SET,
                        AuditLog.entity_type == "client_profile",
                        AuditLog.entity_uuid == profile_id,
                    )
                    .order_by(AuditLog.created_at, AuditLog.id)
                )
            ).all()
        )


async def _client(
    client: AsyncClient, lines: list[str] | None = None, mobile: str | None = None
) -> tuple[str, str]:
    return await full_registration(client, mobile=mobile, lines=lines or ["loans"])


async def _set(client: AsyncClient, token: str, profile_id, staff_id):
    return await client.put(
        f"/api/v1/admin/clients/{profile_id}/relationship-manager",
        headers=_headers(token),
        json={"sub_admin_profile_id": str(staff_id) if staff_id else None},
    )


async def _access_version(staff_id: uuid.UUID) -> int:
    async with _session() as db:
        return int(
            await db.scalar(
                text("SELECT version FROM sub_admin_access WHERE staff_profile_uuid = :id"),
                {"id": staff_id},
            )
        )


async def _update_grants(
    client: AsyncClient, main_token: str, staff_id: uuid.UUID, *, status: str, lines: list[str]
):
    return await client.put(
        f"/api/v1/admin/staff-access/{staff_id}/dashboard",
        headers=_headers(main_token),
        json={
            "expected_version": await _access_version(staff_id),
            "status": status,
            "grants": [
                {
                    "assignment": "relationship_manager",
                    "business_line": line,
                    "actions": ["view", "follow_up"],
                    "agent_profile_ids": [],
                }
                for line in lines
            ],
        },
    )


# ---------------------------------------------------------------------------
# Automatic assignment
# ---------------------------------------------------------------------------


async def test_agent_introduced_client_gets_the_agents_relationship_manager(
    client: AsyncClient,
) -> None:
    main_token, _, _ = await _primary_admin(client)
    agent = await _agent(client, "loans")
    rm = await _rm(client, main_token, agents={"loans": [str(agent.id)]})
    mobile = unique_mobile()
    async with _session() as db:
        db.add(
            Lead(
                name="Introduced Client",
                mobile=mobile,
                business_line="loans",
                status=LeadStatus.NEW,
                origin=LeadOrigin.AGENT,
                origin_agent_profile_uuid=agent.id,
            )
        )
        await db.commit()

    await _client(client, mobile=mobile)

    profile_id = await _profile(mobile)
    row = await _assignment(profile_id)
    assert row is not None
    assert (row.staff_profile_uuid, row.source, row.assigned_by) == (rm["staff_id"], "agent", None)
    manager_headers = _headers(rm["token"])
    agents = await client.get("/api/v1/relationships", headers=manager_headers)
    clients = await client.get("/api/v1/relationships/clients", headers=manager_headers)
    assert agents.status_code == clients.status_code == 200
    assert str(agent.id) in {item["id"] for item in agents.json()}
    assert str(profile_id) in {item["id"] for item in clients.json()["clients"]}
    [entry] = await _audits(profile_id)
    assert entry.actor_uuid is None and entry.actor_role is None
    assert entry.business_line == "loans"
    assert entry.detail == {
        "reason": "auto",
        "source": "agent",
        "from_staff_profile_id": None,
        "to_staff_profile_id": str(rm["staff_id"]),
    }


async def test_least_loaded_rm_with_tie_break_and_no_rm_leaves_unassigned(
    client: AsyncClient, only_new_relationship_managers: None
) -> None:
    main_token, _, _ = await _primary_admin(client)
    # No Relationship Manager anywhere: a client stays unassigned.
    _, lonely = await _client(client, lines=["real_estate"])
    assert await _assignment(await _profile(lonely, "real_estate")) is None

    first = await _rm(client, main_token)
    second = await _rm(client, main_token)
    # The second RM's own registration was a loans client: the first RM has
    # it. Prove the starting loads instead of assuming them.
    async with _session() as db:
        loads = {
            item.staff_profile_id: item.client_count
            for item in await client_relationships.eligible_managers(db, "loans")
        }
    assert set(loads) == {first["staff_id"], second["staff_id"]}
    assert loads[first["staff_id"]] == loads[second["staff_id"]] + 1

    # Fewer clients wins.
    _, a = await _client(client)
    row_a = await _assignment(await _profile(a))
    assert (row_a.staff_profile_uuid, row_a.source) == (second["staff_id"], "auto")

    # Equal counts: the RM assigned least recently wins.
    _, b = await _client(client)
    row_b = await _assignment(await _profile(b))
    assert row_b.staff_profile_uuid == first["staff_id"]

    # Still no RM on Real Estate.
    _, estate = await _client(client, lines=["real_estate"])
    assert await _assignment(await _profile(estate, "real_estate")) is None


async def test_two_first_records_assign_one_relationship_manager(
    client: AsyncClient, only_new_relationship_managers: None
) -> None:
    main_token, _, _ = await _primary_admin(client)
    _, mobile = await _client(client)  # no RM yet: unassigned
    profile_id = await _profile(mobile)
    assert await _assignment(profile_id) is None
    rm = await _rm(client, main_token)

    first, second = _session(), _session()
    async with first, second:
        chosen = await client_relationships.ensure_assigned(
            first, client_profile_uuid=profile_id, business_line="loans"
        )
        # The second writer waits on the department lock while the first
        # transaction is open, then sees its row instead of inserting.
        waiting = asyncio.create_task(
            client_relationships.ensure_assigned(
                second, client_profile_uuid=profile_id, business_line="loans"
            )
        )
        await asyncio.sleep(0.3)
        assert not waiting.done()
        await first.commit()
        assert await waiting == chosen == rm["staff_id"]
        await second.commit()

    async with _session() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(ClientRelationshipManager)
                .where(ClientRelationshipManager.client_profile_uuid == profile_id)
            )
            == 1
        )
    assert len(await _audits(profile_id)) == 1


# ---------------------------------------------------------------------------
# Release on grant removal and deactivation
# ---------------------------------------------------------------------------


async def test_removing_the_grant_moves_clients_to_the_least_loaded_rm(
    client: AsyncClient, only_new_relationship_managers: None
) -> None:
    main_token, main_user, _ = await _primary_admin(client)
    leaving = await _rm(client, main_token, lines=("loans", "real_estate"))
    staying = await _rm(client, main_token)
    _, mobile = await _client(client)
    profile_id = await _profile(mobile)
    assert (await _set(client, main_token, profile_id, leaving["staff_id"])).status_code == 200

    # Real Estate stays; Loans is removed.
    response = await _update_grants(
        client, main_token, leaving["staff_id"], status="active", lines=["real_estate"]
    )
    assert response.status_code == 200, response.text

    row = await _assignment(profile_id)
    assert (row.staff_profile_uuid, row.source, row.assigned_by) == (
        staying["staff_id"],
        "auto",
        None,
    )
    latest = (await _audits(profile_id))[-1]
    assert latest.actor_uuid == main_user and latest.actor_role == "admin"
    assert latest.detail == {
        "reason": "grant_removed",
        "source": "auto",
        "from_staff_profile_id": str(leaving["staff_id"]),
        "to_staff_profile_id": str(staying["staff_id"]),
    }


async def test_deactivating_the_only_rm_leaves_clients_unassigned(
    client: AsyncClient, only_new_relationship_managers: None
) -> None:
    main_token, _, _ = await _primary_admin(client)
    rm = await _rm(client, main_token)
    _, mobile = await _client(client)
    profile_id = await _profile(mobile)
    assert (await _assignment(profile_id)).staff_profile_uuid == rm["staff_id"]

    response = await _update_grants(client, main_token, rm["staff_id"], status="inactive", lines=[])
    assert response.status_code == 200, response.text

    assert await _assignment(profile_id) is None
    latest = (await _audits(profile_id))[-1]
    assert latest.detail["reason"] == "grant_removed"
    assert latest.detail["to_staff_profile_id"] is None


# ---------------------------------------------------------------------------
# Main Admin
# ---------------------------------------------------------------------------


async def test_main_admin_sets_and_clears_and_sub_admins_cannot(client: AsyncClient) -> None:
    main_token, main_user, _ = await _primary_admin(client)
    rm = await _rm(client, main_token)
    estate_only = await _rm(client, main_token, lines=("real_estate",))
    _, mobile = await _client(client)
    profile_id = await _profile(mobile)

    sub_token, _, _, _ = await _sub_admin(client)
    for token in (sub_token, rm["token"]):
        assert (await _set(client, token, profile_id, rm["staff_id"])).status_code == 403
        options = await client.get(
            f"/api/v1/admin/clients/{profile_id}/relationship-manager", headers=_headers(token)
        )
        assert options.status_code == 403

    # Not an RM on the client's department.
    response = await _set(client, main_token, profile_id, estate_only["staff_id"])
    assert response.status_code == 422
    assert (await _set(client, main_token, uuid.uuid4(), rm["staff_id"])).status_code == 404

    response = await _set(client, main_token, profile_id, rm["staff_id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["relationship_manager"]["staff_profile_id"] == str(rm["staff_id"])
    assert body["source"] == "admin"
    row = await _assignment(profile_id)
    assert (row.source, row.assigned_by) == ("admin", main_user)

    options = await client.get(
        f"/api/v1/admin/clients/{profile_id}/relationship-manager", headers=_headers(main_token)
    )
    assert options.status_code == 200
    listed = {item["staff_profile_id"]: item for item in options.json()["options"]}
    assert listed[str(rm["staff_id"])]["current"] is True
    assert str(estate_only["staff_id"]) not in listed
    assert "mobile" not in options.text

    # Clearing removes the RM and keeps automatic assignment away.
    cleared = await _set(client, main_token, profile_id, None)
    assert cleared.status_code == 200 and cleared.json()["relationship_manager"] is None
    async with _session() as db:
        assert (
            await client_relationships.ensure_assigned(
                db, client_profile_uuid=profile_id, business_line="loans"
            )
            is None
        )
        await db.commit()
    assert await _assignment(profile_id) is None
    assert (await _audits(profile_id))[-1].detail["reason"] == "admin"

    # The users directory shows the RM per client profile.
    assert (await _set(client, main_token, profile_id, rm["staff_id"])).status_code == 200
    listing = await client.get(
        "/api/v1/admin/users", params={"search": mobile}, headers=_headers(main_token)
    )
    assert listing.status_code == 200, listing.text
    [user] = [item for item in listing.json()["users"] if item["client_profiles"]]
    [loans] = [item for item in user["client_profiles"] if item["id"] == str(profile_id)]
    assert loans["relationship_manager"]["staff_profile_id"] == str(rm["staff_id"])


# ---------------------------------------------------------------------------
# Relationship Manager reads and notes
# ---------------------------------------------------------------------------


async def test_rm_reads_only_their_own_clients_on_each_department(client: AsyncClient) -> None:
    main_token, _, _ = await _primary_admin(client)
    mine = await _rm(client, main_token, lines=("loans", "real_estate"))
    other = await _rm(client, main_token, lines=("loans", "real_estate"))
    loans_only = await _rm(client, main_token)
    token, mobile = await _client(client, lines=["loans", "real_estate"])
    loans_id, estate_id = await _profile(mobile), await _profile(mobile, "real_estate")
    assert (await _set(client, main_token, loans_id, mine["staff_id"])).status_code == 200
    assert (await _set(client, main_token, estate_id, other["staff_id"])).status_code == 200

    listed = await client.get(
        "/api/v1/relationships/clients", params={"search": mobile}, headers=_headers(mine["token"])
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["clients"]] == [str(loans_id)]
    entry = listed.json()["clients"][0]
    assert entry["mobile"] == mobile and entry["business_line"] == "loans"
    assert entry["lead_count"] >= 1 and entry["latest_kind"] is not None

    readable = await client.get(
        f"/api/v1/relationships/clients/{loans_id}/records", headers=_headers(mine["token"])
    )
    assert readable.status_code == 200
    for target, rm in ((estate_id, mine), (loans_id, other), (loans_id, loans_only)):
        for suffix in ("records", "activity"):
            response = await client.get(
                f"/api/v1/relationships/clients/{target}/{suffix}", headers=_headers(rm["token"])
            )
            assert response.status_code == 404, (target, suffix)

    # A stale row on a department the RM no longer covers reads as not found.
    async with _session() as db:
        row = await db.get(ClientRelationshipManager, estate_id)
        row.staff_profile_uuid = loans_only["staff_id"]
        await db.commit()
    response = await client.get(
        f"/api/v1/relationships/clients/{estate_id}/records",
        headers=_headers(loans_only["token"]),
    )
    assert response.status_code == 404
    listed = await client.get(
        "/api/v1/relationships/clients",
        params={"search": mobile},
        headers=_headers(loans_only["token"]),
    )
    assert listed.json() == {"clients": [], "total": 0}

    # Neither the client nor an RM without the grant reaches the RM list.
    assert (
        await client.get("/api/v1/relationships/clients", headers=_headers(token))
    ).status_code == 403


async def test_records_are_read_only_and_minimal(client: AsyncClient) -> None:
    main_token, _, _ = await _primary_admin(client)
    rm = await _rm(client, main_token)
    token, mobile = await _client(client)
    profile_id = await _profile(mobile)
    payload = await loan_application_payload(client, token)
    created = await client.post("/api/v1/loans/applications", headers=_headers(token), json=payload)
    assert created.status_code == 201, created.text
    assert (await _set(client, main_token, profile_id, rm["staff_id"])).status_code == 200

    response = await client.get(
        f"/api/v1/relationships/clients/{profile_id}/records", headers=_headers(rm["token"])
    )
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert set(body) == {"client", "records"}
    kinds = {record["kind"] for record in body["records"]}
    assert {"lead", "loan_application"} <= kinds
    expected = set(RelationshipClientRecord.model_fields)
    for record in body["records"]:
        assert set(record) == expected
        if record["kind"] == "lead":
            assert record["ref"].startswith("LD-")
        if record["kind"] == "loan_application":
            assert record["ref"].startswith("LN-")
    text_body = response.text.lower()
    # The application's form answers never reach the RM.
    for marker in ("bengaluru", "560001", "75000", "date_of_birth", "answers"):
        assert marker not in text_body
    # No write route exists on records.
    assert (
        await client.post(
            f"/api/v1/relationships/clients/{profile_id}/records",
            headers=_headers(rm["token"]),
            json={},
        )
    ).status_code == 405


async def test_notes_only_for_assigned_clients(client: AsyncClient) -> None:
    main_token, _, _ = await _primary_admin(client)
    rm = await _rm(client, main_token)
    other = await _rm(client, main_token)
    viewer = await _rm(
        client,
        main_token,
        lines=(),
        extra=[
            {
                "assignment": "relationship_manager",
                "business_line": "loans",
                "actions": ["view"],
                "agent_profile_ids": [],
            }
        ],
    )
    _, mobile = await _client(client)
    profile_id = await _profile(mobile)
    assert (await _set(client, main_token, profile_id, rm["staff_id"])).status_code == 200
    note = {"kind": "follow_up", "note": "Called about documents"}

    created = await client.post(
        f"/api/v1/relationships/clients/{profile_id}/notes",
        headers=_headers(rm["token"]),
        json=note,
    )
    assert created.status_code == 201, created.text
    assert (
        await client.post(
            f"/api/v1/relationships/clients/{profile_id}/notes",
            headers=_headers(other["token"]),
            json=note,
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/relationships/clients/{profile_id}/notes",
            headers=_headers(viewer["token"]),
            json=note,
        )
    ).status_code == 403

    activity = await client.get(
        f"/api/v1/relationships/clients/{profile_id}/activity", headers=_headers(rm["token"])
    )
    assert activity.status_code == 200
    assert [item["note"] for item in activity.json()] == ["Called about documents"]
    async with _session() as db:
        stored = (
            await db.execute(
                text(
                    "SELECT agent_profile_id, client_profile_id, staff_profile_id "
                    "FROM relationship_activity WHERE id = :id"
                ),
                {"id": created.json()["id"]},
            )
        ).one()
    assert [str(value) if value else None for value in stored] == [
        None,
        str(profile_id),
        str(rm["staff_id"]),
    ]


# ---------------------------------------------------------------------------
# Client card
# ---------------------------------------------------------------------------


async def test_client_sees_only_their_own_rm_without_contact_details(client: AsyncClient) -> None:
    main_token, _, _ = await _primary_admin(client)
    rm = await _rm(client, main_token)
    async with _session() as db:
        staff = await db.get(StaffProfile, rm["staff_id"])
        manager = await db.get(User, rm["user_id"])
        manager_mobile, staff_code = manager.mobile, staff.staff_code
    token, mobile = await _client(client)
    stranger_token, stranger = await _client(client)
    assert (
        await _set(client, main_token, await _profile(mobile), rm["staff_id"])
    ).status_code == 200
    # Whoever the stranger got automatically, they now have no RM.
    assert (await _set(client, main_token, await _profile(stranger), None)).status_code == 200

    response = await client.get("/api/v1/client/relationship-managers", headers=_headers(token))
    assert response.status_code == 200, response.text
    assert response.json() == [
        {
            "business_line": "loans",
            "name": f"{manager.first_name} {manager.last_name}",
            "staff_code": staff_code,
        }
    ]
    assert manager_mobile not in response.text

    others = await client.get(
        "/api/v1/client/relationship-managers", headers=_headers(stranger_token)
    )
    assert others.status_code == 200 and others.json() == []
    assert (
        await client.get("/api/v1/client/relationship-managers", headers=_headers(rm["token"]))
    ).status_code == 403


# ---------------------------------------------------------------------------
# Backfill
# ---------------------------------------------------------------------------


async def test_backfill_is_idempotent_and_repairs_unavailable_rms(
    client: AsyncClient, only_new_relationship_managers: None
) -> None:
    main_token, _, _ = await _primary_admin(client)
    _, waiting = await _client(client)  # before any RM: unassigned
    waiting_id = await _profile(waiting)
    rm = await _rm(client, main_token)
    spare = await _rm(client, main_token)

    async with _session() as db:
        first = await client_relationships.sweep(db, client_profile_ids=[waiting_id])
    assert first.assigned == 1
    row = await _assignment(waiting_id)
    assert row is not None and row.source in {"auto", "agent"}
    assert (await _audits(waiting_id))[-1].detail["reason"] == "backfill"
    audits = len(await _audits(waiting_id))

    async with _session() as db:
        again = await client_relationships.sweep(db, client_profile_ids=[waiting_id])
    assert (again.assigned, again.repaired) == (0, 0)
    assert len(await _audits(waiting_id)) == audits

    # The RM's account is deactivated outside the access editor: the next
    # run moves the client to the remaining RM, with no actor.
    current = (await _assignment(waiting_id)).staff_profile_uuid
    remaining = spare["staff_id"] if current == rm["staff_id"] else rm["staff_id"]
    async with _session() as db:
        await db.execute(
            text("UPDATE staff_profiles SET status = 'inactive' WHERE id = :id"), {"id": current}
        )
        await db.commit()
    async with _session() as db:
        repaired = await client_relationships.sweep(db, client_profile_ids=[waiting_id])
    assert repaired.repaired == 1
    assert (await _assignment(waiting_id)).staff_profile_uuid == remaining
    latest = (await _audits(waiting_id))[-1]
    assert latest.actor_uuid is None
    assert latest.detail["reason"] == "manager_unavailable"
    assert latest.detail["from_staff_profile_id"] == str(current)
