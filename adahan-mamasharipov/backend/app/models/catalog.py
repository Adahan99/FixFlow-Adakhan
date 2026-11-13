"""Technicians, skills, categories, properties and equipment (SCHED-01, ORG-03, ASSET-01..05)."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import TenantModel, check, enum_col, org_fk, org_unique
from app.models.enums import AssetStatus


class TechnicianProfile(TenantModel):
    __tablename__ = "technician_profiles"
    __table_args__ = (
        org_unique("technician_profiles"),
        UniqueConstraint("organization_id", "user_id", name="uq_technician_org_user"),
        # A technician profile can only exist for a member of the same organization.
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            [
                "organization_memberships.organization_id",
                "organization_memberships.user_id",
            ],
            name="fk_technician_profiles_membership",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Skill(TenantModel):
    __tablename__ = "skills"
    __table_args__ = (
        org_unique("skills"),
        UniqueConstraint("organization_id", "name", name="uq_skills_org_name"),
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class TechnicianSkill(TenantModel):
    __tablename__ = "technician_skills"
    __table_args__ = (
        org_unique("technician_skills"),
        UniqueConstraint("technician_profile_id", "skill_id", name="uq_technician_skill"),
        org_fk("technician_skills", "technician_profile_id", "technician_profiles"),
        org_fk("technician_skills", "skill_id", "skills"),
    )

    technician_profile_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    skill_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class TechnicianAvailability(TenantModel):
    """Weekly availability interval in the organization's timezone (0=Monday)."""

    __tablename__ = "technician_availability"
    __table_args__ = (
        org_unique("technician_availability"),
        org_fk("technician_availability", "technician_profile_id", "technician_profiles"),
        check("weekday_range", "weekday BETWEEN 0 AND 6"),
        check("end_after_start", "end_time > start_time"),
    )

    technician_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)


class TechnicianTimeOff(TenantModel):
    __tablename__ = "technician_time_off"
    __table_args__ = (
        org_unique("technician_time_off"),
        org_fk("technician_time_off", "technician_profile_id", "technician_profiles"),
        check("end_after_start", "end_at > start_at"),
    )

    technician_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255))


class ServiceCategory(TenantModel):
    __tablename__ = "service_categories"
    __table_args__ = (
        org_unique("service_categories"),
        UniqueConstraint("organization_id", "name", name="uq_categories_org_name"),
        check("duration_positive", "standard_duration_minutes > 0"),
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    standard_duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CategoryRequiredSkill(TenantModel):
    __tablename__ = "category_required_skills"
    __table_args__ = (
        org_unique("category_required_skills"),
        UniqueConstraint("category_id", "skill_id", name="uq_category_skill"),
        org_fk("category_required_skills", "category_id", "service_categories"),
        org_fk("category_required_skills", "skill_id", "skills"),
    )

    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    skill_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class Property(TenantModel):
    __tablename__ = "properties"
    __table_args__ = (org_unique("properties"),)

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    contact_instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


class PropertyCustomer(TenantModel):
    """Which customers may raise requests for a property (ASSET-03)."""

    __tablename__ = "property_customers"
    __table_args__ = (
        org_unique("property_customers"),
        UniqueConstraint("property_id", "user_id", name="uq_property_customer"),
        org_fk("property_customers", "property_id", "properties"),
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            [
                "organization_memberships.organization_id",
                "organization_memberships.user_id",
            ],
            name="fk_property_customers_membership",
        ),
    )

    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)


class Asset(TenantModel):
    __tablename__ = "assets"
    __table_args__ = (
        org_unique("assets"),
        UniqueConstraint("organization_id", "code", name="uq_assets_org_code"),
        org_fk("assets", "property_id", "properties"),
    )

    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(100), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(100))
    installed_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[AssetStatus] = enum_col(
        AssetStatus, "asset_status", default=AssetStatus.ACTIVE, nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class AssetServiceHistory(TenantModel):
    __tablename__ = "asset_service_history"
    __table_args__ = (
        org_unique("asset_service_history"),
        org_fk("asset_service_history", "asset_id", "assets"),
        org_fk("asset_service_history", "service_request_id", "service_requests"),
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    service_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
