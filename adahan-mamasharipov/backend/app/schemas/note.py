import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.note import NoteVisibilityEnum


class WorkNoteCreate(BaseModel):
    service_request_id: uuid.UUID
    content: str
    visibility: NoteVisibilityEnum = NoteVisibilityEnum.PUBLIC
    client_command_id: uuid.UUID | None = None


class WorkNoteResponse(BaseModel):
    id: uuid.UUID
    client_command_id: uuid.UUID | None
    organization_id: uuid.UUID
    service_request_id: uuid.UUID
    author_id: uuid.UUID
    visibility: NoteVisibilityEnum
    content: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
