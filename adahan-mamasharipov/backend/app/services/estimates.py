"""Estimate versions, approval and cost totals (EST-01..06, SLA-03).

Rules
* A request has at most one DRAFT and at most one *current* version (AWAITING_APPROVAL, APPROVED
  or REJECTED); both are partial unique indexes in PostgreSQL.
* A draft is editable. Submitting it makes it immutable: the previous current version becomes
  SUPERSEDED and the new one links to it (``supersedes_id``) in the same transaction.
* A customer decides only on their own request's AWAITING_APPROVAL version, with a conditional
  ``UPDATE ... WHERE status = 'AWAITING_APPROVAL'``: of two concurrent decisions exactly one
  succeeds, the other gets 409.
* Every operation first locks the service request row (``FOR UPDATE``), which serializes all
  estimate changes of one request and keeps a fixed lock order (request, then estimate).

Money: integer tyiyn only. Labor total = minutes x hourly rate / 60, rounded half up with
integer arithmetic ``(minutes * rate + 30) // 60``; line total = quantity x unit price (exact).
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgContext
from app.core.exceptions import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from app.models import Estimate, EstimateLine, InventoryItem, ServiceRequest
from app.models.enums import EstimateStatus, NotificationType, RequestStatus, Role
from app.schemas.estimates import EstimateIn
from app.services import sla_clock
from app.services.audit import record_audit
from app.services.notifications import notify, staff_user_ids
from app.services.visibility import get_visible_request

S = RequestStatus
E = EstimateStatus
CURRENT_STATUSES = (E.AWAITING_APPROVAL, E.APPROVED, E.REJECTED)
# Estimates are prepared for triaged work that is not finished yet.
EDITABLE_REQUEST_STATUSES = frozenset(
    {S.TRIAGED, S.SCHEDULED, S.ACCEPTED, S.IN_PROGRESS, S.BLOCKED, S.REOPENED}
)


def labor_total(minutes: int, rate_per_hour: int) -> int:
    """Deterministic half-up rounding to whole tyiyn (DATA-04)."""
    return (minutes * rate_per_hour + 30) // 60


async def _lock_request(db: AsyncSession, ctx: OrgContext, request_id: uuid.UUID) -> ServiceRequest:
    if await get_visible_request(db, ctx, request_id) is None:
        raise NotFoundError("Service request")
    return (
        await db.execute(
            select(ServiceRequest)
            .where(
                ServiceRequest.id == request_id,
                ServiceRequest.organization_id == ctx.organization_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


def _require_editable(request: ServiceRequest) -> None:
    if request.status not in EDITABLE_REQUEST_STATUSES:
        raise ConflictError(
            f"Estimates cannot be changed while the request is {request.status.value}",
            code="INVALID_REQUEST_STATE",
            details={"status": request.status.value},
        )


async def visible_estimate(db: AsyncSession, ctx: OrgContext, estimate_id: uuid.UUID) -> Estimate:
    """An estimate the caller may read. Customers and technicians never see drafts."""
    estimate = (
        await db.execute(
            select(Estimate).where(
                Estimate.id == estimate_id, Estimate.organization_id == ctx.organization_id
            )
        )
    ).scalar_one_or_none()
    if (
        estimate is None
        or await get_visible_request(db, ctx, estimate.service_request_id) is None
        or (ctx.role in (Role.CUSTOMER, Role.TECHNICIAN) and estimate.status == E.DRAFT)
    ):
        raise NotFoundError("Estimate")
    return estimate


async def lines_of(db: AsyncSession, estimate_ids: list[uuid.UUID]) -> dict[uuid.UUID, list]:
    result: dict[uuid.UUID, list] = {i: [] for i in estimate_ids}
    if not estimate_ids:
        return result
    rows = await db.execute(
        select(EstimateLine)
        .where(EstimateLine.estimate_id.in_(estimate_ids))
        .order_by(EstimateLine.position, EstimateLine.id)
    )
    for line in rows.scalars():
        result[line.estimate_id].append(line)
    return result


async def _write_lines(
    db: AsyncSession, ctx: OrgContext, estimate: Estimate, data: EstimateIn
) -> None:
    item_ids = {line.inventory_item_id for line in data.lines if line.inventory_item_id}
    if item_ids:
        found = set(
            (
                await db.execute(
                    select(InventoryItem.id).where(
                        InventoryItem.organization_id == ctx.organization_id,
                        InventoryItem.id.in_(item_ids),
                    )
                )
            ).scalars()
        )
        if found != item_ids:  # other organizations' items look exactly like missing ones
            raise BusinessRuleError("Unknown inventory item", "INVALID_INVENTORY_ITEM")
    materials = 0
    for position, line in enumerate(data.lines):
        total = line.quantity * line.unit_price_tyiyn
        materials += total
        db.add(
            EstimateLine(
                organization_id=ctx.organization_id,
                estimate_id=estimate.id,
                position=position,
                inventory_item_id=line.inventory_item_id,
                description=line.description.strip(),
                quantity=line.quantity,
                unit_price_tyiyn=line.unit_price_tyiyn,
                total_tyiyn=total,
            )
        )
    labor = labor_total(data.labor_minutes, data.labor_rate_per_hour_tyiyn)
    estimate.labor_minutes = data.labor_minutes
    estimate.labor_rate_per_hour_tyiyn = data.labor_rate_per_hour_tyiyn
    estimate.labor_total_tyiyn = labor
    estimate.materials_total_tyiyn = materials
    estimate.total_tyiyn = labor + materials


async def create_draft(
    db: AsyncSession, ctx: OrgContext, request_id: uuid.UUID, data: EstimateIn
) -> Estimate:
    request = await _lock_request(db, ctx, request_id)
    _require_editable(request)
    has_draft = (
        await db.execute(
            select(Estimate.id).where(
                Estimate.organization_id == ctx.organization_id,
                Estimate.service_request_id == request.id,
                Estimate.status == E.DRAFT,
            )
        )
    ).first()
    if has_draft is not None:
        raise ConflictError(
            "This request already has a draft estimate; edit or submit it",
            code="DRAFT_ALREADY_EXISTS",
        )
    version = (
        await db.execute(
            select(func.coalesce(func.max(Estimate.version), 0)).where(
                Estimate.organization_id == ctx.organization_id,
                Estimate.service_request_id == request.id,
            )
        )
    ).scalar_one() + 1
    estimate = Estimate(
        organization_id=ctx.organization_id,
        service_request_id=request.id,
        version=version,
        status=E.DRAFT,
        created_by_id=ctx.user_id,
        # real values are written by _write_lines in the same transaction
        labor_minutes=0,
        labor_rate_per_hour_tyiyn=0,
        labor_total_tyiyn=0,
        materials_total_tyiyn=0,
        total_tyiyn=0,
    )
    db.add(estimate)
    await db.flush()
    await _write_lines(db, ctx, estimate, data)
    record_audit(
        db,
        action="ESTIMATE_DRAFT_CREATED",
        entity_type="Estimate",
        entity_id=estimate.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={"request_id": request.id, "version": version, "total_tyiyn": estimate.total_tyiyn},
        ip_address=ctx.ip,
    )
    await db.flush()
    return estimate


async def update_draft(
    db: AsyncSession, ctx: OrgContext, estimate_id: uuid.UUID, data: EstimateIn
) -> Estimate:
    estimate = await visible_estimate(db, ctx, estimate_id)
    request = await _lock_request(db, ctx, estimate.service_request_id)
    _require_editable(request)
    estimate = (
        await db.execute(
            select(Estimate)
            .where(Estimate.id == estimate_id, Estimate.organization_id == ctx.organization_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    if estimate.status != E.DRAFT:  # EST-02: a submitted estimate is immutable
        raise ConflictError(
            "Only a draft estimate can be edited; create a new version instead",
            code="ESTIMATE_NOT_EDITABLE",
            details={"status": estimate.status.value},
        )
    before = {"total_tyiyn": estimate.total_tyiyn}
    await db.execute(delete(EstimateLine).where(EstimateLine.estimate_id == estimate.id))
    await _write_lines(db, ctx, estimate, data)
    record_audit(
        db,
        action="ESTIMATE_DRAFT_UPDATED",
        entity_type="Estimate",
        entity_id=estimate.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before,
        after={"version": estimate.version, "total_tyiyn": estimate.total_tyiyn},
        ip_address=ctx.ip,
    )
    await db.flush()
    return estimate


async def submit(db: AsyncSession, ctx: OrgContext, estimate_id: uuid.UUID) -> Estimate:
    estimate = await visible_estimate(db, ctx, estimate_id)
    request = await _lock_request(db, ctx, estimate.service_request_id)
    _require_editable(request)
    now = datetime.now(UTC)

    current = (
        await db.execute(
            select(Estimate).where(
                Estimate.organization_id == ctx.organization_id,
                Estimate.service_request_id == request.id,
                Estimate.status.in_(CURRENT_STATUSES),
            )
        )
    ).scalar_one_or_none()
    if current is not None:
        await db.execute(
            update(Estimate)
            .where(Estimate.id == current.id, Estimate.status == current.status)
            .values(status=E.SUPERSEDED)
        )
    moved = await db.execute(
        update(Estimate)
        .where(
            Estimate.id == estimate.id,
            Estimate.organization_id == ctx.organization_id,
            Estimate.status == E.DRAFT,
        )
        .values(
            status=E.AWAITING_APPROVAL,
            submitted_at=now,
            supersedes_id=current.id if current is not None else None,
        )
        .returning(Estimate.id)
    )
    if moved.first() is None:
        raise ConflictError("Only a draft estimate can be submitted", code="ESTIMATE_NOT_DRAFT")

    sla_clock.pause(db, request, now, f"estimate v{estimate.version} awaiting approval")
    notify(
        db,
        ctx.organization_id,
        {request.customer_id},
        NotificationType.ESTIMATE_SUBMITTED,
        f"Estimate v{estimate.version} for '{request.title}' awaits your approval",
        f"Total {estimate.total_tyiyn / 100:.2f} KGS",
        request.id,
    )
    record_audit(
        db,
        action="ESTIMATE_SUBMITTED",
        entity_type="Estimate",
        entity_id=estimate.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"superseded_id": current.id if current else None},
        after={"version": estimate.version, "total_tyiyn": estimate.total_tyiyn},
        ip_address=ctx.ip,
    )
    await db.flush()
    return await _reload(db, estimate.id)


async def decide(
    db: AsyncSession,
    ctx: OrgContext,
    estimate_id: uuid.UUID,
    *,
    approve: bool,
    reason: str | None,
) -> Estimate:
    if ctx.role != Role.CUSTOMER:
        raise ForbiddenError("Only the customer decides on an estimate", "INSUFFICIENT_ROLE")
    estimate = await visible_estimate(db, ctx, estimate_id)
    request = await _lock_request(db, ctx, estimate.service_request_id)
    if request.customer_id != ctx.user_id:
        raise NotFoundError("Estimate")
    if request.status in (S.CLOSED, S.CANCELED, S.COMPLETED):
        raise ConflictError(f"The request is {request.status.value}", code="INVALID_REQUEST_STATE")
    now = datetime.now(UTC)
    target = E.APPROVED if approve else E.REJECTED
    moved = await db.execute(  # EST-03: of two concurrent decisions exactly one matches
        update(Estimate)
        .where(
            Estimate.id == estimate.id,
            Estimate.organization_id == ctx.organization_id,
            Estimate.status == E.AWAITING_APPROVAL,
        )
        .values(
            status=target,
            decided_by_id=ctx.user_id,
            decided_at=now,
            decision_reason=(reason or "").strip() or None,
        )
        .returning(Estimate.id)
    )
    if moved.first() is None:
        raise ConflictError(
            "This estimate version is no longer awaiting approval",
            code="ESTIMATE_NOT_AWAITING_APPROVAL",
        )
    await sla_clock.resume(db, request, now, f"estimate v{estimate.version} {target.value}")
    notify(
        db,
        ctx.organization_id,
        await staff_user_ids(db, ctx.organization_id),
        NotificationType.ESTIMATE_DECISION,
        f"Estimate v{estimate.version} for '{request.title}' was {target.value.lower()}",
        (reason or "").strip(),
        request.id,
    )
    record_audit(
        db,
        action="ESTIMATE_APPROVED" if approve else "ESTIMATE_REJECTED",
        entity_type="Estimate",
        entity_id=estimate.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"status": E.AWAITING_APPROVAL.value},
        after={"status": target.value, "version": estimate.version, "reason": reason},
        ip_address=ctx.ip,
    )
    await db.flush()
    return await _reload(db, estimate.id)


async def withdraw(
    db: AsyncSession, ctx: OrgContext, estimate_id: uuid.UUID, reason: str
) -> Estimate:
    """Retract an awaiting or rejected version without a replacement (EST-04)."""
    estimate = await visible_estimate(db, ctx, estimate_id)
    request = await _lock_request(db, ctx, estimate.service_request_id)
    moved = await db.execute(
        update(Estimate)
        .where(
            Estimate.id == estimate.id,
            Estimate.organization_id == ctx.organization_id,
            Estimate.status.in_((E.AWAITING_APPROVAL, E.REJECTED)),
        )
        .values(status=E.SUPERSEDED)
        .returning(Estimate.id)
    )
    if moved.first() is None:
        raise ConflictError(
            "Only an awaiting or rejected estimate can be withdrawn",
            code="ESTIMATE_NOT_WITHDRAWABLE",
        )
    now = datetime.now(UTC)
    if estimate.status == E.AWAITING_APPROVAL:
        await sla_clock.resume(db, request, now, f"estimate v{estimate.version} withdrawn")
    record_audit(
        db,
        action="ESTIMATE_WITHDRAWN",
        entity_type="Estimate",
        entity_id=estimate.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"status": estimate.status.value},
        after={"status": E.SUPERSEDED.value, "version": estimate.version, "reason": reason},
        ip_address=ctx.ip,
    )
    await db.flush()
    return await _reload(db, estimate.id)


async def _reload(db: AsyncSession, estimate_id: uuid.UUID) -> Estimate:
    return (
        await db.execute(
            select(Estimate)
            .where(Estimate.id == estimate_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
