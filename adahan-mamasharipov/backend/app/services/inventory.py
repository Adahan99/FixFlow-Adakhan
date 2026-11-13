"""Stock changes that stay correct under concurrency and retries (INV-02..05, E2E-06).

Usage is ONE transaction:

1. ``SELECT ... FOR SHARE`` on the request (must be IN_PROGRESS) and on the caller's
   IN_PROGRESS assignment: a concurrent status change waits for us, so stock can only be used
   on work that is really in progress at commit time;
2. ``UPDATE inventory_items SET quantity = quantity - :q
      WHERE id = :id AND organization_id = :org AND is_active AND quantity >= :q
      RETURNING unit_price_tyiyn`` - zero rows means not enough stock: 409, nothing written;
3. ``INSERT material_usages ... ON CONFLICT (organization_id, client_command_id) DO NOTHING``
   with the price snapshot. If the command id already exists (a concurrent retry committed
   first), the whole transaction is rolled back, so the stock is never decremented twice.

The ``CHECK (quantity >= 0)`` constraint is the last line of defence.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgContext
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models import (
    Assignment,
    InventoryAdjustment,
    InventoryItem,
    MaterialUsage,
    ServiceRequest,
    TechnicianProfile,
)
from app.models.enums import AssignmentStatus, RequestStatus
from app.schemas.inventory import MaterialUseIn
from app.services.audit import record_audit
from app.services.visibility import get_visible_request


@dataclass(frozen=True)
class UsageResult:
    usage: MaterialUsage
    item: InventoryItem
    created: bool


async def restock(
    db: AsyncSession, ctx: OrgContext, item_id: uuid.UUID, quantity: int, reason: str
) -> tuple[InventoryItem, InventoryAdjustment]:
    new_quantity = (
        await db.execute(
            update(InventoryItem)
            .where(
                InventoryItem.id == item_id, InventoryItem.organization_id == ctx.organization_id
            )
            .values(quantity=InventoryItem.quantity + quantity)
            .returning(InventoryItem.quantity)
        )
    ).scalar_one_or_none()
    if new_quantity is None:
        raise NotFoundError("Inventory item")
    adjustment = InventoryAdjustment(
        organization_id=ctx.organization_id,
        inventory_item_id=item_id,
        delta=quantity,
        quantity_after=new_quantity,
        reason=reason,
        actor_id=ctx.user_id,
    )
    db.add(adjustment)
    record_audit(
        db,
        action="INVENTORY_RESTOCKED",
        entity_type="InventoryItem",
        entity_id=item_id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"quantity": new_quantity - quantity},
        after={"quantity": new_quantity, "reason": reason},
        ip_address=ctx.ip,
    )
    await db.flush()
    item = await _item(db, ctx, item_id)
    assert item is not None
    return item, adjustment


async def _item(db: AsyncSession, ctx: OrgContext, item_id: uuid.UUID) -> InventoryItem | None:
    return (
        await db.execute(
            select(InventoryItem)
            .where(
                InventoryItem.id == item_id, InventoryItem.organization_id == ctx.organization_id
            )
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()


async def _existing(
    db: AsyncSession, ctx: OrgContext, command_id: uuid.UUID
) -> MaterialUsage | None:
    return (
        await db.execute(
            select(MaterialUsage).where(
                MaterialUsage.organization_id == ctx.organization_id,
                MaterialUsage.client_command_id == command_id,
            )
        )
    ).scalar_one_or_none()


async def _replay(
    db: AsyncSession,
    ctx: OrgContext,
    existing: MaterialUsage,
    request_id: uuid.UUID,
    data: MaterialUseIn,
    profile_id: uuid.UUID | None,
) -> UsageResult:
    same = (
        existing.service_request_id == request_id
        and existing.inventory_item_id == data.inventory_item_id
        and existing.quantity == data.quantity
        and existing.technician_profile_id == profile_id
    )
    if not same:
        raise ConflictError(
            "client_command_id was already used for a different material usage",
            code="IDEMPOTENCY_KEY_REUSED",
        )
    item = await _item(db, ctx, existing.inventory_item_id)
    assert item is not None
    return UsageResult(existing, item, created=False)


async def _profile_id(db: AsyncSession, ctx: OrgContext) -> uuid.UUID | None:
    return (
        await db.execute(
            select(TechnicianProfile.id).where(
                TechnicianProfile.organization_id == ctx.organization_id,
                TechnicianProfile.user_id == ctx.user_id,
            )
        )
    ).scalar_one_or_none()


async def use_material(
    db: AsyncSession, ctx: OrgContext, request_id: uuid.UUID, data: MaterialUseIn
) -> UsageResult:
    profile_id = await _profile_id(db, ctx)

    # A retry of an already applied command returns the original result (INV-05), even if the
    # task changed afterwards: the effect already happened exactly once.
    existing = await _existing(db, ctx, data.client_command_id)
    if existing is not None:
        return await _replay(db, ctx, existing, request_id, data, profile_id)

    if await get_visible_request(db, ctx, request_id) is None:
        raise NotFoundError("Service request")
    if profile_id is None:
        raise ForbiddenError("Only the assigned technician records materials", "NOT_ASSIGNED")

    in_progress = (
        await db.execute(
            select(ServiceRequest.id)
            .where(
                ServiceRequest.id == request_id,
                ServiceRequest.organization_id == ctx.organization_id,
                ServiceRequest.status == RequestStatus.IN_PROGRESS,
            )
            .with_for_update(read=True)
        )
    ).first()
    if in_progress is None:
        raise ConflictError(
            "Materials can only be recorded while the work is in progress",
            code="INVALID_REQUEST_STATE",
        )
    assigned = (
        await db.execute(
            select(Assignment.id)
            .where(
                Assignment.organization_id == ctx.organization_id,
                Assignment.service_request_id == request_id,
                Assignment.technician_profile_id == profile_id,
                Assignment.status == AssignmentStatus.IN_PROGRESS,
            )
            .with_for_update(read=True)
        )
    ).first()
    if assigned is None:
        raise ForbiddenError("This task is not assigned to you", "NOT_ASSIGNED")

    price = (
        await db.execute(
            update(InventoryItem)
            .where(
                InventoryItem.id == data.inventory_item_id,
                InventoryItem.organization_id == ctx.organization_id,
                InventoryItem.is_active,
                InventoryItem.quantity >= data.quantity,
            )
            .values(quantity=InventoryItem.quantity - data.quantity)
            .returning(InventoryItem.unit_price_tyiyn)
        )
    ).scalar_one_or_none()
    if price is None:
        item = await _item(db, ctx, data.inventory_item_id)
        if item is None:
            raise NotFoundError("Inventory item")
        if not item.is_active:
            raise ConflictError("This inventory item is deactivated", code="ITEM_INACTIVE")
        raise ConflictError(
            "Not enough stock for this usage",
            code="INSUFFICIENT_STOCK",
            details={"available": item.quantity, "requested": data.quantity},
        )

    usage_id = (
        await db.execute(
            insert(MaterialUsage)
            .values(
                id=uuid.uuid4(),
                organization_id=ctx.organization_id,
                client_command_id=data.client_command_id,
                service_request_id=request_id,
                inventory_item_id=data.inventory_item_id,
                technician_profile_id=profile_id,
                quantity=data.quantity,
                unit_price_snapshot_tyiyn=price,
                total_tyiyn=price * data.quantity,
                used_at=datetime.now(UTC),
            )
            .on_conflict_do_nothing(constraint="uq_material_usage_command")
            .returning(MaterialUsage.id)
        )
    ).scalar_one_or_none()
    if usage_id is None:
        # A concurrent delivery of the same command committed first: undo our decrement.
        await db.rollback()
        existing = await _existing(db, ctx, data.client_command_id)
        assert existing is not None
        return await _replay(db, ctx, existing, request_id, data, profile_id)

    record_audit(
        db,
        action="MATERIAL_USED",
        entity_type="MaterialUsage",
        entity_id=usage_id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={
            "request_id": request_id,
            "inventory_item_id": data.inventory_item_id,
            "quantity": data.quantity,
            "unit_price_snapshot_tyiyn": price,
        },
        ip_address=ctx.ip,
    )
    await db.flush()
    usage = (
        await db.execute(select(MaterialUsage).where(MaterialUsage.id == usage_id))
    ).scalar_one()
    item = await _item(db, ctx, data.inventory_item_id)
    assert item is not None
    return UsageResult(usage, item, created=True)
