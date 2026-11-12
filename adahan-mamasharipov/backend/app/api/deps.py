import uuid
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.organization import OrganizationMembership, RoleEnum
from app.models.user import User

security_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    token_auth: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if not token_auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required",
        )
    payload = decode_access_token(token_auth.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        )
    try:
        user_uuid = uuid.UUID(payload["sub"])
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
        ) from None

    stmt = select(User).where(User.id == user_uuid, User.is_active)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or account is deactivated",
        )
    return user


async def get_current_membership(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_organization_id: Annotated[str | None, Header()] = None,
) -> OrganizationMembership:
    """Enforces multi-tenancy: every protected request must execute in explicit active organization (ROLE-02, AUTH-03)."""
    if not x_organization_id:
        # Check if user has exactly one membership
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.user_id == current_user.id, OrganizationMembership.is_active
        )
        res = await db.execute(stmt)
        memberships = res.scalars().all()
        if len(memberships) == 1:
            return memberships[0]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Header 'X-Organization-ID' is required to specify target organization context",
        )

    try:
        org_uuid = uuid.UUID(x_organization_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid organization ID format in header",
        ) from None

    stmt = select(OrganizationMembership).where(
        OrganizationMembership.organization_id == org_uuid,
        OrganizationMembership.user_id == current_user.id,
        OrganizationMembership.is_active,
    )
    res = await db.execute(stmt)
    membership = res.scalar_one_or_none()
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not an active member of the specified organization",
        )
    return membership


def require_roles(*allowed_roles: RoleEnum):
    def role_checker(
        membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    ):
        if membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation requires one of roles: {[r.value for r in allowed_roles]}, current: {membership.role.value}",
            )
        return membership

    return role_checker
