import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDAuditMixin

if TYPE_CHECKING:
    from app.models.request import ServiceRequest


class EstimateStatusEnum(enum.StrEnum):
    DRAFT = "DRAFT"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class Estimate(Base, UUIDAuditMixin):
    __tablename__ = "estimates"
    __table_args__ = (
        UniqueConstraint("service_request_id", "version", name="uq_request_estimate_version"),
    )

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
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    labor_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    labor_hourly_rate_tyiyn: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    labor_total_tyiyn: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    materials_total_tyiyn: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    grand_total_tyiyn: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    status: Mapped[EstimateStatusEnum] = mapped_column(
        Enum(EstimateStatusEnum, native_enum=False, length=50),
        default=EstimateStatusEnum.DRAFT,
        nullable=False,
        index=True,
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("estimates.id", ondelete="SET NULL"), nullable=True
    )

    service_request: Mapped["ServiceRequest"] = relationship(
        "ServiceRequest", back_populates="estimates"
    )
    lines: Mapped[list["EstimateLine"]] = relationship(
        "EstimateLine", back_populates="estimate", cascade="all, delete-orphan"
    )


class EstimateLine(Base, UUIDAuditMixin):
    __tablename__ = "estimate_lines"

    estimate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("estimates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    inventory_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inventory_items.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit_price_tyiyn: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_price_tyiyn: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    estimate: Mapped["Estimate"] = relationship("Estimate", back_populates="lines")
