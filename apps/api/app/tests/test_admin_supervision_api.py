"""Permission, transfer and department boundaries through the authenticated API."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from app.db import session as database
from app.tests.test_admin_hierarchy_api import (
    _additional_admin,
    _grant_powers,
    _headers,
    _primary_admin,
    _sub_admin,
)
from app.tests.test_reporting_api import _seed_lead

URL = "/api/v1/admin/hierarchy"


@pytest.mark.asyncio
async def test_transfer_revokes_supervision_and_suspension_is_profile_scoped(client):
    main_token, _, main_id = await _primary_admin(client)
    admin_token, admin_user_id, admin_id = await _additional_admin(client)
    sub_token, user_id, staff_id, _ = await _sub_admin(client)
    main, supervisor = _headers(main_token), _headers(admin_token)
    await _grant_powers(
        client,
        main,
        admin_id,
        [
            {"action": "staff." + action, "scope": "platform"}
            for action in ("view", "suspend", "restore", "invite")
        ],
    )
    path = f"{URL}/sub-admins/{staff_id}"
    status = {"expected_version": 1, "status": "suspended", "reason": "Staff leave"}
    assert (await client.post(path + "/status", headers=supervisor, json=status)).status_code == 404
    transfer = {"expected_version": 1, "supervisor_id": str(admin_id)}
    assert (await client.put(path + "/supervisor", headers=main, json=transfer)).status_code == 204
    assert (await client.put(path + "/supervisor", headers=main, json=transfer)).status_code == 409
    roster = (await client.get(URL, headers=supervisor)).json()["roster"]
    assert all(p["supervisor_id"] == str(admin_id) for p in roster)
    assert str(staff_id) in [p["id"] for p in roster]
    shared_invite = await client.post(path + "/invite", headers=supervisor)
    assert shared_invite.status_code == 409
    assert "shared account" in shared_invite.json()["detail"]
    async with database.AsyncSessionLocal() as db:
        await db.execute(text("SET LOCAL ROLE api_user"))
        await db.execute(
            text("""SELECT set_config('app.auth_user_uuid',:actor,true),
                set_config('app.staff_profile_uuid',:staff,true),
                set_config('app.role','admin',true),set_config('app.platform_scope','true',true),
                set_config('app.admin_action','staff.view',true)"""),
            {"actor": str(admin_user_id), "staff": str(admin_id)},
        )
        assert (
            await db.scalar(
                text("SELECT version FROM sub_admin_supervision WHERE staff_id=:id"),
                {"id": staff_id},
            )
            == 2
        )
        assert (
            await db.scalar(
                text("""UPDATE sub_admin_supervision SET version=version+1
                WHERE staff_id=:id RETURNING version"""),
                {"id": staff_id},
            )
            is None
        )
    suspended = await client.post(
        path + "/status", headers=supervisor, json={**status, "expected_version": 2}
    )
    assert suspended.status_code == 204, suspended.text
    assert (await client.get("/api/v1/auth/me", headers=_headers(sub_token))).status_code == 401
    restored = await client.post(
        path + "/status",
        headers=supervisor,
        json={**status, "expected_version": 3, "status": "active"},
    )
    assert restored.status_code == 204, restored.text
    assert (await client.get("/api/v1/auth/me", headers=_headers(sub_token))).status_code == 401
    moved = await client.put(
        path + "/supervisor",
        headers=main,
        json={"expected_version": 4, "supervisor_id": str(main_id)},
    )
    assert moved.status_code == 204
    assert (await client.post(path + "/invite", headers=supervisor)).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/admin/users/{user_id}/status",
            headers=supervisor,
            json={"status": "suspended", "reason": "Staff leave"},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_report_powers_are_live_scoped_and_export_is_independent(client):
    main_token, _, _ = await _primary_admin(client)
    token, actor_id, staff = await _additional_admin(client)
    main, admin = _headers(main_token), _headers(token)
    await _grant_powers(client, main, staff, [{"action": "reports.view", "scope": "loans"}])
    report = "/api/v1/admin/reports/leads"
    moment = datetime(2079, 2, 3, tzinfo=UTC)
    loans = await _seed_lead(business_line="loans", created_at=moment)
    estate = await _seed_lead(business_line="real_estate", created_at=moment)
    params = {"date_from": "2079-02-01", "date_to": "2079-02-05"}
    async with database.AsyncSessionLocal() as db:
        await db.execute(text("SET LOCAL ROLE api_user"))
        await db.execute(
            text("""SELECT set_config('app.auth_user_uuid',:actor,true),
            set_config('app.role','admin',true),set_config('app.platform_scope','true',true),
            set_config('app.staff_profile_uuid',:staff,true),
            set_config('app.admin_action','reports.view',true)"""),
            {"actor": str(actor_id), "staff": str(staff)},
        )
        ids = (
            await db.scalars(
                text("SELECT id FROM leads WHERE id IN (:loans,:estate)"),
                {"loans": loans, "estate": estate},
            )
        ).all()
        assert list(map(str, ids)) == [str(loans)]
        assert await db.scalar(text("SELECT count(*) FROM admin_authorities")) == 1

    response = await client.get(report, headers=admin, params=params)
    assert response.status_code == 200, response.text
    assert {row["business_line"] for row in response.json()["rows"]} == {"loans"}
    assert (
        await client.get(report, headers=admin, params={**params, "business_line": "real_estate"})
    ).status_code == 403
    assert (await client.get(report + "/export", headers=admin, params=params)).status_code == 403
    assert (
        await client.get("/api/v1/admin/staff-access?pending_only=true", headers=admin)
    ).status_code == 403
    await _grant_powers(client, main, staff, [])
    assert (await client.get(report, headers=admin, params=params)).status_code == 403


@pytest.mark.asyncio
async def test_return_all_revokes_invite_and_rejects_stale_roster(client):
    from conftest import unique_email, unique_mobile

    main_token, _, _ = await _primary_admin(client)
    token, _, staff_id = await _additional_admin(client)
    main, admin = _headers(main_token), _headers(token)
    await _grant_powers(
        client,
        main,
        staff_id,
        [{"action": "staff." + name, "scope": "platform"} for name in ("view", "create", "invite")],
    )
    response = await client.post(
        "/api/v1/admin/users/create",
        headers=admin,
        json={
            "role": "sub_admin",
            "first_name": "New",
            "last_name": "Report",
            "mobile": unique_mobile(),
            "email": unique_email(),
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["temp_password"] is None
    roster = (await client.get(URL, headers=admin)).json()["roster"]
    person = next(row for row in roster if row["staff_code"] == response.json()["staff_code"])
    invite = await client.post(URL + "/sub-admins/" + person["id"] + "/invite", headers=admin)
    assert invite.status_code == 201, invite.text
    public_path = "/api/v1/staff-invites/" + invite.json()["share_path"].split("/")[-1]
    assert (await client.get(public_path)).status_code == 200
    batch = URL + "/admins/" + str(staff_id) + "/return-roster"
    assert (await client.post(batch, headers=main, json={"versions": {}})).status_code == 409
    moved = await client.post(
        batch, headers=main, json={"versions": {p["id"]: p["version"] for p in roster}}
    )
    assert moved.status_code == 204, moved.text
    assert (await client.get(public_path)).status_code == 404
    assert (await client.get(URL, headers=admin)).json()["roster"] == []


@pytest.mark.asyncio
async def test_cutover_requires_a_review_and_accepts_explicitly_empty_grants(client, monkeypatch):
    from fastapi import HTTPException

    from app.core.deps import CurrentUser
    from app.services import admin_hierarchy

    _, user_id, root = await _primary_admin(client)
    _, _, delegated = await _additional_admin(client)
    actor = CurrentUser(
        id=user_id,
        staff_profile_uuid=root,
        role="admin",
        platform_scope="true",
        mobile="",
        jti="",
        exp=0,
    )
    # Rehearse a legacy database inside a transaction, including the cutover write.
    # Rollback restores the suite's original rollout state on exit.
    async with database.AsyncSessionLocal() as db:
        monkeypatch.setattr(db, "commit", db.flush)
        await db.execute(text("UPDATE admin_hierarchy_rollout SET enforced=false"))
        await db.execute(text("UPDATE admin_authorities SET reviewed=true WHERE legacy"))
        await db.execute(
            text("UPDATE admin_authorities SET legacy=true,reviewed=false WHERE staff_id=:id"),
            {"id": delegated},
        )
        with pytest.raises(HTTPException) as caught:
            await admin_hierarchy.enforce(db, actor)
        assert caught.value.status_code == 409
        from app.schemas.admin_hierarchy import GrantUpdate

        version = await db.scalar(
            text("SELECT version FROM admin_authorities WHERE staff_id=:id"), {"id": delegated}
        )
        await admin_hierarchy.save_grants(
            db, actor, delegated, GrantUpdate(expected_version=version, grants=[])
        )
        await admin_hierarchy.enforce(db, actor)
        assert await db.scalar(text("SELECT enforced FROM admin_hierarchy_rollout"))
