"""Inventory items, restocking and material usage (INV-01..06). Money in integer tyiyn."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel
from app.schemas.estimates import MAX_MONEY_TYIYN

MAX_QUANTITY = 1_000_000


class InventoryItemCreate(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)
    unit: str = Field(default="pcs", min_length=1, max_length=32)
    quantity: int = Field(default=0, ge=0, le=MAX_QUANTITY)  # opening balance, logged (INV-02)
    reorder_threshold: int = Field(default=0, ge=0, le=MAX_QUANTITY)
    unit_price_tyiyn: int = Field(ge=0, le=MAX_MONEY_TYIYN)


class InventoryItemUpdate(BaseModel):
    """Stock levels change only through restock and usage, never by editing (INV-02)."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    reorder_threshold: int | None = Field(default=None, ge=0, le=MAX_QUANTITY)
    unit_price_tyiyn: int | None = Field(default=None, ge=0, le=MAX_MONEY_TYIYN)
    is_active: bool | None = None


class InventoryItemOut(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    unit: str
    quantity: int
    reorder_threshold: int
    unit_price_tyiyn: int
    is_active: bool
    is_low_stock: bool


class RestockIn(BaseModel):
    quantity: int = Field(gt=0, le=MAX_QUANTITY)
    reason: str = Field(min_length=1, max_length=255)


class AdjustmentOut(ORMModel):
    id: uuid.UUID
    inventory_item_id: uuid.UUID
    delta: int
    quantity_after: int
    reason: str
    actor_id: uuid.UUID | None
    created_at: datetime


class MaterialUseIn(BaseModel):
    # Generated once by the client when the action is taken; retries reuse it (INV-05, API-04).
    client_command_id: uuid.UUID
    inventory_item_id: uuid.UUID
    quantity: int = Field(gt=0, le=MAX_QUANTITY)


class MaterialUsageOut(BaseModel):
    id: uuid.UUID
    client_command_id: uuid.UUID
    service_request_id: uuid.UUID
    inventory_item_id: uuid.UUID
    item_name: str
    unit: str
    quantity: int
    unit_price_snapshot_tyiyn: int
    total_tyiyn: int
    technician_profile_id: uuid.UUID
    used_at: datetime
