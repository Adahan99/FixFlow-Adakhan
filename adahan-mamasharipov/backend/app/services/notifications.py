"""Creating notifications inside the transaction of the event that causes them (COMM-03/04).

Each notification belongs to one recipient in one organization. Rows are only *added* to the
caller's session: they commit or roll back together with the event. The database trigger
``fixflow_notify_change`` then announces them on the live channel after COMMIT (API-06).
"""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification, OrganizationMembership
from app.models.enums import NotificationType, Role

STAFF_ROLES = (Role.DISPATCHER, Role.ORG_ADMIN)


def notify(
    db: AsyncSession,
    organization_id: uuid.UUID,
    recipients: Iterable[uuid.UUID],
    kind: NotificationType,
    title: str,
    body: str,
    request_id: uuid.UUID | None,
) -> None:
    for recipient in sorted(set(recipients)):
        db.add(
            Notification(
                organization_id=organization_id,
                recipient_id=recipient,
                type=kind,
                title=title[:255],
                body=body,
                service_request_id=request_id,
            )
        )


async def notify_once(
    db: AsyncSession,
    organization_id: uuid.UUID,
    recipient: uuid.UUID,
    kind: NotificationType,
    title: str,
    body: str,
    request_id: uuid.UUID | None,
    dedupe_key: str,
) -> bool:
    """Insert unless a notification with this ``dedupe_key`` exists (unique in the database)."""
    inserted = await db.execute(
        insert(Notification)
        .values(
            id=uuid.uuid4(),
            organization_id=organization_id,
            recipient_id=recipient,
            type=kind,
            title=title[:255],
            body=body,
            service_request_id=request_id,
            dedupe_key=dedupe_key,
        )
        .on_conflict_do_nothing(constraint="uq_notifications_dedupe")
        .returning(Notification.id)
    )
    return inserted.scalar_one_or_none() is not None


async def staff_user_ids(db: AsyncSession, organization_id: uuid.UUID) -> set[uuid.UUID]:
    rows = await db.execute(
        select(OrganizationMembership.user_id).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.role.in_(STAFF_ROLES),
            OrganizationMembership.is_active,
        )
    )
    return set(rows.scalars())
