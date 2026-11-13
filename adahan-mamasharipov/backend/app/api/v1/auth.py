from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DB, Auth, client_ip
from app.models import Organization, OrganizationMembership, User
from app.schemas.auth import (
    LoginRequest,
    MembershipOut,
    MeResponse,
    RefreshRequest,
    TokenResponse,
    UserOut,
)
from app.services import auth as auth_service

router = APIRouter(tags=["Auth"])


async def _memberships(db: AsyncSession, user: User) -> list[MembershipOut]:
    rows = (
        await db.execute(
            select(OrganizationMembership, Organization)
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.is_active,
                Organization.is_active,
            )
            .order_by(Organization.name)
        )
    ).all()
    return [
        MembershipOut(
            membership_id=m.id,
            organization_id=o.id,
            organization_name=o.name,
            timezone=o.timezone,
            role=m.role,
        )
        for m, o in rows
    ]


async def _token_response(db: AsyncSession, pair: auth_service.TokenPair) -> TokenResponse:
    return TokenResponse(
        user=UserOut.model_validate(pair.user),
        memberships=await _memberships(db, pair.user),
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        expires_in=pair.expires_in,
    )


@router.post("/auth/login", response_model=TokenResponse)
async def login(data: LoginRequest, request: Request, db: DB):
    pair = await auth_service.login(
        db,
        email=data.email,
        password=data.password,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return await _token_response(db, pair)


@router.post("/auth/refresh", response_model=TokenResponse)
async def refresh(data: RefreshRequest, request: Request, db: DB):
    pair = await auth_service.refresh(db, refresh_token=data.refresh_token, ip=client_ip(request))
    return await _token_response(db, pair)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(auth: Auth, db: DB):
    """Revokes the current session: its access and refresh tokens stop working immediately."""
    await auth_service.revoke_session(
        db, session_id=auth.session.id, actor_id=auth.user.id, reason="LOGOUT", ip=auth.ip
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeResponse)
async def me(auth: Auth, db: DB):
    """Current user and active memberships (AUTH-04)."""
    return MeResponse(
        user=UserOut.model_validate(auth.user), memberships=await _memberships(db, auth.user)
    )
