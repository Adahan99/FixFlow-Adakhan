import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_membership, require_roles
from app.core.database import get_db
from app.models.maintenance import MaintenancePlan
from app.models.organization import OrganizationMembership, RoleEnum
from app.schemas.maintenance import (
    MaintenancePlanCreate,
    MaintenancePlanResponse,
    MaintenanceTriggerRequest,
)
from app.schemas.request import ServiceRequestResponse
from app.services.pm_service import generate_maintenance_requests

router = APIRouter(prefix="/maintenance", tags=["Maintenance Plans"])


@router.get("", response_model=list[MaintenancePlanResponse])
async def list_maintenance_plans(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(MaintenancePlan).where(
        MaintenancePlan.organization_id == membership.organization_id
    )
    res = await db.execute(stmt)
    return [MaintenancePlanResponse.model_validate(p) for p in res.scalars().all()]


@router.post("", response_model=MaintenancePlanResponse)
async def create_maintenance_plan(
    data: MaintenancePlanCreate,
    membership: Annotated[
        OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN, RoleEnum.DISPATCHER))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = MaintenancePlan(
        id=uuid.uuid4(),
        organization_id=membership.organization_id,
        asset_id=data.asset_id,
        category_id=data.category_id,
        title=data.title,
        description=data.description,
        priority=data.priority,
        first_date=data.first_date,
        recurrence=data.recurrence,
        is_active=True,
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return MaintenancePlanResponse.model_validate(plan)


@router.post("/generate", response_model=list[ServiceRequestResponse])
async def trigger_maintenance_generation(
    data: MaintenanceTriggerRequest,
    membership: Annotated[
        OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN, RoleEnum.DISPATCHER))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Generates scheduled requests for all due maintenance plans up to as_of date (PM-02, PM-05)."""
    requests = await generate_maintenance_requests(
        session=db,
        organization_id=membership.organization_id,
        as_of=data.as_of,
    )
    return [ServiceRequestResponse.model_validate(r) for r in requests]
