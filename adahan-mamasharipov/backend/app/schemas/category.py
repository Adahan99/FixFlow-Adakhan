import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ServiceCategoryCreate(BaseModel):
    name: str
    description: str = ""
    required_skills: list[str] = []
    standard_duration_minutes: int = 60


class ServiceCategoryUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    required_skills: list[str] | None = None
    standard_duration_minutes: int | None = None
    is_active: bool | None = None


class ServiceCategoryResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    description: str
    required_skills: list[str]
    standard_duration_minutes: int
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
