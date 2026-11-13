"""PostgreSQL-backed login throttling (SEC-03, SEC-07): correct across API workers."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import RateLimitedError
from app.models import LoginAttempt


async def _failures_since_last_success(db: AsyncSession, column, value: str) -> tuple[int, int]:
    """Returns (failure_count, seconds_until_oldest_failure_leaves_window)."""
    window = timedelta(minutes=settings.LOGIN_WINDOW_MINUTES)
    last_success = (
        select(func.max(LoginAttempt.created_at)).where(column == value, LoginAttempt.succeeded)
    ).scalar_subquery()
    cutoff = func.greatest(func.now() - window, func.coalesce(last_success, func.now() - window))
    row = (
        await db.execute(
            select(
                func.count(),
                func.extract("epoch", func.min(LoginAttempt.created_at) + window - func.now()),
            ).where(column == value, ~LoginAttempt.succeeded, LoginAttempt.created_at > cutoff)
        )
    ).one()
    return int(row[0]), max(1, int(row[1] or 1))


async def assert_not_throttled(db: AsyncSession, email_key: str, ip: str | None) -> None:
    count, retry = await _failures_since_last_success(db, LoginAttempt.email_key, email_key)
    if count >= settings.LOGIN_MAX_FAILURES_PER_EMAIL:
        raise RateLimitedError(retry)
    if ip:
        count, retry = await _failures_since_last_success(db, LoginAttempt.ip_address, ip)
        if count >= settings.LOGIN_MAX_FAILURES_PER_IP:
            raise RateLimitedError(retry)


def record_attempt(db: AsyncSession, email_key: str, ip: str | None, succeeded: bool) -> None:
    db.add(LoginAttempt(email_key=email_key, ip_address=ip, succeeded=succeeded))
