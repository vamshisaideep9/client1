"""Team banner uploads: private keys, type and size caps, processing and ownership.

Object storage is stubbed at the same boundary as the campaign media tests
(``storage`` and ``media_processing``); presigning is a local HMAC and runs for
real. Requires the PostgreSQL + Redis test harness.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
import redis.asyncio as aioredis
from PIL import Image
from sqlalchemy import delete, update

from app.cache.redis_keys import team_banner_media_presign_key
from app.core.config import settings
from app.db import session as database
from app.models.profile import StaffRole
from app.models.team_banner import TeamBanner, TeamBannerMedia
from app.services import media_processing, storage
from app.tests.test_team_banners_api import (
    API,
    _grants,
    _report_to,
    _staff,
    _tm,
    build_world,
    window,
)

STAGING = re.compile(r"^private/team-banners/staging/[0-9a-f-]{36}$")
CANONICAL = re.compile(r"^private/team-banners/[0-9a-f-]{36}/(image\.png|video\.mp4)$")


@pytest.fixture(autouse=True)
async def _clean():
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(delete(TeamBanner))
        await db.execute(delete(TeamBannerMedia))
    yield


@pytest.fixture
def stub_storage(monkeypatch):
    """Record deletions; let each test choose HEAD/sniff/processing outcomes."""
    buffer = BytesIO()
    Image.new("RGB", (1200, 400), "#17375e").save(buffer, format="PNG")
    png = buffer.getvalue()
    state = {"deleted": [], "size": len(png), "matches": True, "written": []}
    monkeypatch.setattr(storage, "head_object", lambda key: state["size"])
    monkeypatch.setattr(
        storage, "content_matches_declared_type", lambda key, content_type: state["matches"]
    )
    monkeypatch.setattr(storage, "delete_object", lambda key: state["deleted"].append(key))
    monkeypatch.setattr(storage, "read_object_bytes", lambda key, *, max_bytes: png)

    def canonicalize(source, destination, content_type, *, max_bytes):
        state["written"].append(destination)
        return len(png)

    monkeypatch.setattr(media_processing, "canonicalize_object", canonicalize)
    return state


async def _upload(client, person, content_type="image/png", byte_size=1000, expected=200):
    response = await client.post(
        f"{API}/media/upload-url",
        json={"content_type": content_type, "byte_size": byte_size},
        headers=person.headers,
    )
    assert response.status_code == expected, response.text
    return response.json()


async def _confirm(client, person, media_id, expected=201):
    response = await client.post(
        f"{API}/media", json={"media_id": media_id}, headers=person.headers
    )
    assert response.status_code == expected, response.text
    return response.json()


async def _stored(media_id) -> TeamBannerMedia:
    async with database.AsyncSessionLocal() as db:
        return await db.get(TeamBannerMedia, uuid.UUID(media_id))


@pytest.mark.asyncio
async def test_upload_url_allowlist_caps_and_roles(client):
    world = await build_world()
    ticket = await _upload(client, world["tm_b"])
    media = await _stored(ticket["media_id"])
    assert STAGING.match(media.upload_key) and media.status == "pending"
    assert media.owner_staff_uuid == world["tm_b"].profile.id
    assert ticket["max_bytes"] == 5 * 1024 * 1024 and ticket["expires_in"] == 300
    # The signed POST policy pins the private staging key and carries no ACL.
    assert ticket["fields"]["key"] == media.upload_key and "acl" not in ticket["fields"]
    video = await _upload(client, world["main"], "video/mp4", 20 * 1024 * 1024)
    assert video["max_bytes"] == 20 * 1024 * 1024

    for content_type, size in (
        ("image/gif", 10),
        ("image/svg+xml", 10),
        ("video/quicktime", 10),
        ("image/png", 5 * 1024 * 1024 + 1),
        ("video/mp4", 20 * 1024 * 1024 + 1),
    ):
        await _upload(client, world["tm_b"], content_type, size, expected=422)
    for name in ("tele1", "agent1", "client", "media_x"):
        await _upload(client, world[name], expected=403)

    # Per-account hourly quota, like other managed upload links.
    async with aioredis.from_url(settings.REDIS_URL) as redis:
        await redis.set(team_banner_media_presign_key(str(world["rm_c"].user.id)), 20, ex=60)
    await _upload(client, world["rm_c"], expected=429)


@pytest.mark.asyncio
async def test_image_confirm_and_banner_media_ownership(client, stub_storage):
    world = await build_world()
    ticket = await _upload(client, world["tm_b"])
    # Only the uploader confirms.
    await _confirm(client, world["main"], ticket["media_id"], expected=404)
    stub_storage["size"] = None  # not uploaded yet: stays pending
    await _confirm(client, world["tm_b"], ticket["media_id"], expected=422)
    assert (await _stored(ticket["media_id"])).status == "pending"
    stub_storage["size"] = 2048
    read = await _confirm(client, world["tm_b"], ticket["media_id"])
    assert read["kind"] == "image" and (read["width"], read["height"]) == (1200, 400)
    stored = await _stored(ticket["media_id"])
    assert stored.status == "active" and CANONICAL.match(stored.storage_key)
    assert stored.upload_key in stub_storage["deleted"]
    assert read["preview_url"].split("?")[0].endswith(stored.storage_key)
    assert "X-Amz-Expires=300" in read["preview_url"]
    # Confirming again is idempotent.
    assert (await _confirm(client, world["tm_b"], ticket["media_id"]))["id"] == read["id"]

    # A banner may use only active media its creator uploaded.
    body = {"title": "Image banner", "business_line": "loans", **window()}
    own = await client.post(
        API, json={**body, "image_media_id": read["id"]}, headers=world["tm_b"].headers
    )
    assert own.status_code == 201, own.text
    assert own.json()["media_kind"] == "image" and own.json()["media_url"]
    foreign = await client.post(
        API, json={**body, "image_media_id": read["id"]}, headers=world["main"].headers
    )
    assert foreign.status_code == 422
    assert [issue["loc"] for issue in foreign.json()["detail"]] == [["body", "image_media_id"]]
    as_video = await client.post(
        API, json={**body, "video_media_id": read["id"]}, headers=world["tm_b"].headers
    )
    assert as_video.status_code == 422
    assert [issue["loc"] for issue in as_video.json()["detail"]] == [["body", "video_media_id"]]
    pending = await _upload(client, world["tm_b"])
    unchecked = await client.post(
        API, json={**body, "image_media_id": pending["media_id"]}, headers=world["tm_b"].headers
    )
    assert unchecked.status_code == 422
    two = await client.post(
        API,
        json={**body, "image_media_id": read["id"], "youtube_url": "dQw4w9WgXcQ"},
        headers=world["tm_b"].headers,
    )
    assert two.status_code == 422

    # Approved, the image reaches the team as a short-lived private link only.
    banner = own.json()
    approved = await client.post(
        f"{API}/{banner['id']}/approve",
        json={"expected_version": 1},
        headers=world["admin_b"].headers,
    )
    assert approved.status_code == 200, approved.text
    feed = (await client.get(f"{API}/feed", headers=world["tele3"].headers)).json()
    (item,) = [entry for entry in feed["items"] if entry["id"] == banner["id"]]
    assert item["media_kind"] == "image" and "X-Amz-Signature" in item["media_url"]
    assert stored.storage_key in item["media_url"] and feed["media_expires_in"] == 300

    # Rejected media is never served: the banner drops out of the feed.
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            update(TeamBannerMedia)
            .where(TeamBannerMedia.id == stored.id)
            .values(
                status="rejected",
                storage_key=None,
                bytes=None,
                confirmed_at=None,
                width=None,
                height=None,
            )
        )
    feed = (await client.get(f"{API}/feed", headers=world["tele3"].headers)).json()
    assert banner["id"] not in {entry["id"] for entry in feed["items"]}


@pytest.mark.asyncio
async def test_video_processing_limits(client, stub_storage, monkeypatch):
    world = await build_world()
    calls = []

    def too_long(source, destination, *, policy):
        calls.append(policy)
        raise media_processing.VideoDurationExceeded

    monkeypatch.setattr(media_processing, "process_video_object", too_long)
    ticket = await _upload(client, world["main"], "video/mp4", 4096)
    await _confirm(client, world["main"], ticket["media_id"], expected=422)
    assert calls[0].max_duration_seconds == 60 and calls[0].max_bytes == 20 * 1024 * 1024
    rejected = await _stored(ticket["media_id"])
    assert rejected.status == "rejected" and rejected.storage_key is None
    assert rejected.upload_key in stub_storage["deleted"]
    await _confirm(client, world["main"], ticket["media_id"], expected=422)

    def unavailable(source, destination, *, policy):
        raise media_processing.ScannerUnavailable

    monkeypatch.setattr(media_processing, "process_video_object", unavailable)
    retry = await _upload(client, world["main"], "video/mp4", 4096)
    await _confirm(client, world["main"], retry["media_id"], expected=503)
    assert (await _stored(retry["media_id"])).status == "pending"

    def processed(source, destination, *, policy):
        return media_processing.VideoResult(size_bytes=3000, duration_seconds=42)

    monkeypatch.setattr(media_processing, "process_video_object", processed)
    read = await _confirm(client, world["main"], retry["media_id"])
    assert read["kind"] == "video" and read["duration_seconds"] == 42
    assert (await _stored(retry["media_id"])).storage_key.endswith("/video.mp4")

    # A mislabelled file (sniffed type differs) is rejected before processing.
    stub_storage["matches"] = False
    fake = await _upload(client, world["main"], "video/mp4", 4096)
    await _confirm(client, world["main"], fake["media_id"], expected=422)
    stub_storage["matches"] = True

    # An upload link not confirmed within an hour expires.
    late = await _upload(client, world["main"], "video/mp4", 4096)
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            update(TeamBannerMedia)
            .where(TeamBannerMedia.id == uuid.UUID(late["media_id"]))
            .values(created_at=datetime.now(UTC) - timedelta(hours=2))
        )
    await _confirm(client, world["main"], late["media_id"], expected=422)

    created = await client.post(
        API,
        json={"title": "Video banner", "video_media_id": read["id"], **window()},
        headers=world["main"].headers,
    )
    assert created.status_code == 201, created.text
    feed = (await client.get(f"{API}/feed", headers=world["agent2"].headers)).json()
    (item,) = [entry for entry in feed["items"] if entry["title"] == "Video banner"]
    assert item["media_kind"] == "video" and item["media_url"].split("?")[0].endswith("video.mp4")


@pytest.mark.asyncio
async def test_a_sub_admin_without_banner_grants_cannot_upload(client):
    world = await build_world()
    late = await _staff(StaffRole.SUB_ADMIN, "late")
    await _report_to(late, world["admin_a"])
    await _upload(client, late, expected=403)  # legacy access: no grants
    await _grants(late, [_tm("real_estate")])
    await _upload(client, late)
    await _grants(late, [], status="inactive")
    response = await client.post(
        f"{API}/media/upload-url",
        json={"content_type": "image/png", "byte_size": 10},
        headers=late.headers,
    )
    assert response.status_code in (401, 403)
