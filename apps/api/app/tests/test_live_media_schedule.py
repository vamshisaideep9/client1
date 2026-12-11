import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select

import app.db.session as db_session
from app.api.v1.media_events import PublicationEvents, media_events
from app.jobs.cms_activation import cms_activation
from app.models.banner import Banner
from app.models.property import Property
from app.models.property_media import PropertyMedia
from app.models.website_content import WebsiteDocument, WebsiteRevision
from app.schemas.media_window import MediaWindow, placement_visible
from app.tests.test_public_banners import (
    _author_uuid,
    _delete_properties,
    _seed_banner,
    _seed_property,
)


def test_windows_are_independent_and_end_is_exclusive():
    now = datetime.now(UTC)
    windows = {"cover": {"starts_at": now}, "gallery": {"ends_at": now}}
    assert placement_visible(windows, "cover", now)
    assert not placement_visible(windows, "gallery", now)
    assert placement_visible(None, "gallery", now)
    with pytest.raises(ValueError):
        MediaWindow(starts_at=now, ends_at=now)


@pytest.mark.asyncio
async def test_browser_stream_has_complete_frames_and_no_inventory():
    events = PublicationEvents()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(publication_events=events)))
    response = await media_events(request)
    stream = response.body_iterator
    initial = await anext(stream)
    assert initial.startswith("data: ") and initial.endswith("\n\n")
    datetime.fromisoformat(initial.removeprefix("data: ").strip())
    events.signal()
    changed = await asyncio.wait_for(anext(stream), timeout=1)
    assert changed.endswith("\n\n")
    await stream.aclose()


@pytest.mark.asyncio
async def test_slot_handoff_in_one_transaction(client):
    author = await _author_uuid(client)
    now = datetime.now(UTC)
    first = await _seed_banner(
        author=author, status="live", title="Outgoing", category_key="loans", ends_at=now
    )
    second = await _seed_banner(
        author=author, status="approved", title="Incoming", category_key="loans", starts_at=now
    )
    ids = [UUID(first), UUID(second)]
    try:
        await cms_activation()
        async with db_session.AsyncSessionLocal() as db:
            assert (await db.get(Banner, ids[0])).status == "archived"
            assert (await db.get(Banner, ids[1])).status == "live"
    finally:
        async with db_session.AsyncSessionLocal() as db:
            await db.execute(delete(Banner).where(Banner.id.in_(ids)))
            await db.commit()


@pytest.mark.asyncio
async def test_website_media_returns_only_current_published_placements(client):
    author = UUID(await _author_uuid(client))
    key = "article/schedule-" + uuid4().hex
    now = datetime.now(UTC)
    source = "abcdefghijk"

    def entry(label, **bounds):
        return {
            "label": label,
            "youtube_id": source,
            **{k: v.isoformat() for k, v in bounds.items()},
        }

    media = [
        entry("future", starts_at=now + timedelta(hours=2)),
        entry("current", starts_at=now - timedelta(seconds=2)),
        entry("expired", ends_at=now),
    ]
    async with db_session.AsyncSessionLocal() as db:
        db.add(
            WebsiteDocument(
                key=key, version=2, published_revision=1, draft={"media": [entry("draft")]}
            )
        )
        await db.flush()
        db.add(
            WebsiteRevision(
                key=key, revision=1, content={"media": media}, published_at=now, actor_id=author
            )
        )
        await db.commit()
    try:
        res = await client.get("/api/v1/public/website-content/media/" + key)
        assert res.status_code == 200
        assert [item["label"] for item in res.json()] == ["current"]
        assert res.json()[0]["position"] == 1
        doc = await client.get("/api/v1/public/website-content/" + key)
        assert doc.status_code == 200
        assert not doc.json()["content"]["media"]
    finally:
        async with db_session.AsyncSessionLocal() as db:
            await db.execute(delete(WebsiteRevision).where(WebsiteRevision.key == key))
            await db.execute(delete(WebsiteDocument).where(WebsiteDocument.key == key))
            await db.commit()


@pytest.mark.asyncio
async def test_public_property_cover_and_gallery_have_independent_windows(client):
    property_id = await _seed_property(active=True, with_media=True)
    url = "/api/v1/public/properties/" + property_id
    try:
        async with db_session.AsyncSessionLocal() as db:
            prop = await db.get(Property, UUID(property_id))
            media_id = await db.scalar(
                select(PropertyMedia.id).where(PropertyMedia.property_uuid == prop.id)
            )
            prop.media_windows = {"cover": {"ends_at": datetime.now(UTC).isoformat()}}
            await db.commit()
            current = (await client.get(url)).json()
            assert not current["cover_visible"]
            assert len(current["media"]) == 1
            prop.media_windows = {
                str(media_id): {"starts_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat()}
            }
            await db.commit()
        current = (await client.get(url)).json()
        assert current["cover_visible"]
        assert current["media"] == current["media_urls"] == []
    finally:
        await _delete_properties(property_id)
