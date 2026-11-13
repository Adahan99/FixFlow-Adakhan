"""Server-Sent Events: live changes of the active organization (API-06).

Authenticated like every endpoint (``Authorization`` + ``X-Organization-Id``), so browsers use a
fetch-based SSE reader rather than ``EventSource`` (which cannot send headers). After a
reconnect the client must re-read state through the REST API; events carry ids only.
"""

import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.api.deps import Org
from app.core.database import AsyncSessionLocal
from app.services.live import Viewer, allowed, hub, public_payload, still_authorized

router = APIRouter(tags=["Live"])
HEARTBEAT_SECONDS = 15.0


@router.get("/stream")
async def stream(request: Request, ctx: Org):
    viewer = Viewer(
        organization_id=ctx.organization_id,
        user_id=ctx.user_id,
        role=ctx.role,
        session_id=ctx.session.id,
    )
    queue = await hub.subscribe()

    async def events():
        try:
            yield "event: ready\ndata: {}\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), HEARTBEAT_SECONDS)
                except TimeoutError:
                    async with AsyncSessionLocal() as db:
                        if not await still_authorized(db, viewer):
                            yield "event: unauthorized\ndata: {}\n\n"
                            return
                    yield ": ping\n\n"
                    continue
                async with AsyncSessionLocal() as db:
                    if not await allowed(db, viewer, event):
                        continue
                yield f"event: change\ndata: {json.dumps(public_payload(event))}\n\n"
        finally:
            hub.unsubscribe(queue)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
