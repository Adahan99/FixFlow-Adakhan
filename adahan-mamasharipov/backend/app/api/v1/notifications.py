"""Per-recipient notifications: list, unread count, mark read (COMM-03, COMM-04)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import and_, func, select, update

from app.api.deps import DB, Org, OrgContext
from app.core.exceptions import NotFoundError
from app.models import Notification
from app.models.enums import NotificationType
from app.schemas.common import ORMModel, Page, Pagination

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class NotificationOut(ORMModel):
    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    service_request_id: uuid.UUID | None
    read_at: datetime | None
    created_at: datetime


class Counter(BaseModel):
    count: int


def _mine(ctx: OrgContext):
    # Only the caller's own rows in the active organization, even for admins (COMM-04).
    return and_(
        Notification.organization_id == ctx.organization_id,
        Notification.recipient_id == ctx.user_id,
    )


@router.get("", response_model=Page[NotificationOut])
async def list_notifications(ctx: Org, db: DB, pg: Pagination, unread_only: bool = False):
    cond = _mine(ctx)
    if unread_only:
        cond = and_(cond, Notification.read_at.is_(None))
    total = (await db.execute(select(func.count()).where(cond))).scalar_one()
    rows = (
        await db.execute(
            select(Notification)
            .where(cond)
            .order_by(Notification.created_at.desc(), Notification.id)
            .offset(pg.offset)
            .limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[NotificationOut.model_validate(n) for n in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.get("/unread-count", response_model=Counter)
async def unread_count(ctx: Org, db: DB):
    cond = and_(_mine(ctx), Notification.read_at.is_(None))
    return Counter(count=(await db.execute(select(func.count()).where(cond))).scalar_one())


@router.post("/read-all", response_model=Counter)
async def mark_all_read(ctx: Org, db: DB):
    result = await db.execute(
        update(Notification)
        .where(_mine(ctx), Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()
    return Counter(count=getattr(result, "rowcount", 0) or 0)


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: uuid.UUID, ctx: Org, db: DB):
    """Idempotent: an already read notification keeps its first read time."""
    await db.execute(
        update(Notification)
        .where(_mine(ctx), Notification.id == notification_id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    row = (
        await db.execute(
            select(Notification)
            .where(_mine(ctx), Notification.id == notification_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Notification")
    await db.commit()
    return NotificationOut.model_validate(row)
