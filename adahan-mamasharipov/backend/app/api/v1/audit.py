from typing import Annotated
from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.audit import AuditEvent
from app.models.organization import OrganizationMembership, RoleEnum

router = APIRouter(prefix="/audit", tags=["Audit Log"])


@router.get("")
async def list_audit_events(
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = 50,
):
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.organization_id == membership.organization_id)
        .order_by(desc(AuditEvent.timestamp))
        .limit(limit)
    )
    res = await db.execute(stmt)
    events = res.scalars().all()
    return [
        {
            "id": e.id,
            "action": e.action,
            "target_type": e.target_type,
            "target_id": e.target_id,
            "user_id": e.user_id,
            "changes_before": e.changes_before,
            "changes_after": e.changes_after,
            "ip_address": e.ip_address,
            "timestamp": e.timestamp,
        }
        for e in events
    ]

