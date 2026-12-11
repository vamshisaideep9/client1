"""Round 5, item 3: video on the signed-in Client/Agent dashboard banner.

A dashboard banner may carry one YouTube video or one processed `banner_video`
MP4 (at most 60 seconds). It still goes through the Sub Admin draft -> Admin
approval workflow, the audience rules still decide which role sees it, and the
authenticated feed returns the video exactly as the public feed does: the
11-character id or the public MP4 URL, never a storage key or asset id.

Requires: running Postgres + Redis (the API test harness).
"""

from __future__ import annotations

import importlib.util
import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, text

from app.core.security import create_access_token
from app.models.banner import Banner, BannerPlacement, BannerStatus, BannerType
from app.models.campaign_media import CampaignMediaAsset
from app.models.profile import AgentProfile, ProfileStatus
from app.models.user import User
from app.services import media_processing
from app.tests.contest_support import main_admin_token
from conftest import full_registration, legacy_staff_token, unique_mobile

_YOUTUBE_ID = "dQw4w9WgXcQ"
# Above anything other test files seed, so leftovers never crowd these out of
# the one-banner-per-layer dashboard selection.
_TOP_PRIORITY = 2_147_000_000
_VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


async def _auth_user_uuid(mobile: str) -> str:
    import app.db.session as session_module

    async with session_module.AsyncSessionLocal() as db:
        row = (
            await db.execute(text("SELECT id FROM auth_users WHERE mobile = :m"), {"m": mobile})
        ).fetchone()
        assert row is not None
        return str(row[0])


async def _sub_admin_headers(client: AsyncClient) -> dict[str, str]:
    _, mobile = await full_registration(client, lines=["loans"])
    uid = await _auth_user_uuid(mobile)
    token = await legacy_staff_token(
        {"sub": uid, "role": "sub_admin", "business_line": "both", "platform_scope": "true"}
    )
    return {"Authorization": f"Bearer {token}"}


async def _agent_headers() -> tuple[dict[str, str], uuid.UUID]:
    import app.db.session as session_module

    async with session_module.AsyncSessionLocal() as db:
        user = User(
            first_name="Video",
            last_name="Agent",
            mobile=unique_mobile(),
            email=f"video-agent-{uuid.uuid4().hex[:12]}@example.com",
            password_hash="unused",
        )
        db.add(user)
        await db.flush()
        profile = AgentProfile(
            auth_user_uuid=user.id,
            agent_code=f"AG-{uuid.uuid4().hex[:10]}",
            business_line="loans",
            status=ProfileStatus.ACTIVE,
        )
        db.add(profile)
        await db.commit()
    token = create_access_token(
        {
            "sub": str(user.id),
            "role": "agent",
            "business_line": "loans",
            "agent_profile_uuid": str(profile.id),
            "platform_scope": "false",
        }
    )
    return {"Authorization": f"Bearer {token}"}, user.id


def _fake_video_processor(
    monkeypatch: pytest.MonkeyPatch, *, duration_seconds: int
) -> list[media_processing.VideoPolicy]:
    """Stand in for the isolated transcoder, applying the policy it is given.

    The real runtime is covered by test_media_processing.py; this keeps the
    API-level check honest about which duration cap the banner upload uses.
    """
    from app.services import campaign_media, storage

    policies: list[media_processing.VideoPolicy] = []

    def process(_source: str, _destination: str, *, policy: media_processing.VideoPolicy):
        policies.append(policy)
        if duration_seconds > policy.max_duration_seconds:
            raise media_processing.VideoDurationExceeded
        return media_processing.VideoResult(size_bytes=4096, duration_seconds=duration_seconds)

    monkeypatch.setattr(campaign_media.media_processing, "process_video_object", process)
    monkeypatch.setattr(storage, "delete_object", lambda _key: None)
    return policies


