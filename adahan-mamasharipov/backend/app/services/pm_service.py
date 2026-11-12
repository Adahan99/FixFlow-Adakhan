import uuid
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.maintenance import MaintenancePlan, RecurrenceEnum
from app.models.property_asset import Asset, AssetStatusEnum
from app.models.request import RequestStatusEnum, ServiceRequest


async def generate_maintenance_requests(
    session: AsyncSession,
    organization_id: uuid.UUID,
    as_of: date | None = None,
) -> list[ServiceRequest]:
    target_date = as_of or date.today()

    stmt_plans = select(MaintenancePlan).where(
        MaintenancePlan.organization_id == organization_id,
        MaintenancePlan.is_active,
    )
    res_plans = await session.execute(stmt_plans)
    plans = list(res_plans.scalars().all())

    created_requests = []

    for plan in plans:
        # Check if asset is retired
        stmt_asset = select(Asset).where(Asset.id == plan.asset_id)
        asset = (await session.execute(stmt_asset)).scalar_one_or_none()
        if not asset or asset.status == AssetStatusEnum.RETIRED:
            continue

        cur_date = plan.first_date
        while cur_date <= target_date:
            # Check deduplication
            stmt_dup = select(ServiceRequest).where(
                ServiceRequest.maintenance_plan_id == plan.id,
                ServiceRequest.created_at >= str(cur_date),
            )
            # We can tag generation in title or maintenance_plan_id
            existing = (await session.execute(stmt_dup)).scalar_one_or_none()
            if not existing:
                # Find customer_id or fallback
                new_req = ServiceRequest(
                    id=uuid.uuid4(),
                    organization_id=organization_id,
                    customer_id=asset.property.customer_id
                    if asset.property and asset.property.customer_id
                    else uuid.uuid4(),
                    category_id=plan.category_id,
                    property_id=asset.property_id,
                    asset_id=asset.id,
                    maintenance_plan_id=plan.id,
                    title=f"[PM] {plan.title} - {cur_date.isoformat()}",
                    description=plan.description
                    or f"Scheduled preventive maintenance for {asset.name}",
                    priority=plan.priority,
                    status=RequestStatusEnum.SUBMITTED,
                )
                session.add(new_req)
                created_requests.append(new_req)

            if plan.recurrence == RecurrenceEnum.WEEKLY:
                cur_date += timedelta(days=7)
            else:
                cur_date += relativedelta(months=1)

    await session.commit()
    return created_requests
