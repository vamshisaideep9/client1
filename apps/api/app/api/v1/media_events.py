"""Anonymous clock and invalidation signals. No placement data enters this stream."""

import asyncio
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from redis.exceptions import RedisError
from starlette.responses import StreamingResponse

from app.jobs.media_clock import CHANNEL

router = APIRouter()


class PublicationEvents:
    """One Redis subscription per API worker, independent of browser count."""

    def __init__(self):
        self.changed = asyncio.Event()

    def signal(self):
        previous, self.changed = self.changed, asyncio.Event()
        previous.set()

    async def listen(self, redis):
        while True:
            try:
                async with redis.pubsub() as subscription:
                    await subscription.subscribe(CHANNEL)
                    async for message in subscription.listen():
                        if message["type"] in {"subscribe", "message"}:
                            self.signal()
            except (OSError, RedisError):
                await asyncio.sleep(1)


@router.get("/media-events", response_class=StreamingResponse)
async def media_events(request: Request):
    events = request.app.state.publication_events

    async def stream():
        while True:
            changed = events.changed
            yield f"data: {datetime.now(UTC).isoformat()}\n\n"
            while not changed.is_set():
                try:
                    await asyncio.wait_for(changed.wait(), timeout=20)
                except TimeoutError:
                    yield ": heartbeat\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
    )
