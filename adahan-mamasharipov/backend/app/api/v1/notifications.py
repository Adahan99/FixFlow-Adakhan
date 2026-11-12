import uuid
from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_membership
from app.core.database import get_db
from app.models.notification import Notification
from app.models.organization import OrganizationMembership
from app.schemas.notification import NotificationResponse

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationResponse])
async def list_notifications(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
    unread_only: bool = False,
):
    stmt = (
        select(Notification)
        .where(
            Notification.organization_id == membership.organization_id,
            Notification.user_id == membership.user_id,
        )
        .order_by(desc(Notification.created_at))
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read == False)
    res = await db.execute(stmt)
    return [NotificationResponse.model_validate(n) for n in res.scalars().all()]


@router.post("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: uuid.UUID,
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(Notification).where(
        Notification.id == notification_id,
        Notification.organization_id == membership.organization_id,
        Notification.user_id == membership.user_id,
    )
    notif = (await db.execute(stmt)).scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    notif.is_read = True
    notif.read_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(notif)
    return NotificationResponse.model_validate(notif)

