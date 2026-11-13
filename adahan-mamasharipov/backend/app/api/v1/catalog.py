"""Properties and service categories: org-scoped, ownership-aware (ASSET-01/03, ORG-03)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.api.deps import DB, Org, OrgContext, require_roles
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.models import (
    OrganizationMembership,
    Property,
    PropertyCustomer,
    Role,
    ServiceCategory,
)
from app.schemas.common import Page, Pagination
from app.schemas.organization import CategoryCreate, CategoryOut, PropertyCreate, PropertyOut
from app.services.audit import record_audit
from app.services.idempotency import run_idempotent

router = APIRouter(tags=["Catalog"])
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]
AdminOnly = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN))]
PropertyReaders = Annotated[
    OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER, Role.CUSTOMER))
]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


def _property_scope(ctx: OrgContext):
    stmt = select(Property).where(Property.organization_id == ctx.organization_id)
    if ctx.role == Role.CUSTOMER:  # customers only see properties linked to them (ROLE-03)
        stmt = stmt.where(
            Property.id.in_(
                select(PropertyCustomer.property_id).where(
                    PropertyCustomer.organization_id == ctx.organization_id,
                    PropertyCustomer.user_id == ctx.user_id,
                )
            )
        )
    return stmt


@router.get("/properties", response_model=Page[PropertyOut])
async def list_properties(ctx: PropertyReaders, db: DB, pg: Pagination):
    base = _property_scope(ctx)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(
            base.order_by(Property.name, Property.id).offset(pg.offset).limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[PropertyOut.model_validate(r) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.get("/properties/{property_id}", response_model=PropertyOut)
async def get_property(property_id: uuid.UUID, ctx: PropertyReaders, db: DB):
    prop = (
        await db.execute(_property_scope(ctx).where(Property.id == property_id))
    ).scalar_one_or_none()
    if prop is None:  # same answer for "missing" and "belongs to someone else"
        raise NotFoundError("Property")
    return prop


@router.post("/properties", response_model=PropertyOut, status_code=201)
async def create_property(
    data: PropertyCreate, ctx: Staff, db: DB, idempotency_key: IdempotencyKeyHeader = None
):
    """Creates a property. Supports ``Idempotency-Key`` (API-03)."""

    async def execute() -> tuple[int, dict]:
        if data.customer_ids:
            valid = set(
                (
                    await db.execute(
                        select(OrganizationMembership.user_id).where(
                            OrganizationMembership.organization_id == ctx.organization_id,
                            OrganizationMembership.role == Role.CUSTOMER,
                            OrganizationMembership.is_active,
                            OrganizationMembership.user_id.in_(data.customer_ids),
                        )
                    )
                ).scalars()
            )
            unknown = set(data.customer_ids) - valid
            if unknown:
                raise BusinessRuleError(
                    "Some customer_ids are not active customers of this organization",
                    "INVALID_CUSTOMER",
                    {"customer_ids": sorted(str(u) for u in unknown)},
                )
        prop = Property(
            id=uuid.uuid4(),
            organization_id=ctx.organization_id,
            name=data.name,
            address=data.address,
            contact_instructions=data.contact_instructions,
            created_by_id=ctx.user_id,
        )
        db.add(prop)
        await db.flush()
        for customer_id in data.customer_ids:
            db.add(
                PropertyCustomer(
                    organization_id=ctx.organization_id,
                    property_id=prop.id,
                    user_id=customer_id,
                )
            )
        record_audit(
            db,
            action="PROPERTY_CREATED",
            entity_type="Property",
            entity_id=prop.id,
            organization_id=ctx.organization_id,
            actor_id=ctx.user_id,
            after=data.model_dump(),
            ip_address=ctx.ip,
        )
        await db.flush()
        return 201, PropertyOut.model_validate(prop).model_dump(mode="json")

    result = await run_idempotent(
        db,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        scope="properties.create",
        key=idempotency_key,
        payload=data.model_dump(mode="json"),
        execute=execute,
    )
    return JSONResponse(
        result.body,
        status_code=result.status_code,
        headers={"Idempotent-Replayed": "true"} if result.replayed else None,
    )


@router.get("/categories", response_model=Page[CategoryOut])
async def list_categories(ctx: Org, db: DB, pg: Pagination, include_inactive: bool = False):
    base = select(ServiceCategory).where(ServiceCategory.organization_id == ctx.organization_id)
    # Disabled categories stay in history but are unavailable for new requests (ORG-03).
    if not (include_inactive and ctx.role in (Role.ORG_ADMIN, Role.DISPATCHER)):
        base = base.where(ServiceCategory.is_active)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(base.order_by(ServiceCategory.name).offset(pg.offset).limit(pg.page_size))
    ).scalars()
    return Page(
        items=[CategoryOut.model_validate(r) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("/categories", response_model=CategoryOut, status_code=201)
async def create_category(data: CategoryCreate, ctx: AdminOnly, db: DB):
    category = ServiceCategory(
        id=uuid.uuid4(), organization_id=ctx.organization_id, **data.model_dump()
    )
    db.add(category)
    record_audit(
        db,
        action="CATEGORY_CREATED",
        entity_type="ServiceCategory",
        entity_id=category.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after=data.model_dump(),
        ip_address=ctx.ip,
    )
    await db.commit()
    return category
