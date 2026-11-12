import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDAuditMixin

if TYPE_CHECKING:
    from app.models.request import ServiceRequest
    from app.models.user import User


class NoteVisibilityEnum(enum.StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"


class WorkNote(Base, UUIDAuditMixin):
    __tablename__ = "work_notes"

    client_command_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=True, index=True
    )
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    visibility: Mapped[NoteVisibilityEnum] = mapped_column(
        Enum(NoteVisibilityEnum, native_enum=False, length=50),
        default=NoteVisibilityEnum.PUBLIC,
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)

    service_request: Mapped["ServiceRequest"] = relationship(
        "ServiceRequest", back_populates="notes"
    )
    author: Mapped["User"] = relationship("User")
