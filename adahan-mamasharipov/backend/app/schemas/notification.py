import uuid
from datetime import datetime
from pydantic import BaseModel
from app.models.notification import NotificationTypeEnum


class NotificationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    message: str
    notification_type: NotificationTypeEnum
    service_request_id: uuid.UUID | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime

    class Config:
        from_attributes = True

