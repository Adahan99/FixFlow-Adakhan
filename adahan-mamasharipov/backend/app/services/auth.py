"""Authentication use-cases: login, refresh rotation, logout, session revocation (AUTH-01..05)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ForbiddenError, RateLimitedError, UnauthenticatedError
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    password_needs_rehash,
    verify_password,
)
from app.models import AuthSession, User
from app.services import throttle
from app.services.audit import record_audit


@dataclass(frozen=True)
class TokenPair:
    user: User
    access_token: str
    refresh_token: str
    expires_in: int


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _issue_session(
    db: AsyncSession, user: User, ip: str | None, user_agent: str | None
) -> TokenPair:
    refresh = new_refresh_token()
    session = AuthSession(
        id=uuid.uuid4(),
        user_id=user.id,
        refresh_token_hash=hash_refresh_token(refresh),
        expires_at=datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        ip_address=ip,
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(session)
    access, expires_in = create_access_token(user.id, session.id)
    return TokenPair(user, access, refresh, expires_in)


async def login(
    db: AsyncSession, *, email: str, password: str, ip: str | None, user_agent: str | None
) -> TokenPair:
    email_key = normalize_email(email)

    try:
        await throttle.assert_not_throttled(db, email_key, ip)
    except RateLimitedError:
        record_audit(
            db,
            action="LOGIN_BLOCKED",
            entity_type="User",
            after={"email": email_key},
            ip_address=ip,
        )
        await db.commit()
        raise

    user = (
        await db.execute(select(User).where(func.lower(User.email) == email_key))
    ).scalar_one_or_none()

    if user is None or not verify_password(password, user.password_hash):
        throttle.record_attempt(db, email_key, ip, succeeded=False)
        record_audit(
            db,
            action="LOGIN_FAILED",
            entity_type="User",
            entity_id=user.id if user else None,
            after={"email": email_key},
            ip_address=ip,
        )
        await db.commit()
        raise UnauthenticatedError("Incorrect email or password", "INVALID_CREDENTIALS")

    if not user.is_active:
        throttle.record_attempt(db, email_key, ip, succeeded=False)
        record_audit(
            db,
            action="LOGIN_DENIED_DISABLED",
            entity_type="User",
            entity_id=user.id,
            actor_id=user.id,
            ip_address=ip,
        )
        await db.commit()
        raise ForbiddenError("This account is disabled", "ACCOUNT_DISABLED")

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    pair = _issue_session(db, user, ip, user_agent)
    throttle.record_attempt(db, email_key, ip, succeeded=True)
    record_audit(
        db,
        action="LOGIN_SUCCEEDED",
        entity_type="User",
        entity_id=user.id,
        actor_id=user.id,
        ip_address=ip,
    )
    await db.commit()
    return pair


async def refresh(db: AsyncSession, *, refresh_token: str, ip: str | None) -> TokenPair:
    presented = hash_refresh_token(refresh_token)
    # Lock the session row so concurrent refreshes with one token serialize.
    session = (
        await db.execute(
            select(AuthSession)
            .where(
                (AuthSession.refresh_token_hash == presented)
                | (AuthSession.previous_refresh_token_hash == presented)
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    invalid = UnauthenticatedError("Refresh token is not valid", "INVALID_REFRESH_TOKEN")

    if session is None or session.revoked_at is not None or session.expires_at <= now:
        raise invalid
    if session.refresh_token_hash != presented:
        # An already-rotated token was replayed: treat as theft and kill the session.
        session.revoked_at = now
        session.revoked_reason = "REFRESH_TOKEN_REUSE"
        record_audit(
            db,
            action="SESSION_REVOKED",
            entity_type="AuthSession",
            entity_id=session.id,
            actor_id=session.user_id,
            after={"reason": "REFRESH_TOKEN_REUSE"},
            ip_address=ip,
        )
        await db.commit()
        raise invalid

    user = (await db.execute(select(User).where(User.id == session.user_id))).scalar_one()
    if not user.is_active:
        raise invalid

    new_refresh = new_refresh_token()
    session.previous_refresh_token_hash = session.refresh_token_hash
    session.refresh_token_hash = hash_refresh_token(new_refresh)
    session.last_used_at = now
    access, expires_in = create_access_token(user.id, session.id)
    await db.commit()
    return TokenPair(user, access, new_refresh, expires_in)


async def revoke_session(
    db: AsyncSession, *, session_id: uuid.UUID, actor_id: uuid.UUID, reason: str, ip: str | None
) -> None:
    result = await db.execute(
        update(AuthSession)
        .where(AuthSession.id == session_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=func.now(), revoked_reason=reason)
    )
    if getattr(result, "rowcount", 0):
        record_audit(
            db,
            action="SESSION_REVOKED",
            entity_type="AuthSession",
            entity_id=session_id,
            actor_id=actor_id,
            after={"reason": reason},
            ip_address=ip,
        )
    await db.commit()


async def revoke_all_sessions(
    db: AsyncSession, *, user_id: uuid.UUID, actor_id: uuid.UUID | None, reason: str
) -> int:
    """Revokes every live session of a user. Does not commit."""
    result = await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=func.now(), revoked_reason=reason)
    )
    count = getattr(result, "rowcount", 0) or 0
    if count:
        record_audit(
            db,
            action="SESSIONS_REVOKED",
            entity_type="User",
            entity_id=user_id,
            actor_id=actor_id,
            after={"reason": reason, "count": count},
        )
    return count


async def disable_user(db: AsyncSession, *, user_id: uuid.UUID, actor_id: uuid.UUID | None) -> None:
    """Disables the account and revokes all its sessions (ROLE-05, AUTH-05). Does not commit."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
    if not user.is_active:
        return
    user.is_active = False
    user.disabled_at = datetime.now(UTC)
    record_audit(
        db,
        action="USER_DISABLED",
        entity_type="User",
        entity_id=user.id,
        actor_id=actor_id,
        before={"is_active": True},
        after={"is_active": False},
    )
    await revoke_all_sessions(db, user_id=user.id, actor_id=actor_id, reason="USER_DISABLED")
