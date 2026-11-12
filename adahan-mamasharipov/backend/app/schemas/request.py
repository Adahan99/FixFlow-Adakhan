import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.request import RequestPriorityEnum, RequestStatusEnum, SLAStatusEnum


class ServiceRequestCreate(BaseModel):
    title: str = Field(..., min_length=5, max_length=120)
    description: str = Field(..., min_length=20, max_length=3000)
    category_id: uuid.UUID
    property_id: uuid.UUID
    asset_id: uuid.UUID | None = None
    priority: RequestPriorityEnum = RequestPriorityEnum.NORMAL
    desired_visit_window_start: datetime | None = None
    desired_visit_window_end: datetime | None = None


class ServiceRequestTriage(BaseModel):
    category_id: uuid.UUID | None = None
    priority: RequestPriorityEnum | None = None
    priority_change_reason: str | None = None
    duplicate_of_id: uuid.UUID | None = None
    triage_notes: str = ""


class ServiceRequestStatusChange(BaseModel):
    status: RequestStatusEnum
    reason: str | None = None
    completion_summary: str | None = Field(None, min_length=20)


class ServiceRequestResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    customer_id: uuid.UUID
    category_id: uuid.UUID
    property_id: uuid.UUID
    asset_id: uuid.UUID | None
    title: str
    description: str
    priority: RequestPriorityEnum
    status: RequestStatusEnum
    desired_visit_window_start: datetime | None
    desired_visit_window_end: datetime | None
    duplicate_of_id: uuid.UUID | None
    triage_notes: str
    blocked_reason: str | None
    completion_summary: str | None
    reopen_reason: str | None
    cancellation_reason: str | None
    sla_budget_hours: int
    sla_deadline: datetime | None
    sla_status: SLAStatusEnum
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
