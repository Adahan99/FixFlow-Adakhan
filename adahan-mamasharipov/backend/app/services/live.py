"""Live events over PostgreSQL LISTEN/NOTIFY (API-06).

Database triggers (migration 0003) call ``pg_notify('fixflow_events', ...)`` inside the writing
transaction, so an event exists only after COMMIT and reaches every API worker. Each worker
process keeps ONE listening connection and fans events out to its connected SSE clients; every
event is then filtered per client against the database (organization, recipient, request
visibility, note visibility). Payloads carry ids only: clients re-read state through the REST
API, also after reconnecting.
"""

import asyncio
import contextlib
import json
import logging
import uuid
from dataclasses import dataclass
from typing import Any

import asyncpg
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import AuthSession, EvidenceFile, OrganizationMembership, User
from app.models.enums import EstimateStatus, NoteVisibility, Role
from app.services.notes import visible_files_stmt
from app.services.visibility import get_visible_request

CHANNEL = "fixflow_events"
logger = logging.getLogger("fixflow.live")


@dataclass(frozen=True)
class Viewer:
    """The parts of an OrgContext needed for filtering (works with the visibility helpers)."""

    organization_id: uuid.UUID
    user_id: uuid.UUID
    role: Role
    session_id: uuid.UUID


def _dsn() -> str:
    return settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://", 1)


class LiveHub:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()
        self._task: asyncio.Task | None = None

    async def subscribe(self) -> asyncio.Queue:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._listen())
        queue: asyncio.Queue = asyncio.Queue(maxsize=256)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def _dispatch(self, _conn: Any, _pid: int, _channel: str, payload: str) -> None:
        try:
            event = json.loads(payload)
        except ValueError:
            return
        for queue in list(self._subscribers):
            with contextlib.suppress(asyncio.QueueFull):  # a slow client resyncs on reconnect
                queue.put_nowait(event)

    async def _listen(self) -> None:
        while True:
            conn = None
            try:
                conn = await asyncpg.connect(_dsn())
                await conn.add_listener(CHANNEL, self._dispatch)
                while not conn.is_closed():
                    await asyncio.sleep(2)
            except asyncio.CancelledError:
                raise
            except Exception:  # database restart: reconnect, clients re-read state themselves
                logger.warning("live listener disconnected, retrying")
                await asyncio.sleep(1)
            finally:
                if conn is not None and not conn.is_closed():
                    await conn.close()


hub = LiveHub()


async def still_authorized(db: AsyncSession, viewer: Viewer) -> bool:
    """Revoked session, disabled user or removed membership ends the stream."""
    row = (
        await db.execute(
            select(OrganizationMembership.id)
            .join(User, User.id == OrganizationMembership.user_id)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(
                AuthSession.id == viewer.session_id,
                AuthSession.revoked_at.is_(None),
                User.is_active,
                OrganizationMembership.user_id == viewer.user_id,
                OrganizationMembership.organization_id == viewer.organization_id,
                OrganizationMembership.is_active,
            )
        )
    ).first()
    return row is not None


async def allowed(db: AsyncSession, viewer: Viewer, event: dict[str, Any]) -> bool:
    if event.get("org") != str(viewer.organization_id):
        return False
    entity = event.get("entity")
    if entity == "notifications":  # COMM-04: only the recipient
        return event.get("recipient_id") == str(viewer.user_id)
    request_id = event.get("request_id")
    if not request_id:
        return False
    if await get_visible_request(db, viewer, uuid.UUID(request_id)) is None:
        return False
    if viewer.role in (Role.CUSTOMER, Role.TECHNICIAN) and entity == "estimates":
        return event.get("status") != EstimateStatus.DRAFT.value
    if viewer.role == Role.CUSTOMER:
        if entity == "work_notes":
            return event.get("visibility") == NoteVisibility.PUBLIC.value
        if entity == "evidence_files":
            found = await db.execute(
                visible_files_stmt(viewer, None).where(EvidenceFile.id == uuid.UUID(event["id"]))
            )
            return found.first() is not None
    return True


def public_payload(event: dict[str, Any]) -> dict[str, Any]:
    return {k: event.get(k) for k in ("entity", "op", "id", "request_id")}