async def _upload_video_asset(client: AsyncClient, headers: dict[str, str]) -> Any:
    upload = await client.post(
        "/api/v1/campaign-media/image-upload-url",
        json={"content_type": "video/mp4", "filename": "dashboard-tour.mp4"},
        headers=headers,
    )
    assert upload.status_code == 200, upload.text
    return await client.post(
        "/api/v1/campaign-media",
        json={
            "business_line": "loans",
            "usage_type": "banner_video",
            "title": "Dashboard tour",
            "alt_text": "A short tour of the loan dashboard",
            "object_key": upload.json()["object_key"],
            "content_type": "video/mp4",
        },
        headers=headers,
    )


async def _create_submit_approve(
    client: AsyncClient, headers: dict[str, str], payload: dict[str, Any]
) -> dict[str, Any]:
    created = await client.post("/api/v1/banners", json=payload, headers=headers)
    assert created.status_code == 201, created.text
    banner_id = created.json()["id"]
    submitted = await client.post(f"/api/v1/banners/{banner_id}/submit", headers=headers)
    assert submitted.status_code == 200, submitted.text
    approved = await client.post(
        f"/api/v1/banners/{banner_id}/approve?expected_version={submitted.json()['version']}",
        headers={"Authorization": f"Bearer {await main_admin_token()}"},
    )
    assert approved.status_code == 200, approved.text
    # No start date and no category slot: due now, so approval publishes it.
    assert approved.json()["status"] == "live"
    return approved.json()


async def _delete(banner_ids: list[str], asset_ids: list[str]) -> None:
    import app.db.session as session_module

    async with session_module.AsyncSessionLocal() as db:
        if banner_ids:
            await db.execute(
                delete(Banner).where(Banner.id.in_([uuid.UUID(item) for item in banner_ids]))
            )
        if asset_ids:
            await db.execute(
                delete(CampaignMediaAsset).where(
                    CampaignMediaAsset.id.in_([uuid.UUID(item) for item in asset_ids])
                )
            )
        await db.commit()


async def _feed(client: AsyncClient, headers: dict[str, str]) -> dict[str, dict[str, Any]]:
    response = await client.get(
        "/api/v1/personalization/placements?business_line=loans", headers=headers
    )
    assert response.status_code == 200, response.text
    # The feed stays private and uncacheable now that it can carry video.
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["vary"] == "Authorization"
    return {row["id"]: row for row in response.json()["banners"]}


