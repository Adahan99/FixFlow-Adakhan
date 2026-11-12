import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_membership, require_roles
from app.core.database import get_db
from app.models.organization import OrganizationMembership, RoleEnum
from app.models.property_asset import Property
from app.schemas.property_asset import PropertyCreate, PropertyResponse

router = APIRouter(prefix="/properties", tags=["Properties"])


@router.get("", response_model=list[PropertyResponse])
async def list_properties(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(Property).where(Property.organization_id == membership.organization_id)
    if membership.role == RoleEnum.CUSTOMER:
        stmt = stmt.where(Property.customer_id == membership.user_id)
    res = await db.execute(stmt)
    return [PropertyResponse.model_validate(p) for p in res.scalars().all()]


@router.post("", response_model=PropertyResponse)
async def create_property(
    data: PropertyCreate,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN, RoleEnum.DISPATCHER))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    prop = Property(
        id=uuid.uuid4(),
        organization_id=membership.organization_id,
        customer_id=data.customer_id,
        name=data.name,
        address=data.address,
        contact_instructions=data.contact_instructions,
    )
    db.add(prop)
    await db.commit()
    await db.refresh(prop)
    return PropertyResponse.model_validate(prop)

