import enum
import uuid
from datetime import date

from sqlalchemy import Boolean, Date, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDAuditMixin
from app.models.request import RequestPriorityEnum


class RecurrenceEnum(enum.StrEnum):
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"


class MaintenancePlan(Base, UUIDAuditMixin):
    __tablename__ = "maintenance_plans"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("service_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priority: Mapped[RequestPriorityEnum] = mapped_column(
        Enum(RequestPriorityEnum, native_enum=False, length=50),
        default=RequestPriorityEnum.NORMAL,
        nullable=False,
    )
    first_date: Mapped[date] = mapped_column(Date, nullable=False)
    recurrence: Mapped[RecurrenceEnum] = mapped_column(
        Enum(RecurrenceEnum, native_enum=False, length=50),
        default=RecurrenceEnum.MONTHLY,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
