"""Operator commands that need no HTTP session.

python -m app.cli disable-user someone@example.com
python -m app.cli escalate-overdue [--as-of 2026-11-20T09:00:00+06:00]
"""

import argparse
import asyncio

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal, engine
from app.models import User
from app.services.auth import disable_user, normalize_email


async def _disable(email: str) -> int:
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(func.lower(User.email) == normalize_email(email)))
        ).scalar_one_or_none()
        if user is None:
            print("No such user")
            return 1
        await disable_user(db, user_id=user.id, actor_id=None)
        await db.commit()
    await engine.dispose()
    print(f"Disabled {email}; all sessions revoked")
    return 0


async def _escalate(as_of: str | None) -> int:
    from datetime import UTC, datetime

    from app.services.escalation import escalate_overdue

    now = datetime.fromisoformat(as_of) if as_of else datetime.now(UTC)
    if now.tzinfo is None:
        raise SystemExit("--as-of needs a UTC offset, e.g. 2026-11-20T09:00:00+06:00")
    async with AsyncSessionLocal() as db:
        count = await escalate_overdue(db, now)
    await engine.dispose()
    print(f"Escalated {count} overdue request(s)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("disable-user", help="disable an account and revoke its sessions")
    p.add_argument("email")
    e = sub.add_parser("escalate-overdue", help="create SLA escalations once (SLA-06/07)")
    e.add_argument("--as-of", help="ISO instant with offset; defaults to now")
    args = parser.parse_args()
    if args.command == "escalate-overdue":
        return asyncio.run(_escalate(args.as_of))
    return asyncio.run(_disable(args.email))


if __name__ == "__main__":
    raise SystemExit(main())
