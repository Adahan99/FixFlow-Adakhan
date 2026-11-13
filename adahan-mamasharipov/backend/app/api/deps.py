"""Request context: authentication and explicit organization scoping (AUTH-03, ROLE-02/04)."""

import uuid
from dataclasses import dataclass, field
from typing import Annotated

import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import BusinessRuleError, ForbiddenError, UnauthenticatedError
from app.core.security import decode_access_token
from app.models import AuthSession, Organization, OrganizationMembership, Role, User

bearer_scheme = HTTPBearer(auto_error=False)
DB = Annotated[AsyncSession, Depends(get_db)]


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: AuthSession
    ip: str | None


@dataclass(frozen=True)
class OrgContext:
    user: User
    session: AuthSession
    membership: OrganizationMembership
    ip: str | None
    # Plain-value snapshots: a rollback expires the ORM objects above, and reading an expired
    # attribute from async code raises MissingGreenlet (e.g. after a lost duplicate insert).
    organization_id: uuid.UUID = field(init=False)
    role: Role = field(init=False)
    user_id: uuid.UUID = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "organization_id", self.membership.organization_id)
        object.__setattr__(self, "role", self.membership.role)
        object.__setattr__(self, "user_id", self.user.id)


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def get_auth(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DB,
) -> AuthContext:
    """Valid JWT + live (unrevoked, unexpired) session + active user, checked on every request."""
    if credentials is None:
        raise UnauthenticatedError("Authentication required")
    try:
        claims = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(claims["sub"])
        session_id = uuid.UUID(claims["sid"])
    except jwt.ExpiredSignatureError:
        raise UnauthenticatedError("Access token has expired", "TOKEN_EXPIRED") from None
    except (jwt.PyJWTError, ValueError, KeyError):
        raise UnauthenticatedError("Invalid access token", "INVALID_TOKEN") from None

    row = (
        await db.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(
                AuthSession.id == session_id,
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > func.now(),
                User.is_active,
            )
        )
    ).one_or_none()
    if row is None:
        raise UnauthenticatedError("Session is no longer valid", "SESSION_INVALID")
    return AuthContext(user=row[1], session=row[0], ip=client_ip(request))


Auth = Annotated[AuthContext, Depends(get_auth)]


async def get_org_context(
    auth: Auth,
    db: DB,
    x_organization_id: Annotated[str | None, Header(alias="X-Organization-Id")] = None,
) -> OrgContext:
    """The single place where organization scope is established for a protected request."""
    if not x_organization_id:
        raise BusinessRuleError(
            "Header X-Organization-Id is required", code="ORGANIZATION_CONTEXT_REQUIRED"
        )
    try:
        org_id = uuid.UUID(x_organization_id)
    except ValueError:
        raise BusinessRuleError(
            "Header X-Organization-Id must be a UUID", code="INVALID_ORGANIZATION_ID"
        ) from None

    row = (
        await db.execute(
            select(OrganizationMembership, Organization.is_active)
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.organization_id == org_id,
                OrganizationMembership.user_id == auth.user.id,
                OrganizationMembership.is_active,
            )
        )
    ).one_or_none()
    if row is None:
        raise ForbiddenError("You are not an active member of this organization", "NOT_A_MEMBER")
    if not row[1]:
        raise ForbiddenError("This organization is disabled", "ORGANIZATION_DISABLED")
    return OrgContext(user=auth.user, session=auth.session, membership=row[0], ip=auth.ip)


Org = Annotated[OrgContext, Depends(get_org_context)]


def require_roles(*allowed: Role):
    async def checker(ctx: Org) -> OrgContext:
        if ctx.role not in allowed:
            raise ForbiddenError(
                f"This action requires one of the roles: {', '.join(r.value for r in allowed)}",
                "INSUFFICIENT_ROLE",
            )
        return ctx

    return checker