@pytest.mark.asyncio
async def test_dashboard_mp4_and_youtube_banners_reach_their_targeted_role(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    policies = _fake_video_processor(monkeypatch, duration_seconds=58)
    sub_headers = await _sub_admin_headers(client)
    agent_headers, _ = await _agent_headers()
    client_token, _ = await full_registration(client, lines=["loans"])
    client_headers = {"Authorization": f"Bearer {client_token}"}
    banner_ids: list[str] = []
    asset_ids: list[str] = []
    try:
        asset = await _upload_video_asset(client, sub_headers)
        assert asset.status_code == 201, asset.text
        asset_ids.append(asset.json()["id"])
        assert [policy.max_duration_seconds for policy in policies] == [60]

        agent_banner = await _create_submit_approve(
            client,
            sub_headers,
            {
                "business_line": "loans",
                "placement": "dashboard",
                "banner_type": "personalized",
                "title": "Agent dashboard video",
                "audience_rules": {"version": 1, "user_types": ["agent"]},
                "video_media_asset_id": asset.json()["id"],
                "priority": _TOP_PRIORITY,
            },
        )
        banner_ids.append(agent_banner["id"])
        assert agent_banner["video_media_asset_id"] == asset.json()["id"]
        assert agent_banner["youtube_video_id"] is None
        assert agent_banner["video_url"]

        client_banner = await _create_submit_approve(
            client,
            sub_headers,
            {
                "business_line": "loans",
                "placement": "dashboard",
                "banner_type": "personalized",
                "title": "Client dashboard video",
                "audience_rules": {"version": 1, "user_types": ["client"]},
                "youtube_url": f"https://youtu.be/{_YOUTUBE_ID}",
                "priority": _TOP_PRIORITY,
            },
        )
        banner_ids.append(client_banner["id"])
        assert client_banner["youtube_video_id"] == _YOUTUBE_ID

        agent_feed = await _feed(client, agent_headers)
        assert client_banner["id"] not in agent_feed
        served_mp4 = agent_feed[agent_banner["id"]]
        assert served_mp4["youtube_video_id"] is None
        assert served_mp4["video_url"] == agent_banner["video_url"]
        # The processed asset's own public URL (public/campaign-media/<uuid>/video.mp4).
        assert served_mp4["video_url"] == asset.json()["image_url"]
        assert re.search(
            r"/public/campaign-media/[0-9a-f-]{36}/video\.mp4$", served_mp4["video_url"]
        )
        # Display fields only: no storage key, asset id or targeting internals.
        assert set(served_mp4) == {
            "ends_at",
            "id",
            "banner_type",
            "title",
            "subtitle",
            "cta_label",
            "deep_link",
            "image_url",
            "youtube_video_id",
            "video_url",
        }

        client_feed = await _feed(client, client_headers)
        assert agent_banner["id"] not in client_feed
        served_youtube = client_feed[client_banner["id"]]
        assert served_youtube["youtube_video_id"] == _YOUTUBE_ID
        assert served_youtube["video_url"] is None

        # Dashboard content never reaches the anonymous public feed.
        public = await client.get("/api/v1/public/banners")
        assert public.status_code == 200
        public_ids = {row["id"] for row in public.json()["banners"]}
        assert not public_ids & set(banner_ids)
    finally:
        await _delete(banner_ids, asset_ids)


@pytest.mark.asyncio
async def test_dashboard_draft_can_switch_video_sources(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_video_processor(monkeypatch, duration_seconds=30)
    sub_headers = await _sub_admin_headers(client)
    banner_ids: list[str] = []
    asset_ids: list[str] = []
    try:
        created = await client.post(
            "/api/v1/banners",
            json={
                "business_line": "loans",
                "placement": "dashboard",
                "banner_type": "default",
                "title": "Dashboard draft",
                "audience_rules": {},
            },
            headers=sub_headers,
        )
        assert created.status_code == 201, created.text
        banner_ids.append(created.json()["id"])
        path = f"/api/v1/banners/{created.json()['id']}"

        youtube = await client.patch(
            path,
            json={"youtube_url": f"https://www.youtube.com/watch?v={_YOUTUBE_ID}"},
            headers=sub_headers,
        )
        assert youtube.status_code == 200, youtube.text
        assert youtube.json()["youtube_video_id"] == _YOUTUBE_ID

        asset = await _upload_video_asset(client, sub_headers)
        assert asset.status_code == 201, asset.text
        asset_ids.append(asset.json()["id"])
        uploaded = await client.patch(
            path, json={"video_media_asset_id": asset.json()["id"]}, headers=sub_headers
        )
        assert uploaded.status_code == 200, uploaded.text
        # Choosing an upload replaces the YouTube link (one source at a time).
        assert uploaded.json()["youtube_video_id"] is None
        assert uploaded.json()["video_media_asset_id"] == asset.json()["id"]

        cleared = await client.patch(path, json={"video_media_asset_id": None}, headers=sub_headers)
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["video_media_asset_id"] is None
        assert cleared.json()["video_url"] is None
    finally:
        await _delete(banner_ids, asset_ids)


@pytest.mark.asyncio
async def test_overlong_or_wrong_type_video_is_still_rejected(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    policies = _fake_video_processor(monkeypatch, duration_seconds=61)
    sub_headers = await _sub_admin_headers(client)
    banner_ids: list[str] = []
    asset_ids: list[str] = []
    try:
        overlong = await _upload_video_asset(client, sub_headers)
        assert overlong.status_code == 422, overlong.text
        assert "up to 60 seconds" in overlong.json()["detail"]
        assert [policy.max_duration_seconds for policy in policies] == [60]

        upload = await client.post(
            "/api/v1/campaign-media/image-upload-url",
            json={"content_type": "video/mp4", "filename": "not-a-banner-video.mp4"},
            headers=sub_headers,
        )
        assert upload.status_code == 200, upload.text
        # An MP4 can only ever be a banner video, never dashboard artwork.
        smuggled = await client.post(
            "/api/v1/campaign-media",
            json={
                "business_line": "loans",
                "usage_type": "dashboard_banner",
                "title": "Video as artwork",
                "alt_text": "Not allowed",
                "object_key": upload.json()["object_key"],
                "content_type": "video/mp4",
            },
            headers=sub_headers,
        )
        assert smuggled.status_code == 422, smuggled.text

        not_mp4 = await client.post(
            "/api/v1/campaign-media/image-upload-url",
            json={"content_type": "video/quicktime", "filename": "tour.mov"},
            headers=sub_headers,
        )
        assert not_mp4.status_code == 422, not_mp4.text

        # A non-video asset can never become a dashboard banner's video.
        import app.db.session as session_module

        async with session_module.AsyncSessionLocal() as db:
            image = CampaignMediaAsset(
                business_line="loans",
                usage_type="dashboard_banner",
                title="Dashboard artwork",
                alt_text="Dashboard artwork",
                tags=[],
                image_ref=f"public/campaign-media/{uuid.uuid4()}/artwork.webp",
                mime_type="image/webp",
                width=1600,
                height=480,
                byte_size=2048,
                source_type="upload",
                active=True,
            )
            db.add(image)
            await db.commit()
            asset_ids.append(str(image.id))
        rejected = await client.post(
            "/api/v1/banners",
            json={
                "business_line": "loans",
                "placement": "dashboard",
                "banner_type": "default",
                "title": "Image passed as video",
                "audience_rules": {},
                "video_media_asset_id": str(image.id),
            },
            headers=sub_headers,
        )
        assert rejected.status_code == 422, rejected.text

        bad_link = await client.post(
            "/api/v1/banners",
            json={
                "business_line": "loans",
                "placement": "dashboard",
                "banner_type": "default",
                "title": "Not a YouTube link",
                "audience_rules": {},
                "youtube_url": "https://evil.example/watch?v=dQw4w9WgXcQ",
            },
            headers=sub_headers,
        )
        assert bad_link.status_code == 422, bad_link.text

        both = await client.post(
            "/api/v1/banners",
            json={
                "business_line": "loans",
                "placement": "dashboard",
                "banner_type": "default",
                "title": "Two video sources",
                "audience_rules": {},
                "youtube_url": f"https://youtu.be/{_YOUTUBE_ID}",
                "video_media_asset_id": str(image.id),
            },
            headers=sub_headers,
        )
        assert both.status_code == 422, both.text
    finally:
        await _delete(banner_ids, asset_ids)


@pytest.mark.asyncio
async def test_public_video_is_unchanged_and_legacy_rows_stay_image_only_on_dashboards(
    client: AsyncClient,
) -> None:
    """The public feed still serves a homepage video. A legacy public row the
    dashboard feed falls back to (no template) keeps its image-only card there:
    video on the dashboard is a dashboard-placement decision."""
    import app.db.session as session_module

    client_token, mobile = await full_registration(client, lines=["loans"])
    author = uuid.UUID(await _auth_user_uuid(mobile))
    async with session_module.AsyncSessionLocal() as db:
        public = Banner(
            business_line="loans",
            placement=BannerPlacement.HOMEPAGE,
            banner_type=BannerType.DEFAULT,
            title="Homepage video campaign",
            youtube_video_id=_YOUTUBE_ID,
            audience_rules={},
            priority=_TOP_PRIORITY,
            status=BannerStatus.LIVE,
            created_by_uuid=author,
        )
        db.add(public)
        await db.commit()
        public_id = str(public.id)
    try:
        response = await client.get("/api/v1/public/banners")
        assert response.status_code == 200
        rows = {row["id"]: row for row in response.json()["banners"]}
        assert rows[public_id]["youtube_video_id"] == _YOUTUBE_ID

        dashboard = await _feed(client, {"Authorization": f"Bearer {client_token}"})
        assert dashboard[public_id]["youtube_video_id"] is None
        assert dashboard[public_id]["video_url"] is None
    finally:
        await _delete([public_id], [])


def _load_migration(filename: str) -> Any:
    spec = importlib.util.spec_from_file_location(
        filename.removesuffix(".py"), _VERSIONS / filename
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _RecordingOp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, name: str):
        def record(*args: Any, **kwargs: Any) -> None:
            self.calls.append((name, args, kwargs))

        return record


def _normalize(sql: str) -> str:
    return re.sub(r"\s+", " ", sql).strip()


def test_downgrade_clears_dashboard_video_then_restores_the_original_constraint() -> None:
    original = _load_migration("c3e5a7b9d1f4_banner_video.py")
    original.op = _RecordingOp()
    original.upgrade()
    created = [
        args
        for name, args, _ in original.op.calls
        if name == "create_check_constraint" and args[0] == "ck_banners_video_public_only"
    ]
    assert len(created) == 1

    migration = _load_migration("f233a2b3c4e1_dashboard_banner_video.py")
    assert migration.down_revision == "f232a2b3c4e0"
    migration.op = _RecordingOp()
    migration.upgrade()
    assert migration.op.calls == [
        ("drop_constraint", ("ck_banners_video_public_only", "banners"), {"type_": "check"})
    ]

    migration.op = _RecordingOp()
    migration.downgrade()
    (clear_name, clear_args, _), (restore_name, restore_args, _) = migration.op.calls
    assert clear_name == "execute"
    clear_sql = _normalize(clear_args[0])
    assert "WHERE placement = 'dashboard'" in clear_sql
    for column in ("youtube_video_id = NULL", "video_media_asset_id = NULL", "video_key = NULL"):
        assert column in clear_sql
    assert restore_name == "create_check_constraint"
    assert restore_args == created[0]


@pytest.mark.asyncio
async def test_downgrade_cleanup_leaves_no_row_violating_the_restored_constraint(
    client: AsyncClient,
) -> None:
    """Runs the downgrade's UPDATE inside a rolled-back transaction: afterwards
    no banner violates the constraint the downgrade recreates, and only the
    dashboard row lost its video."""
    import app.db.session as session_module

    migration = _load_migration("f233a2b3c4e1_dashboard_banner_video.py")
    _, mobile = await full_registration(client, lines=["loans"])
    author = uuid.UUID(await _auth_user_uuid(mobile))
    async with session_module.AsyncSessionLocal() as db:
        dashboard = Banner(
            business_line="loans",
            placement=BannerPlacement.DASHBOARD,
            banner_type=BannerType.DEFAULT,
            title="Dashboard video before downgrade",
            youtube_video_id=_YOUTUBE_ID,
            audience_rules={},
            status=BannerStatus.DRAFT,
            created_by_uuid=author,
        )
        homepage = Banner(
            business_line="loans",
            placement=BannerPlacement.HOMEPAGE,
            banner_type=BannerType.DEFAULT,
            title="Homepage video survives downgrade",
            youtube_video_id=_YOUTUBE_ID,
            audience_rules={},
            status=BannerStatus.DRAFT,
            created_by_uuid=author,
        )
        db.add_all([dashboard, homepage])
        await db.commit()
        ids = [str(dashboard.id), str(homepage.id)]
    try:
        async with session_module.AsyncSessionLocal() as db:
            await db.execute(text(migration.CLEAR_DASHBOARD_VIDEO_SQL))
            violations = await db.scalar(
                text(f"SELECT count(*) FROM banners WHERE NOT ({migration._VIDEO_PUBLIC_ONLY})")
            )
            assert violations == 0
            rows = dict(
                (
                    await db.execute(
                        select(Banner.id, Banner.youtube_video_id).where(
                            Banner.id.in_([uuid.UUID(item) for item in ids])
                        )
                    )
                ).all()
            )
            assert rows[dashboard.id] is None
            assert rows[homepage.id] == _YOUTUBE_ID
            await db.rollback()
    finally:
        await _delete(ids, [])
