"""Operational reports computed from the database (REPORT-01..05).

Periods are local calendar dates of the organization's IANA timezone: ``[date_from 00:00,
date_to + 1 day 00:00)`` converted to UTC. Filters:

* ``category_id`` - the request's category;
* ``technician_id`` - requests with a non-declined, non-canceled assignment of that technician
  (material usage: the technician who used the material).

Utilization (REPORT-03) = scheduled minutes / available minutes per active technician:

* available = the technician's weekly availability intervals laid over every local date of the
  period, minus approved time off;
* scheduled = the part of each SCHEDULED/ACCEPTED/IN_PROGRESS/BLOCKED/COMPLETED visit that
  falls inside the period;
* the total row is sum(scheduled) / sum(available); an empty denominator gives 0%.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, exists, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError
from app.models import (
    Assignment,
    Estimate,
    MaterialUsage,
    Organization,
    OrganizationMembership,
    RequestStatusHistory,
    ServiceCategory,
    ServiceRequest,
    TechnicianAvailability,
    TechnicianProfile,
    TechnicianTimeOff,
    User,
)
from app.models.base import CURRENCY
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    AssignmentStatus,
    EstimateStatus,
    Priority,
    RequestStatus,
    Role,
)
from app.schemas.reports import (
    DailyPoint,
    DailyReport,
    DistributionBucket,
    DistributionReport,
    FinancialsReport,
    Period,
    SummaryReport,
    UtilizationReport,
    UtilizationRow,
)
from app.services.escalation import FINISHED
from app.services.scheduling import availability_windows

MAX_PERIOD_DAYS = 366
DEFAULT_PERIOD_DAYS = 30
UPCOMING_VISITS_HORIZON = timedelta(days=7)
# Visits that count as work done or planned (declined/canceled ones never happened).
WORKING_ASSIGNMENT_STATUSES = (*ACTIVE_ASSIGNMENT_STATUSES, AssignmentStatus.COMPLETED)
UTILIZATION_METHOD = (
    "scheduled = minutes of SCHEDULED/ACCEPTED/IN_PROGRESS/BLOCKED/COMPLETED visits inside the "
    "period; available = weekly availability over each local date of the period minus time "
    "off; percent = scheduled / available * 100 (0 when nothing is available); active "
    "technicians only"
)


@dataclass(frozen=True)
class Scope:
    organization_id: uuid.UUID
    tz: str
    date_from: date
    date_to: date
    category_id: uuid.UUID | None = None
    technician_id: uuid.UUID | None = None

    @property
    def start(self) -> datetime:
        return datetime.combine(self.date_from, time(), tzinfo=ZoneInfo(self.tz)).astimezone(UTC)

    @property
    def end(self) -> datetime:
        next_day = self.date_to + timedelta(days=1)
        return datetime.combine(next_day, time(), tzinfo=ZoneInfo(self.tz)).astimezone(UTC)

    @property
    def period(self) -> Period:
        return Period(date_from=self.date_from, date_to=self.date_to, timezone=self.tz)

    def local_date(self, column) -> ColumnElement:
        """SQL: the local calendar date of a timestamptz column."""
        return func.date(func.timezone(self.tz, column))


async def make_scope(
    db: AsyncSession,
    organization_id: uuid.UUID,
    date_from: date | None,
    date_to: date | None,
    category_id: uuid.UUID | None = None,
    technician_id: uuid.UUID | None = None,
    default_days: int = DEFAULT_PERIOD_DAYS,
) -> Scope:
    tz = (
        await db.execute(select(Organization.timezone).where(Organization.id == organization_id))
    ).scalar_one()
    today = datetime.now(UTC).astimezone(ZoneInfo(tz)).date()
    end = date_to or today
    start = date_from or end - timedelta(days=default_days - 1)
    if start > end:
        raise BusinessRuleError("date_from must not be after date_to", "INVALID_PERIOD")
    if (end - start).days + 1 > MAX_PERIOD_DAYS:
        raise BusinessRuleError(
            f"A report period is limited to {MAX_PERIOD_DAYS} days", "INVALID_PERIOD"
        )
    return Scope(organization_id, tz, start, end, category_id, technician_id)


def _has_technician(technician_id: uuid.UUID) -> ColumnElement[bool]:
    return exists().where(
        Assignment.organization_id == ServiceRequest.organization_id,
        Assignment.service_request_id == ServiceRequest.id,
        Assignment.technician_profile_id == technician_id,
        Assignment.status.in_(WORKING_ASSIGNMENT_STATUSES),
    )


def request_filters(scope: Scope) -> list[ColumnElement[bool]]:
    """Organization isolation plus the category/technician filters on ``ServiceRequest``."""
    conditions: list[ColumnElement[bool]] = [
        ServiceRequest.organization_id == scope.organization_id
    ]
    if scope.category_id is not None:
        conditions.append(ServiceRequest.category_id == scope.category_id)
    if scope.technician_id is not None:
        conditions.append(_has_technician(scope.technician_id))
    return conditions


def _created_in(scope: Scope) -> list[ColumnElement[bool]]:
    return [ServiceRequest.created_at >= scope.start, ServiceRequest.created_at < scope.end]


def _completions_stmt(scope: Scope):
    return (
        select(RequestStatusHistory.created_at)
        .join(
            ServiceRequest,
            and_(
                ServiceRequest.id == RequestStatusHistory.service_request_id,
                ServiceRequest.organization_id == RequestStatusHistory.organization_id,
            ),
        )
        .where(
            RequestStatusHistory.organization_id == scope.organization_id,
            RequestStatusHistory.to_status == RequestStatus.COMPLETED,
            RequestStatusHistory.created_at >= scope.start,
            RequestStatusHistory.created_at < scope.end,
            *request_filters(scope),
        )
    )


async def summary(db: AsyncSession, scope: Scope) -> SummaryReport:
    by_status = {s.value: 0 for s in RequestStatus}
    for status, count in await db.execute(
        select(ServiceRequest.status, func.count())
        .where(*request_filters(scope), *_created_in(scope))
        .group_by(ServiceRequest.status)
    ):
        by_status[status.value] = count

    open_now = (
        await db.execute(
            select(func.count()).where(
                *request_filters(scope), ServiceRequest.status.not_in(FINISHED)
            )
        )
    ).scalar_one()
    # Same rule as the overdue queue and escalation (SLA-06): running and past due.
    overdue_now = (
        await db.execute(
            select(func.count()).where(
                *request_filters(scope),
                ServiceRequest.status.not_in(FINISHED),
                ServiceRequest.sla_final_status.is_(None),
                ServiceRequest.sla_paused_at.is_(None),
                ServiceRequest.sla_due_at < func.now(),
            )
        )
    ).scalar_one()

    now = datetime.now(UTC)
    visits = (
        select(func.count())
        .select_from(Assignment)
        .join(
            ServiceRequest,
            and_(
                ServiceRequest.id == Assignment.service_request_id,
                ServiceRequest.organization_id == Assignment.organization_id,
            ),
        )
        .where(
            Assignment.organization_id == scope.organization_id,
            Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
            Assignment.start_at >= now,
            Assignment.start_at < now + UPCOMING_VISITS_HORIZON,
        )
    )
    if scope.category_id is not None:
        visits = visits.where(ServiceRequest.category_id == scope.category_id)
    if scope.technician_id is not None:
        visits = visits.where(Assignment.technician_profile_id == scope.technician_id)
    upcoming = (await db.execute(visits)).scalar_one()

    completions = (
        await db.execute(select(func.count()).select_from(_completions_stmt(scope).subquery()))
    ).scalar_one()
    return SummaryReport(
        period=scope.period,
        created=sum(by_status.values()),
        by_status=by_status,
        open_now=open_now,
        overdue_now=overdue_now,
        upcoming_visits=upcoming,
        completions=completions,
    )


async def daily(db: AsyncSession, scope: Scope) -> DailyReport:
    created: dict[date, int] = {}
    day = scope.local_date(ServiceRequest.created_at)
    for d, count in await db.execute(
        select(day, func.count()).where(*request_filters(scope), *_created_in(scope)).group_by(day)
    ):
        created[d] = count
    completed: dict[date, int] = {}
    sub = _completions_stmt(scope).subquery()
    c_day = scope.local_date(sub.c.created_at)
    for d, count in await db.execute(select(c_day, func.count()).group_by(c_day)):
        completed[d] = count
    points = []
    current = scope.date_from
    while current <= scope.date_to:  # zero-filled: every date of the period is present
        points.append(
            DailyPoint(
                date=current, created=created.get(current, 0), completed=completed.get(current, 0)
            )
        )
        current += timedelta(days=1)
    return DailyReport(period=scope.period, days=points)


async def distribution(db: AsyncSession, scope: Scope, by: str) -> DistributionReport:
    where = (*request_filters(scope), *_created_in(scope))
    if by == "priority":
        counts = dict.fromkeys((Priority.HIGH, Priority.NORMAL, Priority.LOW), 0)
        for priority, count in await db.execute(
            select(ServiceRequest.priority, func.count())
            .where(*where)
            .group_by(ServiceRequest.priority)
        ):
            counts[priority] = count
        buckets = [
            DistributionBucket(key=p.value, label=p.value, count=c) for p, c in counts.items()
        ]
    else:
        rows = await db.execute(
            select(ServiceCategory.id, ServiceCategory.name, func.count(ServiceRequest.id))
            .join(
                ServiceRequest,
                and_(
                    ServiceRequest.category_id == ServiceCategory.id,
                    ServiceRequest.organization_id == ServiceCategory.organization_id,
                ),
            )
            .where(*where)
            .group_by(ServiceCategory.id, ServiceCategory.name)
            .order_by(func.count(ServiceRequest.id).desc(), ServiceCategory.name)
        )
        buckets = [DistributionBucket(key=str(i), label=n, count=c) for i, n, c in rows.all()]
    return DistributionReport(period=scope.period, by=by, buckets=buckets)


def _merge(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _minutes(td: timedelta) -> int:
    return int(td.total_seconds() // 60)


def available_minutes(
    weekly: list[tuple[int, time, time]],
    time_off: list[tuple[datetime, datetime]],
    tz: ZoneInfo,
    date_from: date,
    date_to: date,
) -> int:
    """Availability of one technician over local dates [date_from, date_to], minus time off."""
    offs = _merge(time_off)
    total = timedelta()
    current = date_from
    while current <= date_to:
        for w_start, w_end in availability_windows(weekly, tz, current):
            total += w_end - w_start
            for o_start, o_end in offs:
                overlap = min(w_end, o_end) - max(w_start, o_start)
                if overlap > timedelta():
                    total -= overlap
        current += timedelta(days=1)
    return _minutes(total)


def percent(numerator: int, denominator: int) -> float:
    return round(100 * numerator / denominator, 1) if denominator > 0 else 0.0


async def utilization(db: AsyncSession, scope: Scope) -> UtilizationReport:
    org = scope.organization_id
    techs_stmt = (
        select(TechnicianProfile.id, User.full_name)
        .join(User, User.id == TechnicianProfile.user_id)
        .join(
            OrganizationMembership,
            and_(
                OrganizationMembership.organization_id == TechnicianProfile.organization_id,
                OrganizationMembership.user_id == TechnicianProfile.user_id,
            ),
        )
        .where(
            TechnicianProfile.organization_id == org,
            TechnicianProfile.is_active,
            OrganizationMembership.role == Role.TECHNICIAN,
            OrganizationMembership.is_active,
            User.is_active,
        )
        .order_by(User.full_name, TechnicianProfile.id)
    )
    if scope.technician_id is not None:
        techs_stmt = techs_stmt.where(TechnicianProfile.id == scope.technician_id)
    techs = (await db.execute(techs_stmt)).all()
    ids = [t for t, _ in techs]

    weekly: dict[uuid.UUID, list[tuple[int, time, time]]] = {i: [] for i in ids}
    offs: dict[uuid.UUID, list[tuple[datetime, datetime]]] = {i: [] for i in ids}
    scheduled: dict[uuid.UUID, int] = {}
    if ids:
        for row in (
            await db.execute(
                select(TechnicianAvailability).where(
                    TechnicianAvailability.organization_id == org,
                    TechnicianAvailability.technician_profile_id.in_(ids),
                )
            )
        ).scalars():
            weekly[row.technician_profile_id].append((row.weekday, row.start_time, row.end_time))
        for tech, start, end in await db.execute(
            select(
                TechnicianTimeOff.technician_profile_id,
                TechnicianTimeOff.start_at,
                TechnicianTimeOff.end_at,
            ).where(
                TechnicianTimeOff.organization_id == org,
                TechnicianTimeOff.technician_profile_id.in_(ids),
                TechnicianTimeOff.start_at < scope.end,
                TechnicianTimeOff.end_at > scope.start,
            )
        ):
            offs[tech].append((start, end))

        clipped = func.extract(
            "epoch",
            func.least(Assignment.end_at, literal(scope.end))
            - func.greatest(Assignment.start_at, literal(scope.start)),
        )
        visits = (
            select(Assignment.technician_profile_id, func.sum(clipped))
            .join(
                ServiceRequest,
                and_(
                    ServiceRequest.id == Assignment.service_request_id,
                    ServiceRequest.organization_id == Assignment.organization_id,
                ),
            )
            .where(
                Assignment.organization_id == org,
                Assignment.technician_profile_id.in_(ids),
                Assignment.status.in_(WORKING_ASSIGNMENT_STATUSES),
                Assignment.start_at < scope.end,
                Assignment.end_at > scope.start,
            )
            .group_by(Assignment.technician_profile_id)
        )
        if scope.category_id is not None:
            visits = visits.where(ServiceRequest.category_id == scope.category_id)
        for tech, seconds in await db.execute(visits):
            scheduled[tech] = int(seconds or 0) // 60

    tz = ZoneInfo(scope.tz)
    rows = []
    for tech, name in techs:
        num = scheduled.get(tech, 0)
        den = available_minutes(weekly[tech], offs[tech], tz, scope.date_from, scope.date_to)
        rows.append(
            UtilizationRow(
                technician_id=tech,
                full_name=name,
                scheduled_minutes=num,
                available_minutes=den,
                utilization_percent=percent(num, den),
            )
        )
    total_num = sum(r.scheduled_minutes for r in rows)
    total_den = sum(r.available_minutes for r in rows)
    return UtilizationReport(
        period=scope.period,
        method=UTILIZATION_METHOD,
        technicians=rows,
        scheduled_minutes=total_num,
        available_minutes=total_den,
        utilization_percent=percent(total_num, total_den),
    )


async def financials(db: AsyncSession, scope: Scope) -> FinancialsReport:
    approved = (
        await db.execute(
            select(
                func.count(Estimate.id),
                func.coalesce(func.sum(Estimate.total_tyiyn), 0),
                func.coalesce(func.sum(Estimate.labor_total_tyiyn), 0),
                func.coalesce(func.sum(Estimate.materials_total_tyiyn), 0),
            )
            .join(
                ServiceRequest,
                and_(
                    ServiceRequest.id == Estimate.service_request_id,
                    ServiceRequest.organization_id == Estimate.organization_id,
                ),
            )
            .where(
                Estimate.organization_id == scope.organization_id,
                Estimate.status == EstimateStatus.APPROVED,
                Estimate.decided_at >= scope.start,
                Estimate.decided_at < scope.end,
                *request_filters(scope),
            )
        )
    ).one()
    usage = (
        select(func.count(MaterialUsage.id), func.coalesce(func.sum(MaterialUsage.total_tyiyn), 0))
        .join(
            ServiceRequest,
            and_(
                ServiceRequest.id == MaterialUsage.service_request_id,
                ServiceRequest.organization_id == MaterialUsage.organization_id,
            ),
        )
        .where(
            MaterialUsage.organization_id == scope.organization_id,
            MaterialUsage.used_at >= scope.start,
            MaterialUsage.used_at < scope.end,
        )
    )
    if scope.category_id is not None:
        usage = usage.where(ServiceRequest.category_id == scope.category_id)
    if scope.technician_id is not None:
        usage = usage.where(MaterialUsage.technician_profile_id == scope.technician_id)
    used_count, used_cost = (await db.execute(usage)).one()
    return FinancialsReport(
        period=scope.period,
        currency=CURRENCY,
        approved_estimates_count=approved[0],
        approved_estimates_total_tyiyn=int(approved[1]),
        approved_labor_total_tyiyn=int(approved[2]),
        approved_materials_total_tyiyn=int(approved[3]),
        materials_used_count=used_count,
        materials_used_cost_tyiyn=int(used_cost),
    )
