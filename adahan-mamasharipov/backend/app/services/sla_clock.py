"""Pausing and resuming the SLA clock while an estimate awaits approval (SLA-03).

``service_requests.sla_paused_at`` marks a running pause. The due/at-risk instants keep their
pre-pause values while paused; on resume the remaining *working* time measured at the pause
instant is counted forward from the resume instant. Every pause/resume is also stored as an
``SlaEvent`` so later recalculations (priority change, SLA-05) can exclude paused time.

All functions run inside the caller's transaction and expect the request row to be locked
(``SELECT ... FOR UPDATE``) by the caller.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ServiceRequest, SlaEvent
from app.models.enums import SlaEventKind
from app.services.sla_calendar import (
    WorkingCalendar,
    load_calendar,
    paused_working_minutes,
    sla_status,
)


def event(
    request: ServiceRequest,
    kind: SlaEventKind,
    at: datetime,
    data: dict,
    status: str | None = None,
) -> SlaEvent:
    """An ``SlaEvent`` with a snapshot of the request's due instant and SLA status *after* the
    change it records (SLA-02, SLA-04). Callers add it in the transaction of the trigger."""
    if status is None:
        status = sla_status(
            now=at,
            status=request.status,
            due_at=request.sla_due_at,
            at_risk_at=request.sla_at_risk_at,
            final_status=request.sla_final_status,
            paused_at=request.sla_paused_at,
        )
    return SlaEvent(
        organization_id=request.organization_id,
        service_request_id=request.id,
        kind=kind,
        occurred_at=at,
        due_at=request.sla_due_at,
        sla_status=status,
        data=data,
    )


def _clock_running(request: ServiceRequest) -> bool:
    return request.sla_final_status is None and request.sla_due_at is not None


def pause(db: AsyncSession, request: ServiceRequest, now: datetime, reason: str) -> bool:
    """Freeze the clock. Returns False when it is already paused or no longer running."""
    if request.sla_paused_at is not None or not _clock_running(request):
        return False
    request.sla_paused_at = now
    db.add(event(request, SlaEventKind.PAUSED, now, {"reason": reason}))
    return True


def _shift(calendar: WorkingCalendar, paused_at: datetime, target: datetime, now: datetime):
    if target <= paused_at:  # already passed when the pause began: stays in the past
        return target
    return calendar.add_working_minutes(now, calendar.working_minutes_between(paused_at, target))


async def resume(db: AsyncSession, request: ServiceRequest, now: datetime, reason: str) -> bool:
    """Restart the clock with the remaining working time it had when paused."""
    paused_at = request.sla_paused_at
    if paused_at is None:
        return False
    request.sla_paused_at = None
    if _clock_running(request):
        calendar = await load_calendar(db, request.organization_id)
        assert request.sla_due_at is not None
        request.sla_due_at = _shift(calendar, paused_at, request.sla_due_at, now)
        if request.sla_at_risk_at is not None:
            request.sla_at_risk_at = _shift(calendar, paused_at, request.sla_at_risk_at, now)
    db.add(event(request, SlaEventKind.RESUMED, now, {"reason": reason}))
    return True


async def paused_minutes(
    db: AsyncSession, calendar: WorkingCalendar, request: ServiceRequest, until: datetime
) -> int:
    rows = await db.execute(
        select(SlaEvent.kind, SlaEvent.occurred_at).where(
            SlaEvent.organization_id == request.organization_id,
            SlaEvent.service_request_id == request.id,
            SlaEvent.kind.in_((SlaEventKind.PAUSED, SlaEventKind.RESUMED)),
        )
    )
    return paused_working_minutes(calendar, [(k.value, at) for k, at in rows.all()], until)
