"""SLA escalation (SLA-06/07): one persistent escalation per overdue request, safe to re-run.

``UPDATE ... SET escalated_at WHERE escalated_at IS NULL RETURNING`` lets exactly one run claim a
request; the partial unique index on ESCALATED sla_events and the notification dedupe key make a
duplicate impossible even across concurrent runs.
"""

from datetime import datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ServiceRequest, SlaEvent
from app.models.enums import NotificationType, RequestStatus, SlaEventKind
from app.services.notifications import notify_once, staff_user_ids

FINISHED = (RequestStatus.CLOSED, RequestStatus.CANCELED, RequestStatus.COMPLETED)


async def escalate_overdue(db: AsyncSession, now: datetime) -> int:
    claimed = (
        await db.execute(
            update(ServiceRequest)
            .where(
                ServiceRequest.sla_due_at < now,
                ServiceRequest.escalated_at.is_(None),
                ServiceRequest.sla_final_status.is_(None),
                ServiceRequest.sla_paused_at.is_(None),
                ServiceRequest.status.not_in(FINISHED),
            )
            .values(escalated_at=now)
            .returning(
                ServiceRequest.id,
                ServiceRequest.organization_id,
                ServiceRequest.title,
                ServiceRequest.sla_due_at,
            )
        )
    ).all()
    staff: dict = {}
    for request_id, org_id, title, due_at in claimed:
        db.add(
            SlaEvent(
                organization_id=org_id,
                service_request_id=request_id,
                kind=SlaEventKind.ESCALATED,
                occurred_at=now,
                due_at=due_at,
                sla_status="OVERDUE",
                data={},
            )
        )
        if org_id not in staff:
            staff[org_id] = await staff_user_ids(db, org_id)
        for user_id in staff[org_id]:
            await notify_once(
                db,
                org_id,
                user_id,
                NotificationType.SLA_OVERDUE,
                f"SLA overdue: {title}",
                "The request passed its SLA deadline.",
                request_id,
                dedupe_key=f"sla-overdue:{request_id}:{user_id}",
            )
    await db.commit()
    return len(claimed)
