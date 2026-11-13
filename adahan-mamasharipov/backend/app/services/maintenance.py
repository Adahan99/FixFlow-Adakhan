"""Preventive maintenance generation (PM-01..05).

Occurrences: WEEKLY = first_date + 7k days; MONTHLY = the first_date's day of month in every
following month, clamped to the last day of shorter months (Jan 31 -> Feb 28/29 -> Mar 31).

Generation inserts one request per (plan, occurrence) with
``INSERT ... ON CONFLICT ON CONSTRAINT uq_requests_plan_event DO NOTHING``: repeated and
concurrent runs never duplicate an occurrence. Disabled plans and assets that are not ACTIVE
generate nothing. Generated requests start SUBMITTED and follow the normal lifecycle; the plan's
creator is recorded as the requesting member.
"""

import calendar as cal
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Asset, MaintenancePlan, RequestStatusHistory, ServiceRequest, SlaEvent
from app.models.enums import AssetStatus, Recurrence, RequestStatus, SlaEventKind
from app.services.audit import record_audit
from app.services.sla_calendar import BUDGET_MINUTES, load_calendar, sla_status, sla_window

MAX_OCCURRENCES_PER_RUN = 1000


def nth_occurrence(first: date, recurrence: Recurrence, n: int) -> date:
    if recurrence == Recurrence.WEEKLY:
        return first + timedelta(weeks=n)
    month_index = first.month - 1 + n
    year, month = first.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(first.day, cal.monthrange(year, month)[1]))


def occurrences(first: date, recurrence: Recurrence, until: date) -> Iterator[date]:
    n = 0
    while (d := nth_occurrence(first, recurrence, n)) <= until:
        yield d
        n += 1


def next_occurrence(plan: MaintenancePlan, last_generated: date | None) -> date | None:
    n = 0
    while True:
        d = nth_occurrence(plan.first_date, plan.recurrence, n)
        if last_generated is None or d > last_generated:
            return d
        n += 1


def _description(plan: MaintenancePlan, asset: Asset, occurrence: date) -> str:
    text = plan.description.strip()
    if len(text) >= 20:
        return text[:3000]
    return f"Preventive maintenance '{plan.title}' for asset {asset.code} due on {occurrence}."[
        :3000
    ]


async def generate(db: AsyncSession, as_of: date, organization_id: uuid.UUID | None = None) -> int:
    """Creates requests for all due occurrences up to ``as_of`` inclusive; returns the count."""
    stmt = (
        select(MaintenancePlan, Asset)
        .join(
            Asset,
            (Asset.id == MaintenancePlan.asset_id)
            & (Asset.organization_id == MaintenancePlan.organization_id),
        )
        .where(
            MaintenancePlan.is_active,
            Asset.status == AssetStatus.ACTIVE,
            MaintenancePlan.first_date <= as_of,
            MaintenancePlan.created_by_id.is_not(None),
        )
        .order_by(MaintenancePlan.id)
    )
    if organization_id is not None:
        stmt = stmt.where(MaintenancePlan.organization_id == organization_id)
    created = 0
    calendars: dict = {}
    for plan, asset in (await db.execute(stmt)).all():
        org = plan.organization_id
        if org not in calendars:
            calendars[org] = await load_calendar(db, org)
        budget = BUDGET_MINUTES[plan.priority]
        for i, occurrence in enumerate(occurrences(plan.first_date, plan.recurrence, as_of)):
            if i >= MAX_OCCURRENCES_PER_RUN:
                break
            now = datetime.now(UTC)
            due, at_risk = sla_window(calendars[org], now, budget)
            new_id = (
                await db.execute(
                    insert(ServiceRequest)
                    .values(
                        id=uuid.uuid4(),
                        organization_id=org,
                        customer_id=plan.created_by_id,
                        category_id=plan.category_id,
                        property_id=asset.property_id,
                        asset_id=asset.id,
                        maintenance_plan_id=plan.id,
                        maintenance_event_date=occurrence,
                        title=plan.title[:120],
                        description=_description(plan, asset, occurrence),
                        priority=plan.priority,
                        status=RequestStatus.SUBMITTED,
                        sla_budget_minutes=budget,
                        sla_due_at=due,
                        sla_at_risk_at=at_risk,
                    )
                    .on_conflict_do_nothing(constraint="uq_requests_plan_event")
                    .returning(ServiceRequest.id)
                )
            ).scalar_one_or_none()
            if new_id is None:
                continue
            created += 1
            db.add(
                RequestStatusHistory(
                    organization_id=org,
                    service_request_id=new_id,
                    from_status=None,
                    to_status=RequestStatus.SUBMITTED,
                    actor_id=None,
                    reason=f"Preventive maintenance occurrence {occurrence}",
                )
            )
            db.add(
                SlaEvent(
                    organization_id=org,
                    service_request_id=new_id,
                    kind=SlaEventKind.STARTED,
                    occurred_at=now,
                    due_at=due,
                    sla_status=sla_status(
                        now=now,
                        status=RequestStatus.SUBMITTED,
                        due_at=due,
                        at_risk_at=at_risk,
                        final_status=None,
                    ),
                    data={"budget_minutes": budget, "priority": plan.priority.value},
                )
            )
            record_audit(
                db,
                action="MAINTENANCE_REQUEST_GENERATED",
                entity_type="ServiceRequest",
                entity_id=new_id,
                organization_id=org,
                after={"plan_id": plan.id, "occurrence": occurrence},
            )
        await db.commit()
    return created


async def last_generated(db: AsyncSession, plan_ids: list[uuid.UUID]) -> dict[uuid.UUID, date]:
    if not plan_ids:
        return {}
    rows = await db.execute(
        select(ServiceRequest.maintenance_plan_id, func.max(ServiceRequest.maintenance_event_date))
        .where(ServiceRequest.maintenance_plan_id.in_(plan_ids))
        .group_by(ServiceRequest.maintenance_plan_id)
    )
    return {pid: d for pid, d in rows.all() if pid is not None and d is not None}
