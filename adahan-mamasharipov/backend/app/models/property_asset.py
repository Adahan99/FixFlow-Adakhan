import enum
import uuid
from datetime import date

from sqlalchemy import Date, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDAuditMixin


class AssetStatusEnum(enum.StrEnum):
    ACTIVE = "ACTIVE"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"
    RETIRED = "RETIRED"


class Property(Base, UUIDAuditMixin):
    __tablename__ = "properties"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    contact_instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)

    assets: Mapped[list["Asset"]] = relationship(
        "Asset", back_populates="property", cascade="all, delete-orphan"
    )


class Asset(Base, UUIDAuditMixin):
    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_org_asset_code"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("properties.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(100), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    installed_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[AssetStatusEnum] = mapped_column(
        Enum(AssetStatusEnum, native_enum=False, length=50),
        default=AssetStatusEnum.ACTIVE,
        nullable=False,
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    property: Mapped["Property"] = relationship("Property", back_populates="assets")
    service_history: Mapped[list["AssetServiceHistory"]] = relationship(
        "AssetServiceHistory", back_populates="asset", cascade="all, delete-orphan"
    )


class AssetServiceHistory(Base, UUIDAuditMixin):
    __tablename__ = "asset_service_history"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    service_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("service_requests.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)

    asset: Mapped["Asset"] = relationship("Asset", back_populates="service_history")
