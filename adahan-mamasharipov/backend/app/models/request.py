import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDAuditMixin

if TYPE_CHECKING:
    from app.models.assignment import Assignment
    from app.models.estimate import Estimate
    from app.models.feedback import Feedback
    from app.models.file import EvidenceFile
    from app.models.inventory import MaterialUsage
    from app.models.note import WorkNote


class RequestPriorityEnum(enum.StrEnum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"


class RequestStatusEnum(enum.StrEnum):
    SUBMITTED = "SUBMITTED"
    TRIAGED = "TRIAGED"
    SCHEDULED = "SCHEDULED"
    ACCEPTED = "ACCEPTED"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    CLOSED = "CLOSED"
    CANCELED = "CANCELED"
    REOPENED = "REOPENED"


class SLAStatusEnum(enum.StrEnum):
    ON_TRACK = "ON_TRACK"
    AT_RISK = "AT_RISK"
    OVERDUE = "OVERDUE"


class ServiceRequest(Base, UUIDAuditMixin):
    __tablename__ = "service_requests"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("service_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("properties.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    maintenance_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("maintenance_plans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[RequestPriorityEnum] = mapped_column(
        Enum(RequestPriorityEnum, native_enum=False, length=50),
        default=RequestPriorityEnum.NORMAL,
        nullable=False,
    )
    status: Mapped[RequestStatusEnum] = mapped_column(
        Enum(RequestStatusEnum, native_enum=False, length=50),
        default=RequestStatusEnum.SUBMITTED,
        nullable=False,
        index=True,
    )

    desired_visit_window_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    desired_visit_window_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("service_requests.id", ondelete="SET NULL"), nullable=True
    )

    triage_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    blocked_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    completion_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    reopen_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # SLA tracking
    sla_budget_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)
    sla_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    sla_status: Mapped[SLAStatusEnum] = mapped_column(
        Enum(SLAStatusEnum, native_enum=False, length=50),
        default=SLAStatusEnum.ON_TRACK,
        nullable=False,
    )
    sla_paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_total_paused_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    assignments: Mapped[list["Assignment"]] = relationship(
        "Assignment", back_populates="service_request", cascade="all, delete-orphan"
    )
    estimates: Mapped[list["Estimate"]] = relationship(
        "Estimate", back_populates="service_request", cascade="all, delete-orphan"
    )
    notes: Mapped[list["WorkNote"]] = relationship(
        "WorkNote", back_populates="service_request", cascade="all, delete-orphan"
    )
    evidence_files: Mapped[list["EvidenceFile"]] = relationship(
        "EvidenceFile", back_populates="service_request", cascade="all, delete-orphan"
    )
    material_usages: Mapped[list["MaterialUsage"]] = relationship(
        "MaterialUsage", back_populates="service_request", cascade="all, delete-orphan"
    )
    feedback: Mapped["Feedback"] = relationship(
        "Feedback", back_populates="service_request", uselist=False, cascade="all, delete-orphan"
    )
