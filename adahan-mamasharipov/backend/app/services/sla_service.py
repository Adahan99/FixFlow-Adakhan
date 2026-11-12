import uuid
from datetime import datetime, time, timedelta, timezone
import zoneinfo
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.notification import Notification, NotificationTypeEnum
from app.models.organization import Organization
from app.models.request import RequestPriorityEnum, RequestStatusEnum, SLAStatusEnum, ServiceRequest

BUDGET_HOURS: dict[RequestPriorityEnum, int] = {
    RequestPriorityEnum.HIGH: 8,
    RequestPriorityEnum.NORMAL: 24,
    RequestPriorityEnum.LOW: 48,
}


def calculate_working_deadline(
    start_utc: datetime,
    budget_working_hours: int,
    tz_str: str = "Asia/Bishkek",
    holidays: list[str] | None = None,
) -> datetime:
    """Calculates SLA deadline taking into account working hours (Mon-Fri 9-18) and holidays."""
    tz = zoneinfo.ZoneInfo(tz_str)
    cur = start_utc.astimezone(tz)
    holidays_set = set(holidays or [])

    remaining_minutes = budget_working_hours * 60

    while remaining_minutes > 0:
        # Check if day is weekend or holiday
        date_str = cur.strftime("%Y-%m-%d")
        if cur.weekday() >= 5 or date_str in holidays_set:
            # Skip to start of next working day 09:00
            cur = (cur + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
            continue

        work_start = cur.replace(hour=9, minute=0, second=0, microsecond=0)
        work_end = cur.replace(hour=18, minute=0, second=0, microsecond=0)

        if cur < work_start:
            cur = work_start

        if cur >= work_end:
            cur = (cur + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
            continue

        available_today_mins = int((work_end - cur).total_seconds() / 60)
        if remaining_minutes <= available_today_mins:
            cur = cur + timedelta(minutes=remaining_minutes)
            remaining_minutes = 0
        else:
            remaining_minutes -= available_today_mins
            cur = (cur + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)

    return cur.astimezone(timezone.utc)


async def check_and_escalate_sla(session: AsyncSession, organization_id: uuid.UUID) -> list[ServiceRequest]:
    """Finds overdue requests and triggers a single escalation notification (SLA-06, SLA-07)."""
    now = datetime.now(timezone.utc)
    stmt = select(ServiceRequest).where(
        ServiceRequest.organization_id == organization_id,
        ServiceRequest.status.not_in([RequestStatusEnum.COMPLETED, RequestStatusEnum.CLOSED, RequestStatusEnum.CANCELED]),
        ServiceRequest.sla_deadline < now,
        ServiceRequest.escalated_at.is_(None),
    )
    res = await session.execute(stmt)
    overdue_requests = list(res.scalars().all())

    for req in overdue_requests:
        req.sla_status = SLAStatusEnum.OVERDUE
        req.escalated_at = now

        # Create single escalation notification
        notif = Notification(
            id=uuid.uuid4(),
            organization_id=req.organization_id,
            user_id=req.customer_id,  # Or dispatcher/admin in organization
            title=f"SLA Escalation: Request #{str(req.id)[:8]} is OVERDUE",
            message=f"Request '{req.title}' exceeded its SLA resolution deadline.",
            notification_type=NotificationTypeEnum.SLA_BREACH,
            service_request_id=req.id,
        )
        session.add(notif)

    await session.commit()
    return overdue_requests

