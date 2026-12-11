"""Team banner privileges, feed function hardening, window edges and media clock.

Requires PostgreSQL with migrations applied (and Redis for the harness).
"""

from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.core.deps import _set_rls_context
from app.db import session as database
from app.jobs.media_clock import BOUNDARY
from app.models.profile import StaffRole
from app.models.team_banner import TeamBanner, TeamBannerMedia
from app.tests.contest_support import main_admin_identity, seed_staff

TABLES = ("team_banners", "team_banner_media")
FEED = "team_banner_feed(timestamptz)"


@pytest.fixture(autouse=True)
async def _clean():
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(delete(TeamBanner))
        await db.execute(delete(TeamBannerMedia))
    yield
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(delete(TeamBanner))


@pytest.mark.asyncio
async def test_api_user_has_no_table_privileges():
    async with database.AsyncSessionLocal() as db:
        for table in TABLES:
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES"):
                allowed = await db.scalar(
                    text("SELECT has_table_privilege('api_user', :t, :p)"),
                    {"t": table, "p": privilege},
                )
                assert allowed is False, (table, privilege)
            rls = await db.scalar(
                text("SELECT relrowsecurity FROM pg_class WHERE oid = CAST(:t AS regclass)"),
                {"t": table},
            )
            assert rls is True
            policies = await db.scalar(
                text("SELECT count(*) FROM pg_policies WHERE tablename = :t"), {"t": table}
            )
            assert policies == 0


@pytest.mark.asyncio
async def test_api_user_session_cannot_read_or_write_tables():
    user, profile = await main_admin_identity()
    for statement in (
        "SELECT * FROM team_banners",
        "SELECT * FROM team_banner_media",
        "DELETE FROM team_banners",
    ):
        async with database.AsyncSessionLocal() as db:
            await _set_rls_context(
                db,
                user_uuid=str(user.id),
                role="admin",
                business_line="",
                client_profile_uuid="",
                agent_profile_uuid="",
                staff_profile_uuid=str(profile.id),
                platform_scope="true",
            )
            with pytest.raises((ProgrammingError, DBAPIError)) as caught:
                await db.execute(text(statement))
            assert "permission denied" in str(caught.value)


@pytest.mark.asyncio
async def test_feed_function_hardening():
    async with database.AsyncSessionLocal() as db:
        row = (
            await db.execute(
                text(
                    "SELECT p.prosecdef, p.proconfig, p.provolatile::text AS provolatile, "
                    "pg_get_userbyid(p.proowner) AS owner, "
                    "has_function_privilege('api_user', p.oid, 'EXECUTE') AS api, "
                    "ARRAY(SELECT CASE WHEN a.grantee = 0 THEN 'PUBLIC' "
                    "      ELSE pg_get_userbyid(a.grantee) END "
                    "      FROM aclexplode(p.proacl) AS a ORDER BY 1) AS grantees "
                    "FROM pg_proc p WHERE p.oid = CAST(:f AS regprocedure)"
                ),
                {"f": FEED},
            )
        ).one()
    assert row.prosecdef is True
    assert row.proconfig == ["search_path=pg_catalog, public, pg_temp"]
    assert row.provolatile == "s"
    assert row.api is True
    # EXECUTE is revoked from PUBLIC: only the owner and api_user hold it.
    assert set(row.grantees) == {row.owner, "api_user"}


async def _seed_banner(**values) -> TeamBanner:
    user, profile = await main_admin_identity()
    now = datetime.now(UTC)
    banner = TeamBanner(
        id=uuid.uuid4(),
        creator_staff_uuid=profile.id,
        creator_user_uuid=user.id,
        creator_kind="main_admin",
        title=f"Clock {uuid.uuid4().hex[:6]}",
        youtube_video_id="dQw4w9WgXcQ",
        status="approved",
        decided_at=now,
        version=1,
        **values,
    )
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(banner)
    return banner


async def _feed_at(viewer_user, viewer_profile, role: str, when: datetime) -> set[uuid.UUID]:
    async with database.AsyncSessionLocal() as db:
        await _set_rls_context(
            db,
            user_uuid=str(viewer_user.id),
            role=role,
            business_line="loans" if role == "telecaller" else "",
            client_profile_uuid="",
            agent_profile_uuid="",
            staff_profile_uuid=str(viewer_profile.id),
            platform_scope="line",
        )
        rows = await db.execute(text("SELECT id FROM team_banner_feed(:now)"), {"now": when})
        return {row[0] for row in rows}


@pytest.mark.asyncio
async def test_window_start_inclusive_end_exclusive_and_bounded_time():
    viewer_user, viewer = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    now = datetime.now(UTC).replace(microsecond=0)
    starts, ends = now + timedelta(seconds=60), now + timedelta(seconds=120)
    banner = await _seed_banner(starts_at=starts, ends_at=ends)
    tick = timedelta(microseconds=1)
    assert banner.id not in await _feed_at(viewer_user, viewer, "telecaller", starts - tick)
    assert banner.id in await _feed_at(viewer_user, viewer, "telecaller", starts)
    assert banner.id in await _feed_at(viewer_user, viewer, "telecaller", ends - tick)
    assert banner.id not in await _feed_at(viewer_user, viewer, "telecaller", ends)
    # A session claiming another role, or a mismatched profile, gets nothing.
    assert await _feed_at(viewer_user, viewer, "employee", starts) == set()
    other_user, _ = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    assert await _feed_at(other_user, viewer, "telecaller", starts) == set()
    # The caller cannot look far into the future or past.
    with pytest.raises(DBAPIError) as caught:
        await _feed_at(viewer_user, viewer, "telecaller", now + timedelta(days=1))
    assert "within five minutes" in str(caught.value)


@pytest.mark.asyncio
async def test_feed_is_bounded_to_ten_newest():
    viewer_user, viewer = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    now = datetime.now(UTC)
    banners = [
        await _seed_banner(
            starts_at=now - timedelta(minutes=30 - index), ends_at=now + timedelta(days=1)
        )
        for index in range(12)
    ]
    seen = await _feed_at(viewer_user, viewer, "telecaller", now)
    assert seen == {banner.id for banner in banners[2:]}


async def _clock_version() -> int:
    async with database.AsyncSessionLocal() as db:
        return await db.scalar(text("SELECT version FROM media_publication_clock"))


@pytest.mark.asyncio
async def test_media_clock_sees_team_banner_writes_and_boundaries():
    before = await _clock_version()
    # A far-future window no other fixture uses, so it is the next boundary.
    base = datetime(2390, 1, 1, tzinfo=UTC) + timedelta(seconds=random.randint(0, 10**8))
    approved = await _seed_banner(starts_at=base, ends_at=base + timedelta(hours=1))
    assert await _clock_version() > before
    async with database.AsyncSessionLocal() as db:
        since = base - timedelta(microseconds=1)
        assert await db.scalar(BOUNDARY, {"since": since}) == base
        assert await db.scalar(BOUNDARY, {"since": base}) == base + timedelta(hours=1)

    # Pending and withdrawn banners do not wake the clock at their boundaries.
    after_insert = await _clock_version()
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            text(
                "UPDATE team_banners SET status='withdrawn', withdrawn_at=now(), "
                "version=version+1 WHERE id=:id"
            ),
            {"id": approved.id},
        )
    assert await _clock_version() > after_insert
    async with database.AsyncSessionLocal() as db:
        nearest = await db.scalar(BOUNDARY, {"since": base - timedelta(microseconds=1)})
        assert nearest != base
    after_update = await _clock_version()
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(delete(TeamBanner).where(TeamBanner.id == approved.id))
    assert await _clock_version() > after_update
