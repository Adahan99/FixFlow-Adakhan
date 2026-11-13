"""Notes, evidence files, notifications, audit trail and idempotency (COMM, ORG-05, API-03/04)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import IdMixin, TenantModel, check, enum_col, org_fk, org_unique
from app.models.enums import FileKind, NoteVisibility, NotificationType


class WorkNote(TenantModel):
    """Immutable note (COMM-02): no update path exists."""

    __tablename__ = "work_notes"
    __table_args__ = (
        org_unique("work_notes"),
        org_fk("work_notes", "service_request_id", "service_requests"),
        UniqueConstraint("organization_id", "client_command_id", name="uq_work_notes_command"),
        check("body_not_blank", "char_length(btrim(body)) > 0"),
        Index("ix_work_notes_request_created", "service_request_id", "created_at"),
    )

    service_request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    visibility: Mapped[NoteVisibility] = enum_col(
        NoteVisibility, "note_visibility", default=NoteVisibility.PUBLIC, nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    client_command_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class EvidenceFile(TenantModel):
    """Metadata of a stored image. The row is inserted only after the bytes are safely stored."""

    __tablename__ = "evidence_files"
    __table_args__ = (
        org_unique("evidence_files"),
        org_fk("evidence_files", "service_request_id", "service_requests"),
        org_fk("evidence_files", "note_id", "work_notes"),
        UniqueConstraint("organization_id", "client_command_id", name="uq_evidence_command"),
        check("size_positive", "size_bytes > 0"),
        check("size_limit_10mib", "size_bytes <= 10485760"),
    )

    service_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    note_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    kind: Mapped[FileKind] = enum_col(FileKind, "file_kind", nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    client_command_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class Notification(TenantModel):
    __tablename__ = "notifications"
    __table_args__ = (
        org_unique("notifications"),
        org_fk("notifications", "service_request_id", "service_requests"),
        # Notifications are addressed to a member of the same organization (COMM-04).
        ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            [
                "organization_memberships.organization_id",
                "organization_memberships.user_id",
            ],
            name="fk_notifications_recipient_membership",
        ),
        # Optional natural key making notification creation idempotent (e.g. one SLA escalation).
        UniqueConstraint("organization_id", "dedupe_key", name="uq_notifications_dedupe"),
        Index("ix_notifications_recipient_read", "recipient_id", "read_at"),
    )

    recipient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    type: Mapped[NotificationType] = enum_col(NotificationType, "notification_type", nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    service_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    dedupe_key: Mapped[str | None] = mapped_column(String(128))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base, IdMixin):
    """Append-only audit trail (ORG-05). A database trigger rejects UPDATE and DELETE.

    ``organization_id`` is nullable only for events that precede organization context
    (e.g. a failed login); it has no FK so organization soft-deletion never breaks the trail.
    """

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_org_created", "organization_id", "created_at"),
        Index("ix_audit_org_action_created", "organization_id", "action", "created_at"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(100))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IdempotencyKey(TenantModel):
    """Stored outcome of a repeatable command (API-03, API-04)."""

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "actor_id", "scope", "key", name="uq_idempotency_scope_key"
        ),
    )

    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    scope: Mapped[str] = mapped_column(String(100), nullable=False)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int | None] = mapped_column(Integer)
    response_body: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
