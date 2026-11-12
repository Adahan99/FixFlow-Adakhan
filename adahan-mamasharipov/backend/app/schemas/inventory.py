import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InventoryItemCreate(BaseModel):
    code: str
    name: str
    unit: str = "pcs"
    quantity: int = Field(0, ge=0)
    reorder_threshold: int = Field(5, ge=0)
    price_tyiyn: int = Field(..., ge=0)


class InventoryRestock(BaseModel):
    quantity: int = Field(..., gt=0)
    reason: str


class MaterialUsageCreate(BaseModel):
    client_command_id: uuid.UUID
    service_request_id: uuid.UUID
    inventory_item_id: uuid.UUID
    quantity: int = Field(..., gt=0)


class InventoryItemResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    code: str
    name: str
    unit: str
    quantity: int
    reorder_threshold: int
    price_tyiyn: int
    is_low_stock: bool = False
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MaterialUsageResponse(BaseModel):
    id: uuid.UUID
    client_command_id: uuid.UUID
    organization_id: uuid.UUID
    service_request_id: uuid.UUID
    inventory_item_id: uuid.UUID
    technician_id: uuid.UUID
    quantity: int
    price_tyiyn_snapshot: int
    total_tyiyn: int
    used_at: datetime

    model_config = ConfigDict(from_attributes=True)
