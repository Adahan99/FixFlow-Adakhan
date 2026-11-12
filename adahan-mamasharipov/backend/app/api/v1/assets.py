import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_membership, require_roles
from app.core.database import get_db
from app.models.organization import OrganizationMembership, RoleEnum
from app.models.property_asset import Asset, Property
from app.schemas.property_asset import AssetCreate, AssetResponse

router = APIRouter(prefix="/assets", tags=["Assets"])


@router.get("", response_model=list[AssetResponse])
async def list_assets(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = (
        select(Asset)
        .where(Asset.organization_id == membership.organization_id)
        .options(selectinload(Asset.property))
    )
    if membership.role == RoleEnum.CUSTOMER:
        stmt = stmt.join(Property).where(Property.customer_id == membership.user_id)
    res = await db.execute(stmt)
    return [AssetResponse.model_validate(a) for a in res.scalars().all()]


@router.post("", response_model=AssetResponse)
async def create_asset(
    data: AssetCreate,
    membership: Annotated[
        OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN, RoleEnum.DISPATCHER))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify property belongs to same organization
    stmt_prop = select(Property).where(
        Property.id == data.property_id,
        Property.organization_id == membership.organization_id,
    )
    prop = (await db.execute(stmt_prop)).scalar_one_or_none()
    if not prop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Property not found in organization"
        )

    # Check unique code
    stmt_code = select(Asset).where(
        Asset.organization_id == membership.organization_id,
        Asset.code == data.code,
    )
    if (await db.execute(stmt_code)).scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Asset code must be unique within organization",
        )

    asset = Asset(
        id=uuid.uuid4(),
        organization_id=membership.organization_id,
        property_id=data.property_id,
        code=data.code,
        name=data.name,
        type=data.type,
        serial_number=data.serial_number,
        installed_at=data.installed_at,
        status=data.status,
        notes=data.notes,
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return AssetResponse.model_validate(asset)
