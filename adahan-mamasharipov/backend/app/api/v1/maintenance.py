"""Maintenance plans: CRUD, next occurrence, generated history, on-demand generation (PM-01..05)."""

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DB, OrgContext, require_roles
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import Asset, MaintenancePlan, ServiceCategory, ServiceRequest
from app.models.enums import AssetStatus, Priority, Recurrence, RequestStatus, Role
from app.schemas.common import Page, Pagination
from app.services import maintenance as svc
from app.services.audit import record_audit

router = APIRouter(prefix="/maintenance-plans", tags=["Maintenance plans"])
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]


class PlanCreate(BaseModel):
    asset_id: uuid.UUID
    category_id: uuid.UUID
    title: str = Field(min_length=5, max_length=120)
    description: str = Field(default="", max_length=3000)
    priority: Priority = Priority.NORMAL
    first_date: date
    recurrence: Recurrence


class PlanUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=5, max_length=120)
    description: str | None = Field(default=None, max_length=3000)
    priority: Priority | None = None
    is_active: bool | None = None


class GeneratedRequest(BaseModel):
    id: uuid.UUID
    occurrence_date: date
    status: RequestStatus
    created_at: datetime


class PlanOut(BaseModel):
    id: uuid.UUID
    asset_id: uuid.UUID
    category_id: uuid.UUID
    title: str
    description: str
    priority: Priority
    first_date: date
    recurrence: Recurrence
    is_active: bool
    last_generated: date | None
    next_occurrence: date | None
    history: list[GeneratedRequest] = []


class GenerateOut(BaseModel):
    created: int


async def _out(db: AsyncSession, plan: MaintenancePlan, with_history: bool = False) -> PlanOut:
    last = (await svc.last_generated(db, [plan.id])).get(plan.id)
    asset_status = (
        await db.execute(select(Asset.status).where(Asset.id == plan.asset_id))
    ).scalar_one()
    generating = plan.is_active and asset_status == AssetStatus.ACTIVE
    history: list[GeneratedRequest] = []
    if with_history:
        rows = await db.execute(
            select(ServiceRequest)
            .where(
                ServiceRequest.organization_id == plan.organization_id,
                ServiceRequest.maintenance_plan_id == plan.id,
            )
            .order_by(ServiceRequest.maintenance_event_date.desc())
            .limit(100)
        )
        history = [
            GeneratedRequest(id=r.id, occurrence_date=day, status=r.status, created_at=r.created_at)
            for r in rows.scalars()
            if (day := r.maintenance_event_date) is not None
        ]
    return PlanOut(
        id=plan.id,
        asset_id=plan.asset_id,
        category_id=plan.category_id,
        title=plan.title,
        description=plan.description,
        priority=plan.priority,
        first_date=plan.first_date,
        recurrence=plan.recurrence,
        is_active=plan.is_active,
        last_generated=last,
        next_occurrence=svc.next_occurrence(plan, last) if generating else None,
        history=history,
    )


