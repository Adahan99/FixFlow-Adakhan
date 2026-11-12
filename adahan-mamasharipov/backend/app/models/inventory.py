import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDAuditMixin, utc_now

if TYPE_CHECKING:
    from app.models.request import ServiceRequest


class InventoryItem(Base, UUIDAuditMixin):
    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_org_inventory_code"),
        CheckConstraint("quantity >= 0", name="chk_inventory_non_negative_qty"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit: Mapped[str] = mapped_column(String(50), default="pcs", nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reorder_threshold: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    price_tyiyn: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    usages: Mapped[list["MaterialUsage"]] = relationship(
        "MaterialUsage", back_populates="inventory_item"
    )


class MaterialUsage(Base, UUIDAuditMixin):
    __tablename__ = "material_usages"
    __table_args__ = (
        UniqueConstraint("client_command_id", name="uq_material_usage_command_id"),
        CheckConstraint("quantity > 0", name="chk_material_usage_positive_qty"),
    )

    client_command_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=False, index=True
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
    inventory_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("inventory_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    technician_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    price_tyiyn_snapshot: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    service_request: Mapped["ServiceRequest"] = relationship(
        "ServiceRequest", back_populates="material_usages"
    )
    inventory_item: Mapped["InventoryItem"] = relationship("InventoryItem", back_populates="usages")
