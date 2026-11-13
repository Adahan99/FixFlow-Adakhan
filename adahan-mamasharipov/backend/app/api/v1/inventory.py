"""Inventory management, low stock and material usage (INV-01..06)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DB, Org, OrgContext, require_roles
from app.core.exceptions import NotFoundError
from app.models import InventoryAdjustment, InventoryItem, MaterialUsage
from app.models.enums import Role
from app.schemas.common import Page, Pagination
from app.schemas.inventory import (
    AdjustmentOut,
    InventoryItemCreate,
    InventoryItemOut,
    InventoryItemUpdate,
    MaterialUsageOut,
    MaterialUseIn,
    RestockIn,
)
from app.services import inventory as svc
from app.services.audit import record_audit
from app.services.idempotency import run_idempotent
from app.services.visibility import get_visible_request

router = APIRouter(tags=["Inventory"])
AdminOnly = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN))]
StockReaders = Annotated[
    OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER, Role.TECHNICIAN))
]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


def _item_out(item: InventoryItem) -> InventoryItemOut:
    return InventoryItemOut(
        id=item.id,
        code=item.code,
        name=item.name,
        unit=item.unit,
        quantity=item.quantity,
        reorder_threshold=item.reorder_threshold,
        unit_price_tyiyn=item.unit_price_tyiyn,
        is_active=item.is_active,
        is_low_stock=item.quantity <= item.reorder_threshold,  # INV-06: "not above the threshold"
    )


def _usage_out(usage: MaterialUsage, item: InventoryItem) -> MaterialUsageOut:
    return MaterialUsageOut(
        id=usage.id,
        client_command_id=usage.client_command_id,
        service_request_id=usage.service_request_id,
        inventory_item_id=usage.inventory_item_id,
        item_name=item.name,
        unit=item.unit,
        quantity=usage.quantity,
        unit_price_snapshot_tyiyn=usage.unit_price_snapshot_tyiyn,
        total_tyiyn=usage.total_tyiyn,
        technician_profile_id=usage.technician_profile_id,
        used_at=usage.used_at,
    )


async def _get(db: AsyncSession, ctx: OrgContext, item_id: uuid.UUID) -> InventoryItem:
    item = (
        await db.execute(
            select(InventoryItem).where(
                InventoryItem.id == item_id, InventoryItem.organization_id == ctx.organization_id
            )
        )
    ).scalar_one_or_none()
    if item is None:
        raise NotFoundError("Inventory item")
    return item


@router.get("/inventory", response_model=Page[InventoryItemOut])
async def list_items(
    ctx: StockReaders,
    db: DB,
    pg: Pagination,
    q: Annotated[str | None, Query(max_length=100)] = None,
    low_stock: bool = False,
    include_inactive: bool = False,
):
    stmt = select(InventoryItem).where(InventoryItem.organization_id == ctx.organization_id)
    if not include_inactive:
        stmt = stmt.where(InventoryItem.is_active)
    if low_stock:
        stmt = stmt.where(InventoryItem.quantity <= InventoryItem.reorder_threshold)
    if q and q.strip():
        term = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(
                InventoryItem.code.ilike(term, escape="\\"),
                InventoryItem.name.ilike(term, escape="\\"),
            )
        )
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (
        await db.execute(
            stmt.order_by(InventoryItem.code, InventoryItem.id)
            .offset(pg.offset)
            .limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[_item_out(i) for i in rows], total=total, page=pg.page, page_size=pg.page_size
    )


@router.get("/inventory/low-stock", response_model=Page[InventoryItemOut])
async def low_stock_items(ctx: StockReaders, db: DB, pg: Pagination):
    """Active items whose quantity is at or below the reorder threshold (INV-06)."""
    cond = and_(
        InventoryItem.organization_id == ctx.organization_id,
        InventoryItem.is_active,
        InventoryItem.quantity <= InventoryItem.reorder_threshold,
    )
    total = (await db.execute(select(func.count()).where(cond))).scalar_one()
    rows = (
        await db.execute(
            select(InventoryItem)
            .where(cond)
            .order_by(InventoryItem.quantity - InventoryItem.reorder_threshold, InventoryItem.code)
            .offset(pg.offset)
            .limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[_item_out(i) for i in rows], total=total, page=pg.page, page_size=pg.page_size
    )


@router.post("/inventory", response_model=InventoryItemOut, status_code=201)
async def create_item(data: InventoryItemCreate, ctx: AdminOnly, db: DB):
    """Codes are unique per organization (409 DUPLICATE_RESOURCE from the database)."""
    item = InventoryItem(
        organization_id=ctx.organization_id,
        code=data.code.strip(),
        name=data.name.strip(),
        unit=data.unit.strip(),
        quantity=0,
        reorder_threshold=data.reorder_threshold,
        unit_price_tyiyn=data.unit_price_tyiyn,
    )
    db.add(item)
    await db.flush()
    record_audit(
        db,
        action="INVENTORY_ITEM_CREATED",
        entity_type="InventoryItem",
        entity_id=item.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after=data.model_dump(mode="json"),
        ip_address=ctx.ip,
    )
    if data.quantity > 0:  # the opening balance goes through the ledger like any restock
        item, _ = await svc.restock(db, ctx, item.id, data.quantity, "Opening balance")
    await db.commit()
    return _item_out(await _get(db, ctx, item.id))


@router.get("/inventory/{item_id}", response_model=InventoryItemOut)
async def get_item(item_id: uuid.UUID, ctx: StockReaders, db: DB):
    return _item_out(await _get(db, ctx, item_id))


@router.patch("/inventory/{item_id}", response_model=InventoryItemOut)
async def update_item(item_id: uuid.UUID, data: InventoryItemUpdate, ctx: AdminOnly, db: DB):
    item = await _get(db, ctx, item_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    before = {k: getattr(item, k) for k in changes}
    for key, value in changes.items():
        setattr(item, key, value.strip() if isinstance(value, str) else value)
    record_audit(
        db,
        action="INVENTORY_ITEM_UPDATED",
        entity_type="InventoryItem",
        entity_id=item.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before,
        after=changes,
        ip_address=ctx.ip,
    )
    await db.commit()
    return _item_out(await _get(db, ctx, item_id))


@router.post("/inventory/{item_id}/restock", response_model=InventoryItemOut)
async def restock_item(
    item_id: uuid.UUID,
    data: RestockIn,
    ctx: AdminOnly,
    db: DB,
    idempotency_key: IdempotencyKeyHeader = None,
):
    """Adds stock with quantity, reason, author and time in the ledger (INV-02)."""

    async def execute() -> tuple[int, dict]:
        item, _ = await svc.restock(db, ctx, item_id, data.quantity, data.reason.strip())
        return 200, _item_out(item).model_dump(mode="json")

    result = await run_idempotent(
        db,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        scope=f"inventory.restock:{item_id}",
        key=idempotency_key,
        payload=data.model_dump(mode="json"),
        execute=execute,
    )
    return JSONResponse(
        result.body,
        status_code=result.status_code,
        headers={"Idempotent-Replayed": "true"} if result.replayed else None,
    )


@router.get("/inventory/{item_id}/adjustments", response_model=Page[AdjustmentOut])
async def list_adjustments(item_id: uuid.UUID, ctx: AdminOnly, db: DB, pg: Pagination):
    await _get(db, ctx, item_id)
    cond = and_(
        InventoryAdjustment.organization_id == ctx.organization_id,
        InventoryAdjustment.inventory_item_id == item_id,
    )
    total = (await db.execute(select(func.count()).where(cond))).scalar_one()
    rows = (
        await db.execute(
            select(InventoryAdjustment)
            .where(cond)
            .order_by(InventoryAdjustment.created_at.desc(), InventoryAdjustment.id)
            .offset(pg.offset)
            .limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[AdjustmentOut.model_validate(r) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("/requests/{request_id}/materials", response_model=MaterialUsageOut, status_code=201)
async def use_material(request_id: uuid.UUID, data: MaterialUseIn, ctx: Org, db: DB):
    """The assigned technician records material used on an IN_PROGRESS task (INV-03..05).

    A repeat of the same ``client_command_id`` returns the original usage with 200 and does not
    decrement stock again; the same id with a different payload answers 409.
    """
    result = await svc.use_material(db, ctx, request_id, data)
    body = _usage_out(result.usage, result.item).model_dump(mode="json")
    await db.commit()
    return JSONResponse(body, status_code=201 if result.created else 200)


@router.get("/requests/{request_id}/materials", response_model=list[MaterialUsageOut])
async def list_materials(request_id: uuid.UUID, ctx: Org, db: DB):
    if await get_visible_request(db, ctx, request_id) is None:
        raise NotFoundError("Service request")
    rows = (
        await db.execute(
            select(MaterialUsage, InventoryItem)
            .join(
                InventoryItem,
                and_(
                    InventoryItem.id == MaterialUsage.inventory_item_id,
                    InventoryItem.organization_id == MaterialUsage.organization_id,
                ),
            )
            .where(
                MaterialUsage.organization_id == ctx.organization_id,
                MaterialUsage.service_request_id == request_id,
            )
            .order_by(MaterialUsage.used_at, MaterialUsage.id)
        )
    ).all()
    return [_usage_out(u, i) for u, i in rows]
