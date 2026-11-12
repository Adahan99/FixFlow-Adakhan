import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.estimate import EstimateStatusEnum


class EstimateLineCreate(BaseModel):
    name: str
    quantity: int = Field(..., gt=0)
    unit_price_tyiyn: int = Field(..., ge=0)
    inventory_item_id: uuid.UUID | None = None


class EstimateLineResponse(BaseModel):
    id: uuid.UUID
    inventory_item_id: uuid.UUID | None
    name: str
    quantity: int
    unit_price_tyiyn: int
    total_price_tyiyn: int

    model_config = ConfigDict(from_attributes=True)


class EstimateCreate(BaseModel):
    service_request_id: uuid.UUID
    labor_minutes: int = Field(..., ge=0)
    labor_hourly_rate_tyiyn: int = Field(..., ge=0)
    lines: list[EstimateLineCreate] = Field(..., min_length=1)


class EstimateDecision(BaseModel):
    action: str = Field(..., description="'APPROVE' or 'REJECT'")
    reason: str | None = None


class EstimateResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    service_request_id: uuid.UUID
    version: int
    labor_minutes: int
    labor_hourly_rate_tyiyn: int
    labor_total_tyiyn: int
    materials_total_tyiyn: int
    grand_total_tyiyn: int
    status: EstimateStatusEnum
    rejection_reason: str | None
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    superseded_by_id: uuid.UUID | None
    lines: list[EstimateLineResponse]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
