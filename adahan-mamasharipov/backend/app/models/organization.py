"""Organizations, memberships, working hours and holidays (ORG-01..04, DATA-03, SLA-01)."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import (
    CURRENCY,
    IdMixin,
    TenantModel,
    TimestampMixin,
    check,
    enum_col,
    org_unique,
)
from app.models.enums import Role


class Organization(Base, IdMixin, TimestampMixin):
    __tablename__ = "organizations"
    __table_args__ = (check("currency_kgs", f"currency = '{CURRENCY}'"),)

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Bishkek", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default=CURRENCY, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrganizationMembership(TenantModel):
    """A user's role inside one organization. One membership per user per organization."""

    __tablename__ = "organization_memberships"
    __table_args__ = (
        org_unique("organization_memberships"),
        UniqueConstraint("organization_id", "user_id", name="uq_membership_org_user"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    role: Mapped[Role] = enum_col(Role, "role", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class OrganizationWorkingHours(TenantModel):
    """One open interval on one weekday (0=Monday). Several rows per day are allowed."""

    __tablename__ = "organization_working_hours"
    __table_args__ = (
        org_unique("organization_working_hours"),
        UniqueConstraint(
            "organization_id", "weekday", "open_time", name="uq_working_hours_org_day_open"
        ),
        check("weekday_range", "weekday BETWEEN 0 AND 6"),
        check("close_after_open", "close_time > open_time"),
    )

    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    open_time: Mapped[time] = mapped_column(Time, nullable=False)
    close_time: Mapped[time] = mapped_column(Time, nullable=False)


class OrganizationHoliday(TenantModel):
    __tablename__ = "organization_holidays"
    __table_args__ = (
        org_unique("organization_holidays"),
        UniqueConstraint("organization_id", "holiday_date", name="uq_holiday_org_date"),
    )

    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
