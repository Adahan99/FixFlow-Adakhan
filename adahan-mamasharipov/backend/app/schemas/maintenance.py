import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.models.maintenance import RecurrenceEnum
from app.models.request import RequestPriorityEnum


class MaintenancePlanCreate(BaseModel):
    asset_id: uuid.UUID
    category_id: uuid.UUID
    title: str
    description: str = ""
    priority: RequestPriorityEnum = RequestPriorityEnum.NORMAL
    first_date: date
    recurrence: RecurrenceEnum = RecurrenceEnum.MONTHLY


class MaintenancePlanResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    asset_id: uuid.UUID
    category_id: uuid.UUID
    title: str
    description: str
    priority: RequestPriorityEnum
    first_date: date
    recurrence: RecurrenceEnum
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MaintenanceTriggerRequest(BaseModel):
    as_of: date | None = None
