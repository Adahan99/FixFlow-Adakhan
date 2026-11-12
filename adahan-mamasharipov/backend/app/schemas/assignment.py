import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator

from app.models.assignment import AssignmentStatusEnum


class AssignmentCreate(BaseModel):
    service_request_id: uuid.UUID
    technician_id: uuid.UUID
    start_at: datetime
    end_at: datetime

    @model_validator(mode="after")
    def validate_duration(self) -> "AssignmentCreate":
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be strictly after start_at")
        duration_minutes = (self.end_at - self.start_at).total_seconds() / 60
        if duration_minutes < 30:
            raise ValueError("Assignment duration must be at least 30 minutes")
        return self


class AssignmentReject(BaseModel):
    reason: str


class CandidateTechnician(BaseModel):
    technician_id: uuid.UUID
    full_name: str
    email: str
    has_all_skills: bool
    missing_skills: list[str] = []
    is_available: bool
    conflict_reason: str | None = None
    current_load_minutes: int = 0


class AssignmentResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    service_request_id: uuid.UUID
    technician_id: uuid.UUID
    start_at: datetime
    end_at: datetime
    status: AssignmentStatusEnum
    rejection_reason: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
