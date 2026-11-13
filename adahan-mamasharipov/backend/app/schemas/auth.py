import uuid

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import Role
from app.schemas.common import ORMModel


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=256)


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str


class MembershipOut(BaseModel):
    membership_id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    timezone: str
    role: Role


class MeResponse(BaseModel):
    user: UserOut
    memberships: list[MembershipOut]


class TokenResponse(MeResponse):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
