import uuid
from datetime import datetime, time

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.models.enums import AssignmentStatus, RequestStatus
from app.schemas.common import ORMModel
from app.schemas.organization import SkillBrief

# ----------------------------------------------------------------------------- technicians --


class TechnicianCreate(BaseModel):
    user_id: uuid.UUID
    phone: str | None = Field(default=None, max_length=64)
    skill_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class TechnicianUpdate(BaseModel):
    phone: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class TechnicianOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    phone: str | None
    is_active: bool
    skills: list[SkillBrief]


class SkillsSet(BaseModel):
    skill_ids: list[uuid.UUID] = Field(max_length=50)


class AvailabilityInterval(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday; times are organization-local")
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def _ordered(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class AvailabilitySet(BaseModel):
    intervals: list[AvailabilityInterval] = Field(max_length=70)

    @model_validator(mode="after")
    def _no_overlap(self):
        by_day: dict[int, list[AvailabilityInterval]] = {}
        for iv in self.intervals:
            by_day.setdefault(iv.weekday, []).append(iv)
        for day, items in by_day.items():
            items.sort(key=lambda i: i.start_time)
            for a, b in zip(items, items[1:], strict=False):
                if b.start_time < a.end_time:
                    raise ValueError(f"overlapping intervals on weekday {day}")
        return self


class TimeOffCreate(BaseModel):
    start_at: AwareDatetime
    end_at: AwareDatetime
    reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _ordered(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class TimeOffOut(ORMModel):
    id: uuid.UUID
    start_at: datetime
    end_at: datetime
    reason: str | None


# ----------------------------------------------------------------------------- assignments --


class AssignmentCreate(BaseModel):
    service_request_id: uuid.UUID
    technician_profile_id: uuid.UUID
    start_at: AwareDatetime
    end_at: AwareDatetime


class AssignmentReschedule(BaseModel):
    technician_profile_id: uuid.UUID | None = None
    start_at: AwareDatetime
    end_at: AwareDatetime
    reason: str | None = Field(default=None, max_length=2000)


class AssignmentView(BaseModel):
    id: uuid.UUID
    service_request_id: uuid.UUID
    technician_profile_id: uuid.UUID
    technician_name: str | None
    start_at: datetime
    end_at: datetime
    timezone: str
    status: AssignmentStatus
    reason: str | None


class Candidate(BaseModel):
    technician_profile_id: uuid.UUID
    full_name: str
    email: str
    is_active: bool
    eligible: bool
    has_skills: bool
    missing_skills: list[str]
    is_available: bool
    on_time_off: bool
    has_conflict: bool
    load_minutes: int
    reasons: list[str]


# ----------------------------------------------------------------------------- timeline -----


class TimelineWindow(BaseModel):
    start_at: datetime
    end_at: datetime


class TimelineAssignment(BaseModel):
    id: uuid.UUID
    service_request_id: uuid.UUID
    request_title: str
    request_status: RequestStatus
    status: AssignmentStatus
    start_at: datetime
    end_at: datetime
    issues: list[str]


class TimelineTechnician(BaseModel):
    technician_profile_id: uuid.UUID
    full_name: str
    is_active: bool
    availability: list[TimelineWindow]
    time_off: list[TimeOffOut]
    assignments: list[TimelineAssignment]
    assigned_minutes: int
    available_minutes: int
    utilization_percent: float | None


class Timeline(BaseModel):
    timezone: str
    range_start: datetime
    range_end: datetime
    technicians: list[TimelineTechnician]
