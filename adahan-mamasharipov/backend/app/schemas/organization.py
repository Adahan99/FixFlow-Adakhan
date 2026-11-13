import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.enums import Role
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


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=1000)
    standard_duration_minutes: int = Field(default=60, ge=5, le=1440)


class CategoryOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str
    standard_duration_minutes: int
    is_active: bool
