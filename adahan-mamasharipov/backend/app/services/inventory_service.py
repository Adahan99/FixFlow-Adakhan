import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessLogicError, ConflictError
from app.models.inventory import InventoryItem, MaterialUsage
from app.models.request import RequestStatusEnum, ServiceRequest


def compute_payload_hash(*parts: object) -> str:
    combined = ":".join(str(p) for p in parts)
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


async def record_material_usage_idempotent(
    session: AsyncSession,
    client_command_id: uuid.UUID,
    organization_id: uuid.UUID,
    service_request_id: uuid.UUID,
    inventory_item_id: uuid.UUID,
    technician_id: uuid.UUID,
    quantity: int,
) -> MaterialUsage:
    if quantity <= 0:
        raise BusinessLogicError("Quantity to write off must be positive")

    current_hash = compute_payload_hash(service_request_id, inventory_item_id, quantity)

    # 1. Idempotency check with payload hash verification (API-03, INV-05, QA-01)
    stmt_existing = select(MaterialUsage).where(
        MaterialUsage.organization_id == organization_id,
        MaterialUsage.client_command_id == client_command_id,
    )
    res_existing = await session.execute(stmt_existing)
    existing_usage = res_existing.scalar_one_or_none()
    if existing_usage:
        if existing_usage.payload_hash and existing_usage.payload_hash != current_hash:
            raise ConflictError(
                "Idempotency token was already used with a different request payload",
                code="IDEMPOTENCY_PAYLOAD_MISMATCH",
            )
        return existing_usage

    # 2. Check request is in IN_PROGRESS (INV-03)
    stmt_req = select(ServiceRequest).where(
        ServiceRequest.id == service_request_id,
        ServiceRequest.organization_id == organization_id,
    )
    req = (await session.execute(stmt_req)).scalar_one_or_none()
    if not req:
        raise BusinessLogicError("Service request not found in organization")
    if req.status != RequestStatusEnum.IN_PROGRESS:
        raise BusinessLogicError(
            "Materials can only be written off while request is in IN_PROGRESS"
        )

    # 3. Lock inventory item row FOR UPDATE to prevent race conditions (INV-04, postgres-concurrency)
    stmt_item = (
        select(InventoryItem)
        .where(
            InventoryItem.id == inventory_item_id,
            InventoryItem.organization_id == organization_id,
        )
        .with_for_update()
    )

    item = (await session.execute(stmt_item)).scalar_one_or_none()
    if not item:
        raise BusinessLogicError("Inventory item not found")

    if item.quantity < quantity:
        raise ConflictError(
            f"Insufficient stock for item '{item.name}'. Available: {item.quantity}, requested: {quantity}",
            code="INSUFFICIENT_STOCK",
        )

    # 4. Decrement stock & snapshot price in the same transaction
    item.quantity -= quantity
    price_snapshot = item.price_tyiyn
    total_tyiyn = price_snapshot * quantity

    usage = MaterialUsage(
        id=uuid.uuid4(),
        client_command_id=client_command_id,
        payload_hash=current_hash,
        organization_id=organization_id,
        service_request_id=service_request_id,
        inventory_item_id=inventory_item_id,
        technician_id=technician_id,
        quantity=quantity,
        price_tyiyn_snapshot=price_snapshot,
        total_tyiyn=total_tyiyn,
    )
    session.add(usage)
    await session.commit()
    await session.refresh(usage)
    return usage
