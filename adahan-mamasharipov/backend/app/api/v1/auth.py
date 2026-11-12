import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.audit import record_audit_event
from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.models.organization import Organization, OrganizationMembership
from app.models.user import User
from app.schemas.auth import (
    CurrentUserWithMemberships,
    LoginRequest,
    MembershipInfo,
    SwitchOrgRequest,
    Token,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=Token)
async def login(
    credentials: LoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = (
        select(User)
        .where(User.email == credentials.email)
        .options(selectinload(User.memberships))
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    client_ip = request.client.host if request.client else None

    if not user or not verify_password(credentials.password, user.hashed_password):
        # Audit failed login attempt (AUTH-05)
        await record_audit_event(
            session=db,
            organization_id=None,
            action="LOGIN_FAILED",
            target_type="User",
            target_id=credentials.email,
            ip_address=client_ip,
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated",
        )

    # Pick default active organization if available
    active_org_id = None
    active_role = None
    if user.memberships:
        active_membership = next((m for m in user.memberships if m.is_active), None)
        if active_membership:
            active_org_id = active_membership.organization_id
            active_role = active_membership.role.value

    token = create_access_token(
        subject=str(user.id),
        organization_id=str(active_org_id) if active_org_id else None,
        role=active_role,
    )

    await record_audit_event(
        session=db,
        organization_id=active_org_id,
        user_id=user.id,
        action="LOGIN_SUCCESS",
        target_type="User",
        target_id=str(user.id),
        ip_address=client_ip,
    )
    await db.commit()

    return Token(
        access_token=token,
        active_organization_id=active_org_id,
        role=active_role,
    )


@router.get("/me", response_model=CurrentUserWithMemberships)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = (
        select(OrganizationMembership)
        .where(OrganizationMembership.user_id == current_user.id)
        .options(selectinload(OrganizationMembership.organization))
    )
    result = await db.execute(stmt)
    memberships = result.scalars().all()

    membership_infos = [
        MembershipInfo(
            organization_id=m.organization_id,
            organization_name=m.organization.name if m.organization else "",
            role=m.role.value,
            is_active=m.is_active,
        )
        for m in memberships
    ]

    active_membership = next((m for m in memberships if m.is_active), None)

    return CurrentUserWithMemberships(
        user=UserResponse.model_validate(current_user),
        active_organization_id=active_membership.organization_id if active_membership else None,
        active_role=active_membership.role.value if active_membership else None,
        memberships=membership_infos,
    )


@router.post("/switch-org", response_model=Token)
async def switch_organization(
    data: SwitchOrgRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Explicitly switch active organization context with server-side validation (AUTH-03)."""
    stmt = select(OrganizationMembership).where(
        OrganizationMembership.user_id == current_user.id,
        OrganizationMembership.organization_id == data.organization_id,
        OrganizationMembership.is_active == True,
    )
    res = await db.execute(stmt)
    membership = res.scalar_one_or_none()
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User does not have an active membership in the requested organization",
        )

    token = create_access_token(
        subject=str(current_user.id),
        organization_id=str(membership.organization_id),
        role=membership.role.value,
    )

    return Token(
        access_token=token,
        active_organization_id=membership.organization_id,
        role=membership.role.value,
    )

