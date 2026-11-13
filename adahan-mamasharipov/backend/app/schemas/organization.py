import uuid
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.enums import AssetStatus, Role
from app.schemas.common import ORMModel


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError("must be a valid IANA timezone, e.g. Asia/Bishkek") from None
    return value


class OrganizationOut(ORMModel):
    id: uuid.UUID
    name: str
    timezone: str
    currency: str
    is_active: bool


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    timezone: str | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        return v if v is None else _validate_timezone(v)


class MemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: Role
    is_active: bool


class MemberCreate(BaseModel):
    email: EmailStr
    role: Role
    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    password: str | None = Field(default=None, min_length=10, max_length=128)


class MemberUpdate(BaseModel):
    role: Role | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _something_to_change(self):
        if self.role is None and self.is_active is None:
            raise ValueError("provide role and/or is_active")
        return self


class AuditEventOut(ORMModel):
    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: str | None
    actor_id: uuid.UUID | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    request_id: str | None
    created_at: datetime


class PropertyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    address: str = Field(min_length=3, max_length=1000)
    contact_instructions: str = Field(default="", max_length=1000)
    customer_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class PropertyOut(ORMModel):
    id: uuid.UUID
    name: str
    address: str
    contact_instructions: str
    is_active: bool


class SkillCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class SkillOut(ORMModel):
    id: uuid.UUID
    name: str
    is_active: bool


class SkillBrief(ORMModel):
    id: uuid.UUID
    name: str


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=1000)
    standard_duration_minutes: int = Field(default=60, ge=5, le=1440)
    required_skill_ids: list[uuid.UUID] = Field(default_factory=list, max_length=30)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    standard_duration_minutes: int | None = Field(default=None, ge=5, le=1440)
    is_active: bool | None = None
    required_skill_ids: list[uuid.UUID] | None = Field(default=None, max_length=30)


class CategoryOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str
    standard_duration_minutes: int
    is_active: bool
    required_skills: list[SkillBrief] = Field(default_factory=list)


class PropertyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    address: str | None = Field(default=None, min_length=3, max_length=1000)
    contact_instructions: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None
    customer_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


class AssetCreate(BaseModel):
    property_id: uuid.UUID
    code: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._\-/]+$")
    name: str = Field(min_length=2, max_length=255)
    asset_type: str = Field(min_length=2, max_length=100)
    serial_number: str | None = Field(default=None, max_length=100)
    installed_on: date | None = None
    notes: str = Field(default="", max_length=2000)


class AssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    asset_type: str | None = Field(default=None, min_length=2, max_length=100)
    serial_number: str | None = Field(default=None, max_length=100)
    installed_on: date | None = None
    notes: str | None = Field(default=None, max_length=2000)
    status: AssetStatus | None = None


class AssetOut(ORMModel):
    id: uuid.UUID
    property_id: uuid.UUID
    code: str
    name: str
    asset_type: str
    serial_number: str | None
    installed_on: date | None
    status: AssetStatus
    notes: str


class AssetHistoryOut(ORMModel):
    event_type: str
    summary: str
    service_request_id: uuid.UUID | None
    occurred_at: datetime


class AssetOpenRequest(BaseModel):
    id: uuid.UUID
    title: str
    status: str


class AssetDetail(AssetOut):
    open_requests: list[AssetOpenRequest]
    last_completed_at: datetime | None
    history: list[AssetHistoryOut]


class WorkingHoursInterval(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    open_time: time
    close_time: time

    @model_validator(mode="after")
    def _ordered(self):
        if self.close_time <= self.open_time:
            raise ValueError("close_time must be after open_time")
        return self


class WorkingHoursSet(BaseModel):
    intervals: list[WorkingHoursInterval] = Field(max_length=70)

    @model_validator(mode="after")
    def _no_overlap(self):
        by_day: dict[int, list[WorkingHoursInterval]] = {}
        for iv in self.intervals:
            by_day.setdefault(iv.weekday, []).append(iv)
        for day, items in by_day.items():
            items.sort(key=lambda i: i.open_time)
            for first, second in zip(items, items[1:], strict=False):
                if second.open_time < first.close_time:
                    raise ValueError(f"overlapping intervals on weekday {day}")
        return self


class HolidayCreate(BaseModel):
    holiday_date: date
    name: str = Field(min_length=2, max_length=255)


class HolidayOut(ORMModel):
    id: uuid.UUID
    holiday_date: date
    name: str
