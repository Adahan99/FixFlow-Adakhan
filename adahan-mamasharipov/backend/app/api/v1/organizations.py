from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_membership, require_roles
from app.core.audit import record_audit_event
from app.core.database import get_db
from app.models.organization import Organization, OrganizationMembership, RoleEnum
from app.models.user import User
from app.schemas.organization import MembershipCreate, MembershipResponse, MembershipUpdate, OrganizationResponse, OrganizationUpdate

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.get("/current", response_model=OrganizationResponse)
async def get_current_organization(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(Organization).where(Organization.id == membership.organization_id)
    org = (await db.execute(stmt)).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return OrganizationResponse.model_validate(org)


@router.put("/current", response_model=OrganizationResponse)
async def update_organization_settings(
    update_data: OrganizationUpdate,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(Organization).where(Organization.id == membership.organization_id)
    org = (await db.execute(stmt)).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    before = {"name": org.name, "timezone": org.timezone, "business_hours": org.business_hours}
    for field, val in update_data.model_dump(exclude_unset=True).items():
        setattr(org, field, val)
    after = {"name": org.name, "timezone": org.timezone, "business_hours": org.business_hours}

    await record_audit_event(
        session=db,
        organization_id=org.id,
        user_id=membership.user_id,
        action="UPDATE_ORGANIZATION_SETTINGS",
        target_type="Organization",
        target_id=str(org.id),
        changes_before=before,
        changes_after=after,
    )
    await db.commit()
    await db.refresh(org)
    return OrganizationResponse.model_validate(org)


@router.get("/members", response_model=list[MembershipResponse])
async def list_organization_members(
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN, RoleEnum.DISPATCHER))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(OrganizationMembership).where(
        OrganizationMembership.organization_id == membership.organization_id
    )
    res = await db.execute(stmt)
    return [MembershipResponse.model_validate(m) for m in res.scalars().all()]


@router.post("/members", response_model=MembershipResponse)
async def add_organization_member(
    data: MembershipCreate,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    new_mem = OrganizationMembership(
        organization_id=membership.organization_id,
        user_id=data.user_id,
        role=data.role,
        is_active=True,
    )
    db.add(new_mem)
    await record_audit_event(
        session=db,
        organization_id=membership.organization_id,
        user_id=membership.user_id,
        action="ADD_MEMBER",
        target_type="OrganizationMembership",
        target_id=str(data.user_id),
        changes_after={"role": data.role.value},
    )
    await db.commit()
    await db.refresh(new_mem)
    return MembershipResponse.model_validate(new_mem)