async def _get(db: AsyncSession, ctx: OrgContext, plan_id: uuid.UUID) -> MaintenancePlan:
    plan = (
        await db.execute(
            select(MaintenancePlan).where(
                MaintenancePlan.id == plan_id,
                MaintenancePlan.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise NotFoundError("Maintenance plan")
    return plan


@router.get("", response_model=Page[PlanOut])
async def list_plans(
    ctx: Staff,
    db: DB,
    pg: Pagination,
    asset_id: uuid.UUID | None = None,
    active: bool | None = None,
):
    stmt = select(MaintenancePlan).where(MaintenancePlan.organization_id == ctx.organization_id)
    if asset_id:
        stmt = stmt.where(MaintenancePlan.asset_id == asset_id)
    if active is not None:
        stmt = stmt.where(MaintenancePlan.is_active == active)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (
        await db.execute(
            stmt.order_by(MaintenancePlan.title, MaintenancePlan.id)
            .offset(pg.offset)
            .limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[await _out(db, p) for p in rows], total=total, page=pg.page, page_size=pg.page_size
    )


@router.post("", response_model=PlanOut, status_code=201)
async def create_plan(data: PlanCreate, ctx: Staff, db: DB):
    asset_status = (
        await db.execute(
            select(Asset.status).where(
                Asset.id == data.asset_id, Asset.organization_id == ctx.organization_id
            )
        )
    ).scalar_one_or_none()
    if asset_status is None:
        raise NotFoundError("Asset")
    if asset_status != AssetStatus.ACTIVE:  # PM-01, ASSET-04
        raise BusinessRuleError(
            "Plans can only be created for ACTIVE equipment", "ASSET_NOT_ACTIVE"
        )
    category_ok = (
        await db.execute(
            select(ServiceCategory.id).where(
                ServiceCategory.id == data.category_id,
                ServiceCategory.organization_id == ctx.organization_id,
                ServiceCategory.is_active,
            )
        )
    ).first()
    if category_ok is None:
        raise BusinessRuleError("Category does not exist or is not active", "INVALID_CATEGORY")
    plan = MaintenancePlan(
        organization_id=ctx.organization_id,
        asset_id=data.asset_id,
        category_id=data.category_id,
        title=data.title.strip(),
        description=data.description.strip(),
        priority=data.priority,
        first_date=data.first_date,
        recurrence=data.recurrence,
        created_by_id=ctx.user_id,
    )
    db.add(plan)
    await db.flush()
    record_audit(
        db,
        action="MAINTENANCE_PLAN_CREATED",
        entity_type="MaintenancePlan",
        entity_id=plan.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after=data.model_dump(mode="json"),
        ip_address=ctx.ip,
    )
    out = await _out(db, plan)
    await db.commit()
    return out


@router.get("/{plan_id}", response_model=PlanOut)
async def get_plan(plan_id: uuid.UUID, ctx: Staff, db: DB):
    return await _out(db, await _get(db, ctx, plan_id), with_history=True)


@router.patch("/{plan_id}", response_model=PlanOut)
async def update_plan(plan_id: uuid.UUID, data: PlanUpdate, ctx: Staff, db: DB):
    """Disabling stops future generation; past requests stay (PM-04)."""
    plan = await _get(db, ctx, plan_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    before = {k: getattr(plan, k) for k in changes}
    for key, value in changes.items():
        setattr(plan, key, value.strip() if isinstance(value, str) else value)
    record_audit(
        db,
        action="MAINTENANCE_PLAN_UPDATED",
        entity_type="MaintenancePlan",
        entity_id=plan.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before,
        after=changes,
        ip_address=ctx.ip,
    )
    await db.flush()
    out = await _out(db, plan, with_history=True)
    await db.commit()
    return out


@router.delete("/{plan_id}", status_code=204)
async def delete_plan(plan_id: uuid.UUID, ctx: Staff, db: DB):
    """Only a plan that never generated a request can be deleted; otherwise disable it (PM-04)."""
    plan = await _get(db, ctx, plan_id)
    used = (
        await db.execute(
            select(ServiceRequest.id)
            .where(
                ServiceRequest.organization_id == ctx.organization_id,
                ServiceRequest.maintenance_plan_id == plan.id,
            )
            .limit(1)
        )
    ).first()
    if used is not None:
        raise ConflictError(
            "The plan already generated requests; disable it instead", "PLAN_HAS_HISTORY"
        )
    record_audit(
        db,
        action="MAINTENANCE_PLAN_DELETED",
        entity_type="MaintenancePlan",
        entity_id=plan.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"title": plan.title, "asset_id": plan.asset_id},
        ip_address=ctx.ip,
    )
    await db.delete(plan)
    await db.commit()


@router.post("/generate", response_model=GenerateOut)
async def generate_now(as_of: date, ctx: Staff, db: DB):
    """Same generator as ``python -m app.cli generate-maintenance``, limited to this organization."""
    return GenerateOut(created=await svc.generate(db, as_of, ctx.organization_id))
