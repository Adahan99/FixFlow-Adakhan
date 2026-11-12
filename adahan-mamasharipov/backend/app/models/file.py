import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDAuditMixin

if TYPE_CHECKING:
    from app.models.request import ServiceRequest
    from app.models.user import User


class FileTypeEnum(enum.StrEnum):
    REQUEST_IMAGE = "REQUEST_IMAGE"
    COMPLETION_PHOTO = "COMPLETION_PHOTO"
    NOTE_ATTACHMENT = "NOTE_ATTACHMENT"


class EvidenceFile(Base, UUIDAuditMixin):
    __tablename__ = "evidence_files"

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
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    file_type: Mapped[FileTypeEnum] = mapped_column(
        Enum(FileTypeEnum, name="file_type_enum"),
        default=FileTypeEnum.REQUEST_IMAGE,
        nullable=False,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)

    service_request: Mapped["ServiceRequest"] = relationship(
        "ServiceRequest", back_populates="evidence_files"
    )
    uploaded_by: Mapped["User"] = relationship("User")
