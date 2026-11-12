import uuid

from pydantic import BaseModel, ConfigDict, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    active_organization_id: uuid.UUID | None = None
    role: str | None = None


class TokenPayload(BaseModel):
    sub: str
    org_id: str | None = None
    role: str | None = None
    exp: int | None = None


class SwitchOrgRequest(BaseModel):
    organization_id: uuid.UUID


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class MembershipInfo(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class CurrentUserWithMemberships(BaseModel):
    user: UserResponse
    active_organization_id: uuid.UUID | None
    active_role: str | None
    memberships: list[MembershipInfo]
