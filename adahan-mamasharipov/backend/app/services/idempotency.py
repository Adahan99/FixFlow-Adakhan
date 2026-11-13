"""Reusable idempotency for repeatable commands (API-03, API-04).

The key row is inserted in the same transaction as the command's effects and carries the
response. Therefore:
* a retry with the same key and payload returns the stored response without re-executing;
* the same key with a different payload is a 409 conflict;
* two concurrent requests with one key serialize on the unique index: exactly one executes;
* if the command fails, the transaction rolls back and the key is free again.
Everything lives in PostgreSQL, so it survives restarts and works with many workers.
"""

import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ConflictError
from app.models import IdempotencyKey

MAX_KEY_LENGTH = 128


@dataclass(frozen=True)
class IdempotentResult:
    status_code: int
    body: dict[str, Any]
    replayed: bool


def payload_hash(payload: Any) -> str:
    canonical = json.dumps(jsonable_encoder(payload), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


async def run_idempotent(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    actor_id: uuid.UUID,
    scope: str,
    key: str | None,
    payload: Any,
    execute: Callable[[], Awaitable[tuple[int, dict[str, Any]]]],
) -> IdempotentResult:
    """Run ``execute`` once per (org, actor, scope, key) and commit. Without a key, just run it."""
    if key is None:
        status_code, body = await execute()
        await db.commit()
        return IdempotentResult(status_code, body, replayed=False)

    if not key.strip() or len(key) > MAX_KEY_LENGTH:
        raise BusinessRuleError(
            "Idempotency-Key must be 1-128 characters", "INVALID_IDEMPOTENCY_KEY"
        )

    digest = payload_hash(payload)
    inserted = await db.execute(
        insert(IdempotencyKey)
        .values(
            id=uuid.uuid4(),
            organization_id=organization_id,
            actor_id=actor_id,
            scope=scope,
            key=key,
            request_hash=digest,
        )
        .on_conflict_do_nothing(constraint="uq_idempotency_scope_key")
        .returning(IdempotencyKey.id)
    )
    row_id = inserted.scalar_one_or_none()

    if row_id is None:
        # Another (committed) request owns the key. Release our snapshot and inspect it.
        existing = (
            await db.execute(
                select(IdempotencyKey).where(
                    IdempotencyKey.organization_id == organization_id,
                    IdempotencyKey.actor_id == actor_id,
                    IdempotencyKey.scope == scope,
                    IdempotencyKey.key == key,
                )
            )
        ).scalar_one()
        if existing.request_hash != digest:
            raise ConflictError(
                "Idempotency-Key was already used with a different request payload",
                code="IDEMPOTENCY_KEY_REUSED",
            )
        return IdempotentResult(
            existing.response_status or 200, existing.response_body or {}, replayed=True
        )

    try:
        status_code, body = await execute()
        body = jsonable_encoder(body)
        await db.execute(
            update(IdempotencyKey)
            .where(IdempotencyKey.id == row_id)
            .values(response_status=status_code, response_body=body)
        )
        await db.commit()
    except BaseException:
        await db.rollback()  # frees the key together with the failed command's effects
        raise
    return IdempotentResult(status_code, body, replayed=False)
