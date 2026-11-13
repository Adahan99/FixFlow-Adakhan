"""Organization settings, staff roles and audit feed (ORG-01, ORG-04, ORG-05)."""

import uuid
from datetime import date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import delete, func, select

from app.api.deps import DB, Org, OrgContext, require_roles
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.core.security import hash_password
from app.models import (
    AuditEvent,
    Organization,
    OrganizationHoliday,
    OrganizationMembership,
    OrganizationWorkingHours,
    Role,
    User,
)
from app.schemas.common import Page, Pagination
from app.schemas.organization import (
    AuditEventOut,
    HolidayCreate,
    HolidayOut,
    MemberCreate,
    MemberOut,
    MemberUpdate,
    OrganizationOut,
    OrganizationUpdate,
    WorkingHoursInterval,
    WorkingHoursSet,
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
    actor_id: uuid.UUID | None = None,
    date_from: Annotated[date | None, Query(description="local date, inclusive")] = None,
    date_to: Annotated[date | None, Query(description="local date, inclusive")] = None,
):
    """Read-only audit feed of the current organization (ORG-05, REPORT-06)."""
    base = select(AuditEvent).where(AuditEvent.organization_id == ctx.organization_id)
    if action:
        base = base.where(AuditEvent.action == action)
    if entity_type:
        base = base.where(AuditEvent.entity_type == entity_type)
    if actor_id:
        base = base.where(AuditEvent.actor_id == actor_id)
    if date_from or date_to:
        tz = ZoneInfo(
            (
                await db.execute(
                    select(Organization.timezone).where(Organization.id == ctx.organization_id)
                )
            ).scalar_one()
        )
        if date_from:
            base = base.where(
                AuditEvent.created_at >= datetime.combine(date_from, time(), tzinfo=tz)
            )
        if date_to:
            end = datetime.combine(date_to + timedelta(days=1), time(), tzinfo=tz)
            base = base.where(AuditEvent.created_at < end)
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


@router.get("/organization/working-hours", response_model=WorkingHoursSet)
async def get_working_hours(ctx: Org, db: DB):
    """Configured intervals; an empty list means the default Mon-Fri 09:00-18:00 (SLA-01)."""
    rows = (
        await db.execute(
            select(OrganizationWorkingHours)
            .where(OrganizationWorkingHours.organization_id == ctx.organization_id)
            .order_by(OrganizationWorkingHours.weekday, OrganizationWorkingHours.open_time)
        )
    ).scalars()
    return WorkingHoursSet(
        intervals=[
            WorkingHoursInterval(weekday=r.weekday, open_time=r.open_time, close_time=r.close_time)
            for r in rows
        ]
    )


@router.put("/organization/working-hours", response_model=WorkingHoursSet)
async def set_working_hours(data: WorkingHoursSet, ctx: AdminOnly, db: DB):
    """Replaces the weekly schedule atomically. Weekends are simply days without intervals."""
    before = await get_working_hours(ctx, db)
    await db.execute(
        delete(OrganizationWorkingHours).where(
            OrganizationWorkingHours.organization_id == ctx.organization_id
        )
    )
    for iv in data.intervals:
        db.add(
            OrganizationWorkingHours(
                organization_id=ctx.organization_id,
                weekday=iv.weekday,
                open_time=iv.open_time,
                close_time=iv.close_time,
            )
        )
    record_audit(
        db,
        action="WORKING_HOURS_UPDATED",
        entity_type="Organization",
        entity_id=ctx.organization_id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before=before.model_dump(mode="json"),
        after=data.model_dump(mode="json"),
        ip_address=ctx.ip,
    )
    await db.commit()
    return data


@router.get("/organization/holidays", response_model=Page[HolidayOut])
async def list_holidays(ctx: Org, db: DB, pg: Pagination):
    base = select(OrganizationHoliday).where(
        OrganizationHoliday.organization_id == ctx.organization_id
    )
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await db.execute(
            base.order_by(OrganizationHoliday.holiday_date).offset(pg.offset).limit(pg.page_size)
        )
    ).scalars()
    return Page(
        items=[HolidayOut.model_validate(r) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("/organization/holidays", response_model=HolidayOut, status_code=201)
async def add_holiday(data: HolidayCreate, ctx: AdminOnly, db: DB):
    exists = (
        await db.execute(
            select(OrganizationHoliday.id).where(
                OrganizationHoliday.organization_id == ctx.organization_id,
                OrganizationHoliday.holiday_date == data.holiday_date,
            )
        )
    ).first()
    if exists:
        raise ConflictError("This date is already a holiday", "DUPLICATE_RESOURCE")
    holiday = OrganizationHoliday(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        holiday_date=data.holiday_date,
        name=data.name,
    )
    db.add(holiday)
    record_audit(
        db,
        action="HOLIDAY_ADDED",
        entity_type="OrganizationHoliday",
        entity_id=holiday.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after=data.model_dump(mode="json"),
        ip_address=ctx.ip,
    )
    await db.commit()
    return holiday


@router.delete("/organization/holidays/{holiday_id}", status_code=204)
async def remove_holiday(holiday_id: uuid.UUID, ctx: AdminOnly, db: DB):
    holiday = (
        await db.execute(
            select(OrganizationHoliday).where(
                OrganizationHoliday.id == holiday_id,
                OrganizationHoliday.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if holiday is None:
        raise NotFoundError("Holiday")
    await db.delete(holiday)
    record_audit(
        db,
        action="HOLIDAY_REMOVED",
        entity_type="OrganizationHoliday",
        entity_id=holiday.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"holiday_date": holiday.holiday_date, "name": holiday.name},
        ip_address=ctx.ip,
    )
    await db.commit()
    return Response(status_code=204)
