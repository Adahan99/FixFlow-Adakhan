"""Audit trail helper (ORG-05, LIFE-08).

``record_audit`` only *adds* the event to the caller's session, so the audit row is committed
or rolled back in the very same transaction as the change it describes.
"""

import uuid
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import redact_value, request_id_ctx
from app.models import AuditEvent


def _safe(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    return redact_value(jsonable_encoder(data))


def record_audit(
    db: AsyncSession,
    *,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str | None = None,
    organization_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        organization_id=organization_id,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        before=_safe(before),
        after=_safe(after),
        ip_address=ip_address,
        request_id=request_id_ctx.get(),
    )
    db.add(event)
    return event
