import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_membership, require_roles
from app.core.database import get_db
from app.models.inventory import InventoryItem
from app.models.organization import OrganizationMembership, RoleEnum
from app.schemas.inventory import (
    InventoryItemCreate,
    InventoryItemResponse,
    InventoryRestock,
    MaterialUsageCreate,
    MaterialUsageResponse,
)
from app.services.inventory_service import record_material_usage_idempotent

router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.get("", response_model=list[InventoryItemResponse])
async def list_inventory(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
    low_stock_only: bool = False,
):
    stmt = select(InventoryItem).where(InventoryItem.organization_id == membership.organization_id)
    if low_stock_only:
        stmt = stmt.where(InventoryItem.quantity <= InventoryItem.reorder_threshold)
    res = await db.execute(stmt)
    items = res.scalars().all()

    result = []
    for item in items:
        resp = InventoryItemResponse.model_validate(item)
        resp.is_low_stock = item.quantity <= item.reorder_threshold
        result.append(resp)
    return result


@router.post("", response_model=InventoryItemResponse)
async def create_inventory_item(
    data: InventoryItemCreate,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = InventoryItem(
        id=uuid.uuid4(),
        organization_id=membership.organization_id,
        code=data.code,
        name=data.name,
        unit=data.unit,
        quantity=data.quantity,
        reorder_threshold=data.reorder_threshold,
        price_tyiyn=data.price_tyiyn,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return InventoryItemResponse.model_validate(item)


@router.post("/{item_id}/restock", response_model=InventoryItemResponse)
async def restock_inventory(
    item_id: uuid.UUID,
    data: InventoryRestock,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = (
        select(InventoryItem)
        .where(
            InventoryItem.id == item_id,
            InventoryItem.organization_id == membership.organization_id,
        )
        .with_for_update()
    )
    item = (await db.execute(stmt)).scalar_one_or_none()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found"
        )

    item.quantity += data.quantity
    await db.commit()
    await db.refresh(item)
    return InventoryItemResponse.model_validate(item)


@router.post("/use", response_model=MaterialUsageResponse)
async def use_material(
    data: MaterialUsageCreate,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.TECHNICIAN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Technician writes off material with idempotency and atomic stock deduction (INV-03, INV-04, INV-05)."""
    usage = await record_material_usage_idempotent(
        session=db,
        client_command_id=data.client_command_id,
        organization_id=membership.organization_id,
        service_request_id=data.service_request_id,
        inventory_item_id=data.inventory_item_id,
        technician_id=membership.user_id,
        quantity=data.quantity,
    )
    return MaterialUsageResponse.model_validate(usage)
