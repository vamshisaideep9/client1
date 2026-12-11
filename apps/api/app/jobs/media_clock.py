"""Wake at a placement boundary or committed editorial change."""

import asyncio
import logging

from redis.asyncio import Redis
from sqlalchemy import text

import app.db.session as db_session
from app.core.config import settings
from app.jobs.cms_activation import cms_activation

CHANNEL = "publication:changed"
logger = logging.getLogger("scheduler")

BOUNDARY = text("""
    SELECT min(t) FROM (
        SELECT unnest(ARRAY[starts_at, ends_at]) t FROM banners
          WHERE status IN ('approved','live') AND removed_at IS NULL
        UNION ALL SELECT unnest(ARRAY[starts_at, ends_at]) FROM offers
          WHERE status IN ('scheduled','active') AND removed_at IS NULL
        UNION ALL SELECT unnest(ARRAY[(w->>'starts_at')::timestamptz,(w->>'ends_at')::timestamptz])
          FROM properties p, jsonb_each(p.media_windows) AS placements(k,w) WHERE p.active
        UNION ALL SELECT unnest(ARRAY[(w->>'starts_at')::timestamptz,(w->>'ends_at')::timestamptz])
          FROM website_documents d JOIN website_revisions r
          ON r.key=d.key AND r.revision=d.published_revision,
          jsonb_array_elements(r.content->'media') AS placements(w)
        UNION ALL SELECT unnest(ARRAY[starts_at, ends_at]) FROM team_banners
          WHERE status = 'approved'
    ) bounds WHERE t > :since
""")


async def run_media_clock() -> None:
    revision = None
    deadline = None
    async with Redis.from_url(settings.REDIS_URL, socket_timeout=2) as redis:
        while True:
            try:
                started = asyncio.get_running_loop().time()
                async with db_session.AsyncSessionLocal() as session:
                    current, now = (
                        await session.execute(
                            text("SELECT version, clock_timestamp() FROM media_publication_clock")
                        )
                    ).one()
                if current != revision or (deadline is not None and now >= deadline):
                    await cms_activation()
                    async with db_session.AsyncSessionLocal() as session:
                        deadline = await session.scalar(BOUNDARY, {"since": now})
                    await redis.publish(CHANNEL, "changed")
                    revision = current
                # Notice committed edits within 250 ms and wake at known boundaries.
                delay = 0.25 if deadline is None else min(0.25, (deadline - now).total_seconds())
                await asyncio.sleep(max(0, started + delay - asyncio.get_running_loop().time()))
            except Exception:
                logger.exception("media_clock.retry")
                await asyncio.sleep(1)
