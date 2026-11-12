import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


async def record_audit_event(
    session: AsyncSession,
    organization_id: uuid.UUID | str | None,
    action: str,
    target_type: str,
    target_id: str,
    user_id: uuid.UUID | str | None = None,
    changes_before: dict[str, Any] | None = None,
    changes_after: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    """Helper to record immutable audit events without logging sensitive credentials."""
    from app.models.audit import AuditEvent

    # Sanitize sensitive fields if present
    safe_before = {
        k: v
        for k, v in (changes_before or {}).items()
        if "password" not in k and "token" not in k and "secret" not in k
    }
    safe_after = {
        k: v
        for k, v in (changes_after or {}).items()
        if "password" not in k and "token" not in k and "secret" not in k
    }

    org_uuid = uuid.UUID(str(organization_id)) if organization_id else None
    user_uuid = uuid.UUID(str(user_id)) if user_id else None

    audit_entry = AuditEvent(
        id=uuid.uuid4(),
        organization_id=org_uuid,
        user_id=user_uuid,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        changes_before=safe_before,
        changes_after=safe_after,
        ip_address=ip_address,
        timestamp=datetime.now(UTC),
    )
    session.add(audit_entry)
