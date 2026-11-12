import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_membership, require_roles
from app.core.database import get_db
from app.models.category import ServiceCategory
from app.models.organization import OrganizationMembership, RoleEnum
from app.schemas.category import ServiceCategoryCreate, ServiceCategoryResponse, ServiceCategoryUpdate

router = APIRouter(prefix="/categories", tags=["Service Categories"])


@router.get("", response_model=list[ServiceCategoryResponse])
async def list_categories(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
    include_inactive: bool = False,
):
    stmt = select(ServiceCategory).where(ServiceCategory.organization_id == membership.organization_id)
    if not include_inactive:
        stmt = stmt.where(ServiceCategory.is_active == True)
    res = await db.execute(stmt)
    return [ServiceCategoryResponse.model_validate(c) for c in res.scalars().all()]


@router.post("", response_model=ServiceCategoryResponse)
async def create_category(
    data: ServiceCategoryCreate,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    category = ServiceCategory(
        id=uuid.uuid4(),
        organization_id=membership.organization_id,
        name=data.name,
        description=data.description,
        required_skills=data.required_skills,
        standard_duration_minutes=data.standard_duration_minutes,
        is_active=True,
    )
    db.add(category)
    await db.commit()
    await db.refresh(category)
    return ServiceCategoryResponse.model_validate(category)

