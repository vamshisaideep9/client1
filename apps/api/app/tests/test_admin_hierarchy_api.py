"""Main Admin hierarchy, Sub Admin payout grants, and standalone payouts."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text

from app.core.config import settings
from app.core.security import create_access_token
from app.models.profile import (
    ProfileScope,
    ProfileStatus,
    StaffFeatureGrant,
    StaffProfile,
    StaffRole,
)
from app.models.user import User
from app.services import payments
from conftest import do_login, full_registration, unique_email, unique_mobile


async def _user_id(mobile: str) -> uuid.UUID:
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.mobile == mobile))


def _staff_token(
    *,
    user_id: uuid.UUID,
    profile_id: uuid.UUID,
    role: str,
    session_version: int = 1,
    features: list[str] | None = None,
) -> str:
    return create_access_token(
        {
            "sub": str(user_id),
            "role": role,
            "business_line": "",
            "platform_scope": "true",
            "staff_profile_uuid": str(profile_id),
            "staff_features": features or [],
            "session_version": session_version,
        }
    )


async def _primary_admin(client: AsyncClient) -> tuple[str, uuid.UUID, uuid.UUID]:
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        existing = await db.scalar(
            select(StaffProfile).where(StaffProfile.is_primary_admin.is_(True))
        )
        if existing is not None:
            user = await db.get(User, existing.auth_user_uuid)
            return (
                _staff_token(
                    user_id=user.id,
                    profile_id=existing.id,
                    role="admin",
                    session_version=user.session_version,
                ),
                user.id,
                existing.id,
            )

    _, mobile = await full_registration(client)
    user_id = await _user_id(mobile)
    profile = StaffProfile(
        auth_user_uuid=user_id,
        role=StaffRole.ADMIN,
        scope=ProfileScope.PLATFORM,
        business_line=None,
        staff_code=f"MAIN{uuid.uuid4().hex[:8]}",
        status=ProfileStatus.ACTIVE,
        is_primary_admin=True,
    )
    async with session_mod.AsyncSessionLocal() as db:
        db.add(profile)
        await db.commit()
    return (
        _staff_token(user_id=user_id, profile_id=profile.id, role="admin"),
        user_id,
        profile.id,
    )


async def _sub_admin(client: AsyncClient) -> tuple[str, uuid.UUID, uuid.UUID, str]:
    import app.db.session as session_mod

    _, mobile = await full_registration(client)
    user_id = await _user_id(mobile)
    profile = StaffProfile(
        auth_user_uuid=user_id,
        role=StaffRole.SUB_ADMIN,
        scope=ProfileScope.PLATFORM,
        business_line=None,
        staff_code=f"SUB{uuid.uuid4().hex[:8]}",
        status=ProfileStatus.ACTIVE,
    )
    async with session_mod.AsyncSessionLocal() as db:
        db.add(profile)
        await db.commit()
    return (
        _staff_token(user_id=user_id, profile_id=profile.id, role="sub_admin"),
        user_id,
        profile.id,
        mobile,
    )


async def _additional_admin(client: AsyncClient) -> tuple[str, uuid.UUID, uuid.UUID]:
    primary_token, _primary_user_id, _primary_profile_id = await _primary_admin(client)
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        profile = await db.scalar(
            select(StaffProfile)
            .where(
                StaffProfile.role == StaffRole.ADMIN,
                StaffProfile.status == ProfileStatus.ACTIVE,
                StaffProfile.is_primary_admin.is_(False),
                StaffProfile.scope == ProfileScope.PLATFORM,
                StaffProfile.id.in_(
                    text("SELECT staff_id FROM admin_authorities WHERE NOT legacy")
                ),
            )
            .limit(1)
        )
    if profile is None:
        mobile = unique_mobile()
        created = await client.post(
            "/api/v1/admin/users/create",
            headers=_headers(primary_token),
            json={
                "first_name": "Additional",
                "last_name": "Admin",
                "mobile": mobile,
                "email": unique_email(),
                "role": "admin",
            },
        )
        assert created.status_code == 201, created.text
        user_id = await _user_id(mobile)
        async with session_mod.AsyncSessionLocal() as db:
            profile = await db.scalar(
                select(StaffProfile).where(
                    StaffProfile.auth_user_uuid == user_id,
                    StaffProfile.role == StaffRole.ADMIN,
                )
            )
    async with session_mod.AsyncSessionLocal() as db:
        user = await db.get(User, profile.auth_user_uuid)
    return (
        _staff_token(
            user_id=user.id,
            profile_id=profile.id,
            role="admin",
            session_version=user.session_version,
        ),
        user.id,
        profile.id,
    )


async def _grant_powers(client, main, staff_id, grants):
    url = "/api/v1/admin/hierarchy"
    hierarchy = await client.get(url, headers=main)
    assert hierarchy.status_code == 200, hierarchy.text
    admin = next(a for a in hierarchy.json()["admins"] if a["id"] == str(staff_id))
    saved = await client.put(
        f"{url}/admins/{staff_id}/grants",
        headers=main,
        json={"expected_version": admin["version"], "grants": grants},
    )
    assert saved.status_code == 204, saved.text


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_scoped_access_pending_activation_revoke_and_restore(client: AsyncClient) -> None:
    main_token, _, _ = await _primary_admin(client)
    additional_token, _, additional_id = await _additional_admin(client)
    main, additional = _headers(main_token), _headers(additional_token)
    payload = {
        "first_name": "Scoped",
        "last_name": "Reviewer",
        "mobile": unique_mobile(),
        "email": unique_email(),
        "role": "sub_admin",
    }
    media = {"assignment": "media_sub_admin", "business_line": "real_estate", "actions": ["view"]}
    finance = {
        "assignment": "account_manager",
        "business_line": "loans",
        "actions": ["view", "prepare"],
    }
    create_url = "/api/v1/admin/users/create"
    await _grant_powers(client, main, additional_id, [])
    assert (await client.post(create_url, headers=additional, json=payload)).status_code == 403
    await _grant_powers(
        client,
        main,
        additional_id,
        [
            {"action": "staff.create", "scope": "platform"},
            {"action": "staff.view", "scope": "platform"},
        ],
    )
    denied = await client.post(
        create_url, headers=additional, json={**payload, "sub_admin_grants": [media]}
    )
    assert denied.status_code == 403
    created = await client.post(create_url, headers=additional, json=payload)
    assert created.status_code == 201, created.text
    user_id = uuid.UUID(created.json()["auth_user_uuid"])

    pending = await client.get("/api/v1/admin/hierarchy", headers=additional)
    assert pending.status_code == 200, pending.text
    entry = next(
        e for e in pending.json()["roster"] if e["staff_code"] == created.json()["staff_code"]
    )
    assert entry["access_status"] == "pending"
    assert entry["supervisor_id"] == str(additional_id)
    staff_id = uuid.UUID(entry["id"])
    access_url = f"/api/v1/admin/staff-access/{staff_id}/dashboard"

    def reviewer(version: int) -> dict:
        return _headers(
            _staff_token(
                user_id=user_id, profile_id=staff_id, role="sub_admin", session_version=version
            )
        )

    pending_home = await client.get("/api/v1/auth/me", headers=reviewer(1))
    assert pending_home.json()["sub_admin_access"]["status"] == "pending"
    assert (await client.get("/api/v1/banners", headers=reviewer(1))).status_code == 403
    assert (await client.get("/api/v1/attendance/me", headers=reviewer(1))).status_code == 403

    activate = {"status": "active", "expected_version": 1, "grants": [media, finance]}
    assert (await client.put(access_url, headers=additional, json=activate)).status_code == 403
    active = await client.put(access_url, headers=main, json=activate)
    assert active.status_code == 200, active.text
    assert (await client.put(access_url, headers=main, json=activate)).status_code == 409
    assert (await client.get("/api/v1/banners", headers=reviewer(1))).status_code == 401
    assert (await client.get("/api/v1/banners", headers=reviewer(2))).status_code == 200
    assert (await client.get("/api/v1/manager/teams", headers=reviewer(2))).status_code == 403
    assert (await client.get("/api/v1/sub-admin/home", headers=reviewer(2))).status_code == 403
    assert (await client.get("/api/v1/payouts", headers=reviewer(2))).status_code == 200
    search_url = "/api/v1/payouts/recipients?q=Scoped&business_line="
    assert (await client.get(search_url + "real_estate", headers=reviewer(2))).status_code == 403
    assert (await client.get(search_url + "loans", headers=reviewer(2))).status_code == 200
    _, recipient_mobile = await full_registration(client)
    recipient = await _user_id(recipient_mobile)
    payout = _manual_payout(recipient, "scoped-account-manager")
    attempted = await client.post(
        "/api/v1/payouts", headers=reviewer(2), json={**payout, "business_line": "real_estate"}
    )
    assert attempted.status_code == 403
    prepared = await client.post("/api/v1/payouts", headers=reviewer(2), json=payout)
    assert prepared.status_code == 201, prepared.text
    assert prepared.json()["status"] == "pending_approval"
    payout_id = prepared.json()["id"]
    assert (
        await client.post(f"/api/v1/payouts/{payout_id}/approve", headers=reviewer(2))
    ).status_code == 403

    removal = await client.put(
        access_url, headers=main, json={"status": "inactive", "expected_version": 2, "grants": []}
    )
    assert removal.status_code == 200, removal.text
    assert (await client.get("/api/v1/auth/me", headers=reviewer(2))).status_code == 401
    restored = await client.put(
        access_url, headers=main, json={"status": "active", "expected_version": 3, "grants": []}
    )
    assert restored.status_code == 200, restored.text
    assert (await client.get("/api/v1/payouts", headers=reviewer(4))).status_code == 403
    history_url = f"/api/v1/admin/staff-access/{staff_id}/history"
    history = await client.get(history_url, headers=main)
    assert history.status_code == 200, history.text
    assert [item["after"]["version"] for item in history.json()] == [4, 3, 2, 1]


@pytest.mark.asyncio
async def test_relationship_scope_filters_agent_identity_and_activity(client: AsyncClient) -> None:
    from app.db import session
    from app.models.profile import AgentProfile

    main_token, _, _ = await _primary_admin(client)
    legacy_token, user_id, staff_id, _ = await _sub_admin(client)
    ids = {}
    for line in ("loans", "real_estate"):
        _, mobile = await full_registration(client)
        agent_user_id = await _user_id(mobile)
        async with session.AsyncSessionLocal() as db:
            agent = AgentProfile(
                auth_user_uuid=agent_user_id,
                agent_code=f"SCOPED{uuid.uuid4().hex[:10]}",
                business_line=line,
                status=ProfileStatus.ACTIVE,
            )
            db.add(agent)
            await db.commit()
            ids[line] = str(agent.id)

    grant = {
        "assignment": "relationship_manager",
        "business_line": "loans",
        "actions": ["view", "follow_up"],
        "agent_profile_ids": [ids["real_estate"]],
    }
    url = f"/api/v1/admin/staff-access/{staff_id}/dashboard"
    response = await client.put(
        url,
        headers=_headers(main_token),
        json={
            "expected_version": 0,
            "status": "active",
            "grants": [grant],
        },
    )
    assert response.status_code == 422
    grant["agent_profile_ids"] = [ids["loans"]]
    response = await client.put(
        url,
        headers=_headers(main_token),
        json={
            "expected_version": 0,
            "status": "active",
            "grants": [grant],
        },
    )
    assert response.status_code == 200, response.text
    assert (
        await client.get("/api/v1/relationships", headers=_headers(legacy_token))
    ).status_code == 401
    headers = _headers(
        _staff_token(user_id=user_id, profile_id=staff_id, role="sub_admin", session_version=2)
    )
    visible = await client.get("/api/v1/relationships", headers=headers)
    assert visible.status_code == 200, visible.text
    assert [agent["id"] for agent in visible.json()] == [ids["loans"]]
    assert "mobile" not in visible.json()[0]
    body = {"kind": "recommendation", "note": "Follow up on onboarding."}
    activity = f"/api/v1/relationships/{ids['loans']}/activity"
    denied = f"/api/v1/relationships/{ids['real_estate']}/activity"
    assert (await client.get(denied, headers=headers)).status_code == 404
    assert (await client.post(denied, headers=headers, json=body)).status_code == 404
    assert (await client.post(activity, headers=headers, json=body)).status_code == 201
    assert (await client.get(activity, headers=headers)).json()[0]["note"] == body["note"]


@pytest.mark.asyncio
async def test_team_and_media_permissions_are_independent_by_line(client: AsyncClient) -> None:
    from app.db import session
    from app.models.campaign_media import CampaignMediaAsset
    from app.models.staff_team import StaffTeam

    main_token, _, _ = await _primary_admin(client)
    _, user_id, staff_id, _ = await _sub_admin(client)
    assets = {}
    async with session.AsyncSessionLocal() as db:
        for line in ("loans", "real_estate", "both"):
            image_ref = f"public/campaign-media/{uuid.uuid4()}/artwork.png"
            asset = CampaignMediaAsset(
                title=f"Test artwork {line}",
                business_line=line,
                usage_type="dashboard_offer",
                image_ref=image_ref,
                alt_text="Example campaign artwork",
                source_type="upload",
                mime_type="image/png",
                byte_size=1024,
            )
            db.add(asset)
            assets[line] = asset
            if line != "both":
                db.add(
                    StaffTeam(
                        manager_staff_profile_uuid=staff_id,
                        name=f"Scoped {line}",
                        business_line=line,
                        member_role="employee",
                    )
                )
        await db.commit()
    response = await client.put(
        f"/api/v1/admin/staff-access/{staff_id}/dashboard",
        headers=_headers(main_token),
        json={
            "expected_version": 0,
            "status": "active",
            "grants": [
                {"assignment": "team_manager", "business_line": "loans", "actions": ["view"]},
                {
                    "assignment": "media_sub_admin",
                    "business_line": "real_estate",
                    "actions": ["view", "edit"],
                },
            ],
        },
    )
    assert response.status_code == 200, response.text
    headers = _headers(
        _staff_token(user_id=user_id, profile_id=staff_id, role="sub_admin", session_version=2)
    )
    teams = await client.get("/api/v1/manager/teams", headers=headers)
    assert teams.status_code == 200, teams.text
    assert [team["business_line"] for team in teams.json()["teams"]] == ["loans"]
    visible = await client.get("/api/v1/campaign-media", headers=headers)
    assert visible.status_code == 200, visible.text
    returned_ids = {row["id"] for row in visible.json()["assets"]}
    assert str(assets["real_estate"].id) in returned_ids
    assert not returned_ids.intersection(str(assets[line].id) for line in ("loans", "both"))
    denied = await client.patch(
        f"/api/v1/campaign-media/{assets['loans'].id}",
        headers=headers,
        json={"title": "Out of scope"},
    )
    assert denied.status_code == 404
    allowed = await client.patch(
        f"/api/v1/campaign-media/{assets['real_estate'].id}",
        headers=headers,
        json={"title": "In scope"},
    )
    assert allowed.status_code == 200, allowed.text


def _manual_payout(recipient_user_uuid: uuid.UUID, suffix: str) -> dict:
    return {
        "recipient_user_uuid": str(recipient_user_uuid),
        "type": "cashback",
        "business_line": "loans",
        "amount_paise": 2500,
        "destination_type": "cheque",
        "destination": {},
        "idempotency_key": f"hierarchy-{suffix}-{uuid.uuid4().hex[:12]}",
    }


@pytest.mark.asyncio
async def test_primary_admin_can_create_only_three_additional_admins(
    client: AsyncClient,
) -> None:
    primary_token, primary_user_id, _primary_profile_id = await _primary_admin(client)
    access = await client.get("/api/v1/admin/staff-access", headers=_headers(primary_token))
    assert access.status_code == 200, access.text
    count = access.json()["additional_admin_count"]

    for index in range(max(0, 3 - count)):
        admin_mobile = unique_mobile()
        created = await client.post(
            "/api/v1/admin/users/create",
            headers=_headers(primary_token),
            json={
                "first_name": "Delegated",
                "last_name": f"Admin {index}",
                "mobile": admin_mobile,
                "email": unique_email(),
                "role": "admin",
            },
        )
        assert created.status_code == 201, created.text

    overflow = await client.post(
        "/api/v1/admin/users/create",
        headers=_headers(primary_token),
        json={
            "first_name": "Fourth",
            "last_name": "Admin",
            "mobile": unique_mobile(),
            "email": unique_email(),
            "role": "admin",
        },
    )
    assert overflow.status_code == 409

    secondary_token, _, _ = await _additional_admin(client)
    denied = await client.post(
        "/api/v1/admin/users/create",
        headers=_headers(secondary_token),
        json={
            "first_name": "No",
            "last_name": "Delegation",
            "mobile": unique_mobile(),
            "email": unique_email(),
            "role": "admin",
        },
    )
    assert denied.status_code == 403
    protected = await client.post(
        f"/api/v1/admin/users/{primary_user_id}/delete",
        headers=_headers(secondary_token),
        json={"reason": "Main Admin lifecycle invariant"},
    )
    assert protected.status_code == 403


@pytest.mark.asyncio
async def test_main_admin_grants_sub_admin_payout_requests_and_admin_approves(
    client: AsyncClient,
) -> None:
    primary_token, _primary_user_id, _primary_profile_id = await _primary_admin(client)
    old_sub_token, sub_user_id, sub_profile_id, sub_mobile = await _sub_admin(client)
    _, recipient_mobile = await full_registration(client, lines=["loans"])
    recipient_user_id = await _user_id(recipient_mobile)

    denied = await client.get("/api/v1/payouts", headers=_headers(old_sub_token))
    assert denied.status_code == 403

    granted = await client.put(
        f"/api/v1/admin/staff-access/{sub_profile_id}/features",
        headers=_headers(primary_token),
        json={"feature": "payout_requests", "enabled": True},
    )
    assert granted.status_code == 200, granted.text
    target = next(
        entry
        for entry in granted.json()["entries"]
        if entry["staff_profile_uuid"] == str(sub_profile_id)
    )
    assert target["features"] == ["payout_requests"]

    invalidated = await client.get("/api/v1/payouts", headers=_headers(old_sub_token))
    assert invalidated.status_code == 401

    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        assert await db.get(StaffFeatureGrant, (sub_profile_id, "payout_requests")) is not None
    # A normal login must load the persisted grant into signed access claims;
    # the route and payout RLS context consume that claim on the next request.
    sub_token = await do_login(client, sub_mobile)

    search = await client.get(
        "/api/v1/payouts/recipients",
        params={"q": recipient_mobile[-6:]},
        headers=_headers(sub_token),
    )
    assert search.status_code == 200, search.text
    assert any(
        row["auth_user_uuid"] == str(recipient_user_id) for row in search.json()["recipients"]
    )

    created = await client.post(
        "/api/v1/payouts",
        headers=_headers(sub_token),
        json=_manual_payout(recipient_user_id, "sub-admin"),
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "pending_approval"

    sub_approve = await client.post(
        f"/api/v1/payouts/{created.json()['id']}/approve",
        headers=_headers(sub_token),
    )
    assert sub_approve.status_code == 403

    approved = await client.post(
        f"/api/v1/payouts/{created.json()['id']}/approve",
        headers=_headers(primary_token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    revoked = await client.put(
        f"/api/v1/admin/staff-access/{sub_profile_id}/features",
        headers=_headers(primary_token),
        json={"feature": "payout_requests", "enabled": False},
    )
    assert revoked.status_code == 200, revoked.text
    target = next(
        entry
        for entry in revoked.json()["entries"]
        if entry["staff_profile_uuid"] == str(sub_profile_id)
    )
    assert target["features"] == []
    assert (await client.get("/api/v1/payouts", headers=_headers(sub_token))).status_code == 401
    signed_in_without_grant = await do_login(client, sub_mobile)
    assert (
        await client.get("/api/v1/payouts", headers=_headers(signed_in_without_grant))
    ).status_code == 403


@pytest.mark.asyncio
async def test_main_admin_payout_is_standalone_and_has_no_checker(
    client: AsyncClient,
) -> None:
    primary_token, _primary_user_id, _primary_profile_id = await _primary_admin(client)
    _, recipient_mobile = await full_registration(client, lines=["loans"])
    recipient_user_id = await _user_id(recipient_mobile)

    created = await client.post(
        "/api/v1/payouts",
        headers=_headers(primary_token),
        json=_manual_payout(recipient_user_id, "main-admin"),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "approved"
    assert body["checker_user_uuid"] is None
    assert body["viewer_can_approve"] is False


def _online_payout(recipient_user_uuid: uuid.UUID, suffix: str) -> dict:
    return {
        **_manual_payout(recipient_user_uuid, suffix),
        "destination_type": "vpa",
        "destination": {"vpa": "9876543210@okhdfc"},
    }


async def _payouts_with_key(idempotency_key: str) -> int:
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        return await db.scalar(
            text("SELECT count(*) FROM payouts WHERE idempotency_key = :k"),
            {"k": idempotency_key},
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("env", ["production", "staging"])
async def test_main_admin_online_payout_is_refused_without_gateway_outside_development(
    client: AsyncClient, monkeypatch, env: str
) -> None:
    """A Main Admin payout is approved at creation and initiated straight away,
    so without keys outside development it is refused before anything is
    written. Cheques stay standalone."""
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")
    primary_token, _primary_user_id, _primary_profile_id = await _primary_admin(client)
    _, recipient_mobile = await full_registration(client, lines=["loans"])
    recipient_user_id = await _user_id(recipient_mobile)

    monkeypatch.setattr(settings, "ENV", env)
    online = _online_payout(recipient_user_id, "main-online")
    refused = await client.post("/api/v1/payouts", headers=_headers(primary_token), json=online)
    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"] == payments.GATEWAY_UNCONFIGURED
    assert await _payouts_with_key(online["idempotency_key"]) == 0

    # Manual cheques need the caps outside development, and nothing else.
    monkeypatch.setattr(settings, "PAYOUT_MAX_AMOUNT_PAISE", 1_000_000)
    monkeypatch.setattr(settings, "PAYOUT_DAILY_CAP_PAISE", 10_000_000_000)
    cheque = await client.post(
        "/api/v1/payouts",
        headers=_headers(primary_token),
        json=_manual_payout(recipient_user_id, "main-cheque"),
    )
    assert cheque.status_code == 201, cheque.text
    assert cheque.json()["status"] == "approved"


@pytest.mark.asyncio
async def test_main_admin_online_payout_mock_settles_in_development(
    client: AsyncClient, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")
    monkeypatch.setattr(settings, "ENV", "development")
    primary_token, _primary_user_id, _primary_profile_id = await _primary_admin(client)
    _, recipient_mobile = await full_registration(client, lines=["loans"])
    recipient_user_id = await _user_id(recipient_mobile)

    created = await client.post(
        "/api/v1/payouts",
        headers=_headers(primary_token),
        json=_online_payout(recipient_user_id, "main-online-dev"),
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "paid"
    assert created.json()["gateway_payout_id"].startswith("pout_mock_")


@pytest.mark.asyncio
async def test_additional_admin_payout_requires_a_different_admin(
    client: AsyncClient,
) -> None:
    primary_token, _primary_user_id, _primary_profile_id = await _primary_admin(client)
    additional_token, _additional_user_id, _additional_profile_id = await _additional_admin(client)
    _, recipient_mobile = await full_registration(client, lines=["loans"])
    recipient_user_id = await _user_id(recipient_mobile)

    await _grant_powers(
        client,
        _headers(primary_token),
        _additional_profile_id,
        [
            {"action": "payments.create_payout", "scope": "loans"},
            {"action": "payments.approve_payout", "scope": "loans"},
        ],
    )
    created = await client.post(
        "/api/v1/payouts",
        headers=_headers(additional_token),
        json=_manual_payout(recipient_user_id, "additional-admin"),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "pending_approval"

    self_approval = await client.post(
        f"/api/v1/payouts/{body['id']}/approve",
        headers=_headers(additional_token),
    )
    assert self_approval.status_code == 403
    approved = await client.post(
        f"/api/v1/payouts/{body['id']}/approve",
        headers=_headers(primary_token),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
