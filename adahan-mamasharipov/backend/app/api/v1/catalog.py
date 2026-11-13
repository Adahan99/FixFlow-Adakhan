"""Reference data: properties, equipment, categories, skills (ORG-03, ASSET-01..05)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select

from app.api.deps import DB, Org, OrgContext, require_roles
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import (
    Asset,
    AssetServiceHistory,
    CategoryRequiredSkill,
    OrganizationMembership,
    Property,
    PropertyCustomer,
    ServiceCategory,
    ServiceRequest,
    Skill,
)
from app.models.enums import AssetStatus, RequestStatus, Role
from app.schemas.common import Page, Pagination
from app.schemas.organization import (
    AssetCreate,
    AssetDetail,
    AssetHistoryOut,
    AssetOpenRequest,
    AssetOut,
    AssetUpdate,
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    PropertyCreate,
    PropertyOut,
    PropertyUpdate,
    SkillBrief,
    SkillCreate,
    SkillOut,
)
from app.services.audit import record_audit
from app.services.idempotency import run_idempotent

router = APIRouter(tags=["Catalog"])
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]
AdminOnly = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN))]
Readers = Annotated[
    OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER, Role.CUSTOMER))
]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
_STAFF = (Role.ORG_ADMIN, Role.DISPATCHER)
_OPEN_STATUSES = [
    s
    for s in RequestStatus
    if s not in (RequestStatus.CLOSED, RequestStatus.CANCELED, RequestStatus.COMPLETED)
]


# ---------------------------------------------------------------- properties ---------------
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


async def _validate_customers(db, ctx: OrgContext, customer_ids: list[uuid.UUID]) -> None:
    if not customer_ids:
        return
    valid = set(
        (
            await db.execute(
                select(OrganizationMembership.user_id).where(
                    OrganizationMembership.organization_id == ctx.organization_id,
                    OrganizationMembership.role == Role.CUSTOMER,
                    OrganizationMembership.is_active,
                    OrganizationMembership.user_id.in_(customer_ids),
                )
            )
        ).scalars()
    )
    unknown = set(customer_ids) - valid
    if unknown:
        raise BusinessRuleError(
            "Some customer_ids are not active customers of this organization",
            "INVALID_CUSTOMER",
            {"customer_ids": sorted(str(u) for u in unknown)},
        )


@router.get("/properties", response_model=Page[PropertyOut])
async def list_properties(ctx: Readers, db: DB, pg: Pagination):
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
async def get_property(property_id: uuid.UUID, ctx: Readers, db: DB):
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
        await _validate_customers(db, ctx, data.customer_ids)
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
                    organization_id=ctx.organization_id, property_id=prop.id, user_id=customer_id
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


@router.patch("/properties/{property_id}", response_model=PropertyOut)
async def update_property(property_id: uuid.UUID, data: PropertyUpdate, ctx: Staff, db: DB):
    prop = (
        await db.execute(
            select(Property)
            .where(Property.id == property_id, Property.organization_id == ctx.organization_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if prop is None:
        raise NotFoundError("Property")
    changes = data.model_dump(exclude_unset=True, exclude={"customer_ids"})
    before = {k: getattr(prop, k) for k in changes}
    for key, value in changes.items():
        if value is None and key != "contact_instructions":
            continue
        setattr(prop, key, value if value is not None else "")
    after = dict(changes)
    if data.customer_ids is not None:
        await _validate_customers(db, ctx, data.customer_ids)
        current = set(
            (
                await db.execute(
                    select(PropertyCustomer.user_id).where(
                        PropertyCustomer.organization_id == ctx.organization_id,
                        PropertyCustomer.property_id == prop.id,
                    )
                )
            ).scalars()
        )
        wanted = set(data.customer_ids)
        if current != wanted:
            await db.execute(
                delete(PropertyCustomer).where(
                    PropertyCustomer.organization_id == ctx.organization_id,
                    PropertyCustomer.property_id == prop.id,
                    PropertyCustomer.user_id.in_(current - wanted),
                )
            )
            for user_id in wanted - current:
                db.add(
                    PropertyCustomer(
                        organization_id=ctx.organization_id, property_id=prop.id, user_id=user_id
                    )
                )
            before["customer_ids"], after["customer_ids"] = (
                sorted(map(str, current)),
                sorted(map(str, wanted)),
            )
    record_audit(
        db,
        action="PROPERTY_UPDATED",
        entity_type="Property",
        entity_id=prop.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before,
        after=after,
        ip_address=ctx.ip,
    )
    await db.commit()
    return prop


# ---------------------------------------------------------------- skills -------------------
@router.get("/skills", response_model=Page[SkillOut])
async def list_skills(ctx: Staff, db: DB, pg: Pagination):
    base = select(Skill).where(Skill.organization_id == ctx.organization_id)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(base.order_by(Skill.name).offset(pg.offset).limit(pg.page_size))
    ).scalars()
    return Page(
        items=[SkillOut.model_validate(r) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("/skills", response_model=SkillOut, status_code=201)
async def create_skill(data: SkillCreate, ctx: AdminOnly, db: DB):
    exists = (
        await db.execute(
            select(Skill.id).where(
                Skill.organization_id == ctx.organization_id,
                func.lower(Skill.name) == data.name.strip().lower(),
            )
        )
    ).first()
    if exists:
        raise ConflictError("A skill with this name already exists", "DUPLICATE_RESOURCE")
    skill = Skill(id=uuid.uuid4(), organization_id=ctx.organization_id, name=data.name.strip())
    db.add(skill)
    record_audit(
        db,
        action="SKILL_CREATED",
        entity_type="Skill",
        entity_id=skill.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={"name": skill.name},
        ip_address=ctx.ip,
    )
    await db.commit()
    return skill


# ---------------------------------------------------------------- categories ---------------
async def _category_outs(
    db, org: uuid.UUID, categories: list[ServiceCategory]
) -> list[CategoryOut]:
    ids = [c.id for c in categories]
    skills: dict[uuid.UUID, list[SkillBrief]] = {c: [] for c in ids}
    if ids:
        rows = (
            await db.execute(
                select(CategoryRequiredSkill.category_id, Skill)
                .join(
                    Skill,
                    (Skill.id == CategoryRequiredSkill.skill_id)
                    & (Skill.organization_id == CategoryRequiredSkill.organization_id),
                )
                .where(
                    CategoryRequiredSkill.organization_id == org,
                    CategoryRequiredSkill.category_id.in_(ids),
                )
                .order_by(Skill.name)
            )
        ).all()
        for category_id, skill in rows:
            skills[category_id].append(SkillBrief.model_validate(skill))
    return [
        CategoryOut(
            id=c.id,
            name=c.name,
            description=c.description,
            standard_duration_minutes=c.standard_duration_minutes,
            is_active=c.is_active,
            required_skills=skills[c.id],
        )
        for c in categories
    ]


async def _check_skills(db, org: uuid.UUID, skill_ids: list[uuid.UUID]) -> None:
    if not skill_ids:
        return
    found = set(
        (
            await db.execute(
                select(Skill.id).where(
                    Skill.organization_id == org, Skill.is_active, Skill.id.in_(skill_ids)
                )
            )
        ).scalars()
    )
    if found != set(skill_ids):
        raise BusinessRuleError("Some skill_ids do not exist or are inactive", "INVALID_SKILL")


@router.get("/categories", response_model=Page[CategoryOut])
async def list_categories(ctx: Org, db: DB, pg: Pagination, include_inactive: bool = False):
    base = select(ServiceCategory).where(ServiceCategory.organization_id == ctx.organization_id)
    # Disabled categories stay in history but are unavailable for new requests (ORG-03).
    if not (include_inactive and ctx.role in _STAFF):
        base = base.where(ServiceCategory.is_active)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = list(
        (
            await db.execute(
                base.order_by(ServiceCategory.name).offset(pg.offset).limit(pg.page_size)
            )
        ).scalars()
    )
    return Page(
        items=await _category_outs(db, ctx.organization_id, rows),
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("/categories", response_model=CategoryOut, status_code=201)
async def create_category(data: CategoryCreate, ctx: AdminOnly, db: DB):
    await _check_skills(db, ctx.organization_id, data.required_skill_ids)
    category = ServiceCategory(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        name=data.name.strip(),
        description=data.description,
        standard_duration_minutes=data.standard_duration_minutes,
    )
    db.add(category)
    await db.flush()
    for skill_id in dict.fromkeys(data.required_skill_ids):
        db.add(
            CategoryRequiredSkill(
                organization_id=ctx.organization_id, category_id=category.id, skill_id=skill_id
            )
        )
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
    return (await _category_outs(db, ctx.organization_id, [category]))[0]


@router.patch("/categories/{category_id}", response_model=CategoryOut)
async def update_category(category_id: uuid.UUID, data: CategoryUpdate, ctx: AdminOnly, db: DB):
    category = (
        await db.execute(
            select(ServiceCategory)
            .where(
                ServiceCategory.id == category_id,
                ServiceCategory.organization_id == ctx.organization_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if category is None:
        raise NotFoundError("Category")
    changes = data.model_dump(exclude_unset=True, exclude_none=True, exclude={"required_skill_ids"})
    before = {k: getattr(category, k) for k in changes}
    for key, value in changes.items():
        setattr(category, key, value)
    after = dict(changes)
    if data.required_skill_ids is not None:
        await _check_skills(db, ctx.organization_id, data.required_skill_ids)
        before["required_skill_ids"] = sorted(
            str(s)
            for s in (
                await db.execute(
                    select(CategoryRequiredSkill.skill_id).where(
                        CategoryRequiredSkill.organization_id == ctx.organization_id,
                        CategoryRequiredSkill.category_id == category.id,
                    )
                )
            ).scalars()
        )
        await db.execute(
            delete(CategoryRequiredSkill).where(
                CategoryRequiredSkill.organization_id == ctx.organization_id,
                CategoryRequiredSkill.category_id == category.id,
            )
        )
        for skill_id in dict.fromkeys(data.required_skill_ids):
            db.add(
                CategoryRequiredSkill(
                    organization_id=ctx.organization_id, category_id=category.id, skill_id=skill_id
                )
            )
        after["required_skill_ids"] = sorted(str(s) for s in set(data.required_skill_ids))
    record_audit(
        db,
        action="CATEGORY_UPDATED",
        entity_type="ServiceCategory",
        entity_id=category.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before,
        after=after,
        ip_address=ctx.ip,
    )
    await db.commit()
    return (await _category_outs(db, ctx.organization_id, [category]))[0]


# ---------------------------------------------------------------- equipment ----------------
def _asset_scope(ctx: OrgContext):
    stmt = select(Asset).where(Asset.organization_id == ctx.organization_id)
    if ctx.role == Role.CUSTOMER:
        stmt = stmt.where(
            Asset.property_id.in_(
                select(PropertyCustomer.property_id).where(
                    PropertyCustomer.organization_id == ctx.organization_id,
                    PropertyCustomer.user_id == ctx.user_id,
                )
            )
        )
    return stmt


@router.get("/assets", response_model=Page[AssetOut])
async def list_assets(
    ctx: Readers,
    db: DB,
    pg: Pagination,
    property_id: uuid.UUID | None = None,
    status: AssetStatus | None = None,
):
    base = _asset_scope(ctx)
    if property_id:
        base = base.where(Asset.property_id == property_id)
    if status:
        base = base.where(Asset.status == status)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(base.order_by(Asset.code).offset(pg.offset).limit(pg.page_size))
    ).scalars()
    return Page(
        items=[AssetOut.model_validate(r) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("/assets", response_model=AssetOut, status_code=201)
async def create_asset(data: AssetCreate, ctx: Staff, db: DB):
    prop = (
        await db.execute(
            select(Property.id).where(
                Property.id == data.property_id,
                Property.organization_id == ctx.organization_id,
                Property.is_active,
            )
        )
    ).scalar_one_or_none()
    if prop is None:
        raise BusinessRuleError("Property does not exist or is not active", "INVALID_PROPERTY")
    duplicate = (
        await db.execute(
            select(Asset.id).where(
                Asset.organization_id == ctx.organization_id, Asset.code == data.code
            )
        )
    ).first()
    if duplicate:
        raise ConflictError(
            "Equipment code must be unique in the organization", "ASSET_CODE_EXISTS"
        )
    asset = Asset(id=uuid.uuid4(), organization_id=ctx.organization_id, **data.model_dump())
    db.add(asset)
    record_audit(
        db,
        action="ASSET_CREATED",
        entity_type="Asset",
        entity_id=asset.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after=data.model_dump(),
        ip_address=ctx.ip,
    )
    await db.commit()
    return asset


@router.get("/assets/{asset_id}", response_model=AssetDetail)
async def get_asset(asset_id: uuid.UUID, ctx: Readers, db: DB):
    """Equipment page: open work, last completed service and service history (ASSET-04/05)."""
    asset = (await db.execute(_asset_scope(ctx).where(Asset.id == asset_id))).scalar_one_or_none()
    if asset is None:
        raise NotFoundError("Equipment")
    org = ctx.organization_id
    open_stmt = select(ServiceRequest.id, ServiceRequest.title, ServiceRequest.status).where(
        ServiceRequest.organization_id == org,
        ServiceRequest.asset_id == asset.id,
        ServiceRequest.status.in_(_OPEN_STATUSES),
    )
    if ctx.role == Role.CUSTOMER:
        open_stmt = open_stmt.where(ServiceRequest.customer_id == ctx.user_id)
    open_rows = (await db.execute(open_stmt.order_by(ServiceRequest.created_at))).all()
    history = list(
        (
            await db.execute(
                select(AssetServiceHistory)
                .where(
                    AssetServiceHistory.organization_id == org,
                    AssetServiceHistory.asset_id == asset.id,
                )
                .order_by(AssetServiceHistory.occurred_at.desc())
            )
        ).scalars()
    )
    last = max(
        (h.occurred_at for h in history if h.event_type == "SERVICE_COMPLETED"), default=None
    )
    return AssetDetail(
        **AssetOut.model_validate(asset).model_dump(),
        open_requests=[AssetOpenRequest(id=i, title=t, status=s.value) for i, t, s in open_rows],
        last_completed_at=last,
        history=[AssetHistoryOut.model_validate(h) for h in history],
    )


@router.patch("/assets/{asset_id}", response_model=AssetOut)
async def update_asset(asset_id: uuid.UUID, data: AssetUpdate, ctx: Staff, db: DB):
    asset = (
        await db.execute(
            select(Asset)
            .where(Asset.id == asset_id, Asset.organization_id == ctx.organization_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if asset is None:
        raise NotFoundError("Equipment")
    if asset.status == AssetStatus.RETIRED:  # history is kept, the record is frozen (ASSET-04)
        raise ConflictError("Retired equipment cannot be modified", "ASSET_RETIRED")
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    before = {k: getattr(asset, k) for k in changes}
    for key, value in changes.items():
        setattr(asset, key, value)
    record_audit(
        db,
        action="ASSET_RETIRED" if changes.get("status") == AssetStatus.RETIRED else "ASSET_UPDATED",
        entity_type="Asset",
        entity_id=asset.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before,
        after=changes,
        ip_address=ctx.ip,
    )
    await db.commit()
    return asset
