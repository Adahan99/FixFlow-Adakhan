import uuid
from datetime import datetime, time
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Time, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDAuditMixin

if TYPE_CHECKING:
    from app.models.user import User


class TechnicianProfile(Base, UUIDAuditMixin):
    __tablename__ = "technician_profiles"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_technician_profile"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="technician_profiles")
    skills: Mapped[list["TechnicianSkill"]] = relationship(
        "TechnicianSkill", back_populates="profile", cascade="all, delete-orphan"
    )
    availabilities: Mapped[list["TechnicianAvailability"]] = relationship(
        "TechnicianAvailability", back_populates="profile", cascade="all, delete-orphan"
    )


class TechnicianSkill(Base, UUIDAuditMixin):
    __tablename__ = "technician_skills"
    __table_args__ = (
        UniqueConstraint("technician_profile_id", "skill_name", name="uq_tech_skill"),
    )

    technician_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("technician_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_name: Mapped[str] = mapped_column(String(100), nullable=False)

    profile: Mapped["TechnicianProfile"] = relationship(
        "TechnicianProfile", back_populates="skills"
    )


class TechnicianAvailability(Base, UUIDAuditMixin):
    __tablename__ = "technician_availabilities"

    technician_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("technician_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Day of week: 0=Monday ... 6=Sunday (or None if specific time off)
    day_of_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)

    # Vacation / time-off interval
    is_vacation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    time_off_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    time_off_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    profile: Mapped["TechnicianProfile"] = relationship(
        "TechnicianProfile", back_populates="availabilities"
    )
