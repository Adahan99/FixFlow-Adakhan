"""Organization settings, staff roles and audit feed (ORG-01, ORG-04, ORG-05)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import DB, Org, OrgContext, require_roles
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.core.security import hash_password
from app.models import AuditEvent, Organization, OrganizationMembership, Role, User
from app.schemas.common import Page, Pagination
from app.schemas.organization import (
    AuditEventOut,
    MemberCreate,
    MemberOut,
    MemberUpdate,
    OrganizationOut,
    OrganizationUpdate,
)
from app.services.audit import record_audit
from app.services.auth import normalize_email

router = APIRouter(tags=["Organization"])
AdminOnly = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN))]
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]


def _member_out(m: OrganizationMembership, u: User) -> MemberOut:
    return MemberOut(
        id=m.id,
        user_id=u.id,
        email=u.email,
        full_name=u.full_name,
        role=m.role,
        is_active=m.is_active,
    )


@router.get("/organization", response_model=OrganizationOut)
async def get_organization(ctx: Org, db: DB):
    org = (
        await db.execute(select(Organization).where(Organization.id == ctx.organization_id))
    ).scalar_one()
    return org


@router.patch("/organization", response_model=OrganizationOut)
async def update_organization(data: OrganizationUpdate, ctx: AdminOnly, db: DB):
    org = (
        await db.execute(select(Organization).where(Organization.id == ctx.organization_id))
    ).scalar_one()
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    before = {k: getattr(org, k) for k in changes}
    for key, value in changes.items():
        setattr(org, key, value)
    if changes:
        record_audit(
            db,
            action="ORGANIZATION_UPDATED",
            entity_type="Organization",
            entity_id=org.id,
            organization_id=org.id,
            actor_id=ctx.user_id,
            before=before,
            after=changes,
            ip_address=ctx.ip,
        )
    await db.commit()
    return org


@router.get("/members", response_model=Page[MemberOut])
async def list_members(ctx: Staff, db: DB, pg: Pagination, role: Role | None = None):
    base = (
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(OrganizationMembership.organization_id == ctx.organization_id)
    )
    if role is not None:
        base = base.where(OrganizationMembership.role == role)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(
            base.order_by(User.full_name, User.id).offset(pg.offset).limit(pg.page_size)
        )
    ).all()
    return Page(
        items=[_member_out(m, u) for m, u in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("/members", response_model=MemberOut, status_code=201)
async def add_member(data: MemberCreate, ctx: AdminOnly, db: DB):
    """Assigns an organization role to an existing account, or creates the account (ORG-04)."""
    email = normalize_email(data.email)
    user = (
        await db.execute(select(User).where(func.lower(User.email) == email))
    ).scalar_one_or_none()
    if user is None:
        if not data.password or not data.full_name:
            raise BusinessRuleError(
                "full_name and password are required to create a new account",
                "ACCOUNT_DETAILS_REQUIRED",
            )
        user = User(
            id=uuid.uuid4(),
            email=email,
            full_name=data.full_name,
            password_hash=hash_password(data.password),
        )
        db.add(user)
        await db.flush()
        record_audit(
            db,
            action="USER_CREATED",
            entity_type="User",
            entity_id=user.id,
            organization_id=ctx.organization_id,
            actor_id=ctx.user_id,
            after={"email": email},
            ip_address=ctx.ip,
        )
    existing = (
        await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("This user is already a member of the organization", "ALREADY_MEMBER")
    membership = OrganizationMembership(
        id=uuid.uuid4(), organization_id=ctx.organization_id, user_id=user.id, role=data.role
    )
    db.add(membership)
    record_audit(
        db,
        action="MEMBER_ADDED",
        entity_type="OrganizationMembership",
        entity_id=membership.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={"user_id": user.id, "role": data.role},
        ip_address=ctx.ip,
    )
    await db.commit()
    return _member_out(membership, user)


@router.patch("/members/{member_id}", response_model=MemberOut)
async def update_member(member_id: uuid.UUID, data: MemberUpdate, ctx: AdminOnly, db: DB):
    row = (
        await db.execute(
            select(OrganizationMembership, User)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                OrganizationMembership.id == member_id,
                OrganizationMembership.organization_id == ctx.organization_id,
            )
            .with_for_update(of=OrganizationMembership)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Member")
    membership, user = row

    new_role = data.role if data.role is not None else membership.role
    new_active = data.is_active if data.is_active is not None else membership.is_active
    losing_admin = (
        membership.role == Role.ORG_ADMIN
        and membership.is_active
        and not (new_role == Role.ORG_ADMIN and new_active)
    )
    if losing_admin:
        other_admins = (
            await db.execute(
                select(func.count()).where(
                    OrganizationMembership.organization_id == ctx.organization_id,
                    OrganizationMembership.role == Role.ORG_ADMIN,
                    OrganizationMembership.is_active,
                    OrganizationMembership.id != membership.id,
                )
            )
        ).scalar_one()
        if other_admins == 0:
            raise ConflictError(
                "The organization must keep at least one active administrator", "LAST_ADMIN"
            )

    if new_role != membership.role:
        record_audit(
            db,
            action="ROLE_CHANGED",
            entity_type="OrganizationMembership",
            entity_id=membership.id,
            organization_id=ctx.organization_id,
            actor_id=ctx.user_id,
            before={"role": membership.role},
            after={"role": new_role},
            ip_address=ctx.ip,
        )
        membership.role = new_role
    if new_active != membership.is_active:
        record_audit(
            db,
            action="MEMBERSHIP_ACTIVATED" if new_active else "MEMBERSHIP_DEACTIVATED",
            entity_type="OrganizationMembership",
            entity_id=membership.id,
            organization_id=ctx.organization_id,
            actor_id=ctx.user_id,
            before={"is_active": membership.is_active},
            after={"is_active": new_active},
            ip_address=ctx.ip,
        )
        membership.is_active = new_active
    await db.commit()
    return _member_out(membership, user)


@router.get("/audit", response_model=Page[AuditEventOut])
async def list_audit_events(
    ctx: AdminOnly,
    db: DB,
    pg: Pagination,
    action: Annotated[str | None, Query(max_length=100)] = None,
    entity_type: Annotated[str | None, Query(max_length=100)] = None,
):
    """Read-only audit feed of the current organization (ORG-05)."""
    base = select(AuditEvent).where(AuditEvent.organization_id == ctx.organization_id)
    if action:
        base = base.where(AuditEvent.action == action)
    if entity_type:
        base = base.where(AuditEvent.entity_type == entity_type)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(
            base.order_by(AuditEvent.created_at.desc(), AuditEvent.id)
            .offset(pg.offset)
            .limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[AuditEventOut.model_validate(r) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )
