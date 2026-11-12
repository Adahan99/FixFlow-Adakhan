import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.models.property_asset import AssetStatusEnum


class PropertyCreate(BaseModel):
    name: str
    address: str
    contact_instructions: str = ""
    customer_id: uuid.UUID | None = None


class PropertyResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    customer_id: uuid.UUID | None
    name: str
    address: str
    contact_instructions: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AssetCreate(BaseModel):
    property_id: uuid.UUID
    code: str
    name: str
    type: str
    serial_number: str | None = None
    installed_at: date | None = None
    status: AssetStatusEnum = AssetStatusEnum.ACTIVE
    notes: str = ""


class AssetUpdate(BaseModel):
    name: str | None = None
    type: str | None = None
    serial_number: str | None = None
    installed_at: date | None = None
    status: AssetStatusEnum | None = None
    notes: str | None = None


class AssetResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    property_id: uuid.UUID
    code: str
    name: str
    type: str
    serial_number: str | None
    installed_at: date | None
    status: AssetStatusEnum
    notes: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
