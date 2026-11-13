"""Working-hour calendar and SLA arithmetic (SLA-01, SLA-02, SLA-04, SLA-05).

All instants are UTC; working windows are defined in the organization's IANA timezone.
Default calendar (SLA-01): Monday-Friday 09:00-18:00, weekends closed, no holidays.
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError
from app.models import (
    Organization,
    OrganizationHoliday,
    OrganizationWorkingHours,
)
from app.models.enums import Priority, RequestStatus

# SLA-02: working-hour budgets by priority, in minutes.
BUDGET_MINUTES: dict[Priority, int] = {
    Priority.HIGH: 8 * 60,
    Priority.NORMAL: 24 * 60,
    Priority.LOW: 48 * 60,
}
DEFAULT_INTERVALS: dict[int, list[tuple[time, time]]] = {
    d: [(time(9, 0), time(18, 0))] for d in range(5)
}
MAX_HORIZON_DAYS = 3660


@dataclass(frozen=True)
class WorkingCalendar:
    timezone: str = "Asia/Bishkek"
    intervals: dict[int, list[tuple[time, time]]] = field(
        default_factory=lambda: {k: list(v) for k, v in DEFAULT_INTERVALS.items()}
    )
    holidays: frozenset[date] = frozenset()

    def _windows(self, start: datetime) -> Iterator[tuple[datetime, datetime]]:
        """Working windows (UTC) that end after ``start``, clipped to start, in order."""
        tz = ZoneInfo(self.timezone)
        day = start.astimezone(tz).date()
        for offset in range(MAX_HORIZON_DAYS):
            current = day + timedelta(days=offset)
            if current in self.holidays:
                continue
            for opens, closes in sorted(self.intervals.get(current.weekday(), [])):
                w_start = datetime.combine(current, opens, tzinfo=tz).astimezone(UTC)
                w_end = datetime.combine(current, closes, tzinfo=tz).astimezone(UTC)
                if w_end <= start:
                    continue
                yield max(w_start, start), w_end

    def add_working_minutes(self, start: datetime, minutes: int) -> datetime:
        """The instant at which ``minutes`` of working time have elapsed since ``start``."""
        if minutes <= 0:
            return start
        remaining = timedelta(minutes=minutes)
        for w_start, w_end in self._windows(start):
            available = w_end - w_start
            if remaining <= available:
                return w_start + remaining
            remaining -= available
        raise BusinessRuleError("The organization calendar has no working time", "NO_WORKING_TIME")

    def working_minutes_between(self, start: datetime, end: datetime) -> int:
        """Whole working minutes inside [start, end)."""
        if end <= start:
            return 0
        total = timedelta()
        for w_start, w_end in self._windows(start):
            if w_start >= end:
                break
            total += min(w_end, end) - w_start
        return int(total.total_seconds() // 60)


def business_minutes_between(start: datetime, end: datetime, org: WorkingCalendar) -> int:
    """SLA-01: working minutes in [start, end) under the organization's calendar."""
    return org.working_minutes_between(start, end)


def add_business_minutes(start: datetime, minutes: int, org: WorkingCalendar) -> datetime:
    """SLA-01: the instant ``minutes`` working minutes after ``start``."""
    return org.add_working_minutes(start, minutes)


def sla_window(
    calendar: WorkingCalendar, start: datetime, budget_minutes: int
) -> tuple[datetime, datetime]:
    """(due_at, at_risk_at): AT_RISK starts when 25% of the budget remains (SLA-04)."""
    due = calendar.add_working_minutes(start, budget_minutes)
    at_risk = calendar.add_working_minutes(start, budget_minutes - budget_minutes // 4)
    return due, at_risk


def paused_working_minutes(
    calendar: WorkingCalendar,
    events: list[tuple[str, datetime]],
    until: datetime,
) -> int:
    """Working minutes spent paused (SLA-03) before ``until``; ``events`` are (kind, at) pairs of
    PAUSED/RESUMED in any order. An open pause counts up to ``until``."""
    total = 0
    paused_since: datetime | None = None
    for kind, at in sorted(events, key=lambda e: e[1]):
        if at > until:
            break
        if kind == "PAUSED" and paused_since is None:
            paused_since = at
        elif kind == "RESUMED" and paused_since is not None:
            total += calendar.working_minutes_between(paused_since, at)
            paused_since = None
    if paused_since is not None:
        total += calendar.working_minutes_between(paused_since, until)
    return total


def recalculated_window(
    calendar: WorkingCalendar,
    created_at: datetime,
    now: datetime,
    new_budget_minutes: int,
    paused_minutes: int = 0,
) -> tuple[datetime, datetime]:
    """SLA-05: remaining = new budget - working time already used; counted forward from now.

    Working time spent while the clock was paused (SLA-03) is not "used"."""
    used = max(0, calendar.working_minutes_between(created_at, now) - paused_minutes)
    remaining = max(0, new_budget_minutes - used)
    due = calendar.add_working_minutes(now, remaining)
    at_risk = calendar.add_working_minutes(now, max(0, remaining - new_budget_minutes // 4))
    return due, at_risk


def sla_status(
    *,
    now: datetime,
    status: RequestStatus,
    due_at: datetime | None,
    at_risk_at: datetime | None,
    final_status: str | None,
    paused_at: datetime | None = None,
) -> str | None:
    """SLA-04 status: ON_TRACK / AT_RISK (<= 25% left) / OVERDUE (< 0 left) while running,
    PAUSED while an estimate awaits approval (SLA-03), and the frozen result MET / BREACHED
    once the work is completed (SLA-05). Canceled requests have no SLA."""
    if final_status:
        return final_status
    if status == RequestStatus.CANCELED or due_at is None:
        return None
    if paused_at is not None:
        return "PAUSED"
    if now > due_at:
        return "OVERDUE"
    if at_risk_at is not None and now >= at_risk_at:
        return "AT_RISK"
    return "ON_TRACK"


def completion_result(completed_at: datetime, due_at: datetime | None) -> str | None:
    """Frozen SLA result at completion: MET when finished by the due instant."""
    if due_at is None:
        return None
    return "MET" if completed_at <= due_at else "BREACHED"


def remaining_minutes(
    calendar: WorkingCalendar, now: datetime, due_at: datetime | None
) -> int | None:
    """Signed remaining working minutes (negative = overdue by that much working time)."""
    if due_at is None:
        return None
    if now <= due_at:
        return calendar.working_minutes_between(now, due_at)
    return -calendar.working_minutes_between(due_at, now)


async def load_calendar(db: AsyncSession, organization_id: uuid.UUID) -> WorkingCalendar:
    tz = (
        await db.execute(select(Organization.timezone).where(Organization.id == organization_id))
    ).scalar_one()
    rows = (
        await db.execute(
            select(OrganizationWorkingHours).where(
                OrganizationWorkingHours.organization_id == organization_id
            )
        )
    ).scalars()
    intervals: dict[int, list[tuple[time, time]]] = {}
    for row in rows:
        intervals.setdefault(row.weekday, []).append((row.open_time, row.close_time))
    holidays = frozenset(
        (
            await db.execute(
                select(OrganizationHoliday.holiday_date).where(
                    OrganizationHoliday.organization_id == organization_id
                )
            )
        ).scalars()
    )
    if not intervals:  # nothing configured -> SLA-01 default
        return WorkingCalendar(timezone=tz, holidays=holidays)
    return WorkingCalendar(timezone=tz, intervals=intervals, holidays=holidays)
