"""Operator commands that need no HTTP session.

python -m app.cli disable-user someone@example.com
python -m app.cli sla-escalate [--as-of 2026-11-20T09:00:00+06:00]   (alias: escalate-overdue)
python -m app.cli generate-maintenance [--as-of 2026-11-30]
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


async def _generate(as_of: str | None) -> int:
    from datetime import date

    from app.core.clock import utcnow
    from app.services.maintenance import generate

    day = date.fromisoformat(as_of) if as_of else utcnow().date()
    async with AsyncSessionLocal() as db:
        count = await generate(db, day)
    await engine.dispose()
    print(f"Generated {count} maintenance request(s) up to {day}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("disable-user", help="disable an account and revoke its sessions")
    p.add_argument("email")
    e = sub.add_parser(
        "sla-escalate",
        aliases=["escalate-overdue"],
        help="notify staff once per overdue request (SLA-06/07)",
    )
    e.add_argument("--as-of", help="ISO instant with offset; defaults to now")
    g = sub.add_parser(
        "generate-maintenance", help="create requests for due maintenance occurrences (PM-02)"
    )
    g.add_argument("--as-of", help="YYYY-MM-DD, inclusive; defaults to today (UTC)")
    args = parser.parse_args()
    if args.command in ("sla-escalate", "escalate-overdue"):
        return asyncio.run(_escalate(args.as_of))
    if args.command == "generate-maintenance":
        return asyncio.run(_generate(args.as_of))
    return asyncio.run(_disable(args.email))


if __name__ == "__main__":
    raise SystemExit(main())
