import uuid
from datetime import datetime

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator

from app.models.enums import (
    AssignmentStatus,
    EstimateStatus,
    FileKind,
    NoteVisibility,
    Priority,
    RequestStatus,
)
from app.schemas.common import ORMModel


class RequestCreate(BaseModel):
    title: str = Field(min_length=5, max_length=120)  # REQ-02
    description: str = Field(min_length=20, max_length=3000)
    category_id: uuid.UUID
    property_id: uuid.UUID
    asset_id: uuid.UUID | None = None
    priority: Priority = Priority.NORMAL
    desired_window_start: AwareDatetime | None = None
    desired_window_end: AwareDatetime | None = None

    @model_validator(mode="after")
    def _window(self):
        s, e = self.desired_window_start, self.desired_window_end
        if (s is None) != (e is None):
            raise ValueError("desired_window_start and desired_window_end must be given together")
        if s is not None and e is not None and e <= s:
            raise ValueError("desired_window_end must be after desired_window_start")
        return self


class TransitionRequest(BaseModel):
    to_status: RequestStatus
    reason: str | None = Field(default=None, max_length=2000)
    summary: str | None = Field(default=None, max_length=3000)  # completion summary
    materials_confirmed: bool = False


class TriageUpdate(BaseModel):
    category_id: uuid.UUID | None = None
    priority: Priority | None = None
    reason: str | None = Field(default=None, max_length=2000)
    duplicate_of_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=3000)

    @model_validator(mode="after")
    def _something(self):
        if not any([self.category_id, self.priority, self.duplicate_of_id, self.note]):
            raise ValueError("provide at least one of category_id, priority, duplicate_of_id, note")
        return self


class SlaOut(BaseModel):
    due_at: datetime | None
    at_risk_at: datetime | None
    status: str | None
    budget_minutes: int
    # Signed working minutes until due (negative = overdue); null once finished (SLA-04).
    remaining_minutes: int | None = None
    paused: bool = False  # True while an estimate awaits approval (SLA-03)
    escalated_at: datetime | None = None  # set once by the escalation command (SLA-06)


class RequestSummary(BaseModel):
    id: uuid.UUID
    title: str
    status: RequestStatus
    priority: Priority
    category_id: uuid.UUID
    category_name: str
    property_id: uuid.UUID
    property_name: str
    property_address: str
    asset_id: uuid.UUID | None
    customer_id: uuid.UUID | None  # hidden from technicians (ROLE-03)
    technician_profile_id: uuid.UUID | None
    technician_name: str | None
    visit_start: datetime | None
    visit_end: datetime | None
    sla: SlaOut
    created_at: datetime


class HistoryOut(ORMModel):
    from_status: RequestStatus | None
    to_status: RequestStatus
    actor_id: uuid.UUID | None
    reason: str | None
    created_at: datetime


class AssignmentOut(BaseModel):
    id: uuid.UUID
    technician_profile_id: uuid.UUID
    technician_name: str | None
    start_at: datetime
    end_at: datetime
    timezone: str
    status: AssignmentStatus
    reason: str | None
    en_route_at: datetime | None = None  # the technician said "on my way"
    eta_minutes: int | None = None


class EnRouteIn(BaseModel):
    eta_minutes: int = Field(ge=5, le=180, description="minutes until the technician arrives")


class EnRouteOut(BaseModel):
    en_route_at: datetime
    eta_minutes: int


class NoteOut(ORMModel):
    id: uuid.UUID
    author_id: uuid.UUID
    visibility: NoteVisibility
    body: str
    created_at: datetime
    client_command_id: uuid.UUID | None = None


class NoteCreate(BaseModel):
    # Generated once by the client when the note is written; every retry reuses it (API-04).
    client_command_id: uuid.UUID
    visibility: NoteVisibility = NoteVisibility.PUBLIC
    body: str = Field(min_length=1, max_length=3000)

    @field_validator("body")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value


class FileOut(ORMModel):
    id: uuid.UUID
    kind: FileKind
    note_id: uuid.UUID | None = None
    content_type: str
    size_bytes: int
    width: int | None
    height: int | None
    uploaded_by_id: uuid.UUID
    created_at: datetime


class EstimateBrief(ORMModel):
    id: uuid.UUID
    version: int
    status: EstimateStatus
    currency: str
    total_tyiyn: int


class MaterialBrief(BaseModel):
    id: uuid.UUID
    item_name: str
    quantity: int
    unit_price_snapshot_tyiyn: int
    total_tyiyn: int
    used_at: datetime


class AllowedAction(BaseModel):
    action: str
    to_status: RequestStatus | None
    reason_required: bool


class RequestDetail(RequestSummary):
    organization_id: uuid.UUID
    description: str
    customer_name: str | None
    asset_name: str | None
    property_contact_instructions: str
    desired_window_start: datetime | None
    desired_window_end: datetime | None
    duplicate_of_id: uuid.UUID | None
    assignments: list[AssignmentOut]
    estimates: list[EstimateBrief]
    materials: list[MaterialBrief]
    notes: list[NoteOut]
    files: list[FileOut]
    history: list[HistoryOut]
    allowed_actions: list[AllowedAction]


class TransitionResult(BaseModel):
    """Outcome of a transition. ``request`` is null when the actor can no longer see the request
    (e.g. a technician who just declined the task)."""

    id: uuid.UUID
    status: RequestStatus
    request: RequestDetail | None
