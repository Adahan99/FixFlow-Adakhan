import asyncio
import json
from typing import Annotated
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api.deps import get_current_membership
from app.models.organization import OrganizationMembership

router = APIRouter(prefix="/events", tags=["Live Updates (SSE)"])


@router.get("")
async def stream_organization_events(
    request: Request,
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
):
    """Server-Sent Events (SSE) live feed scoped to authenticated organization (API-06)."""

    async def event_generator():
        org_id = str(membership.organization_id)
        # Yield initial connection confirmation
        yield f"event: connected\ndata: {json.dumps({'organization_id': org_id, 'status': 'connected'})}\n\n"

        try:
            while True:
                # Disconnect check
                if await request.is_disconnected():
                    break
                # Keep-alive heartbeat every 15 seconds
                await asyncio.sleep(15)
                yield f": heartbeat {org_id}\n\n"
        except asyncio.CancelledError:
            pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

