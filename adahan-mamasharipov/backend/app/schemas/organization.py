import uuid

from pydantic import BaseModel, ConfigDict

from app.models.organization import RoleEnum


class OrganizationBase(BaseModel):
    name: str
    timezone: str = "Asia/Bishkek"
    business_hours: dict = {}
    holidays: list = []


class OrganizationCreate(OrganizationBase):
    pass


class OrganizationUpdate(BaseModel):
    name: str | None = None
    timezone: str | None = None
    business_hours: dict | None = None
    holidays: list | None = None
    is_active: bool | None = None


class OrganizationResponse(OrganizationBase):
    id: uuid.UUID
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class MembershipCreate(BaseModel):
    user_id: uuid.UUID
    role: RoleEnum


class MembershipUpdate(BaseModel):
    role: RoleEnum | None = None
    is_active: bool | None = None


class MembershipResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    user_id: uuid.UUID
    role: RoleEnum
    is_active: bool

    model_config = ConfigDict(from_attributes=True)
