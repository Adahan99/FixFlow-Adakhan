"""Domain enums. Values match the requirements document exactly."""

import enum


class Role(enum.StrEnum):
    CUSTOMER = "CUSTOMER"
    DISPATCHER = "DISPATCHER"
    ORG_ADMIN = "ORG_ADMIN"
    TECHNICIAN = "TECHNICIAN"


class RequestStatus(enum.StrEnum):
    SUBMITTED = "SUBMITTED"
    TRIAGED = "TRIAGED"
    SCHEDULED = "SCHEDULED"
    ACCEPTED = "ACCEPTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CLOSED = "CLOSED"
    CANCELED = "CANCELED"
    BLOCKED = "BLOCKED"
    REOPENED = "REOPENED"


class Priority(enum.StrEnum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"


class AssetStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"
    RETIRED = "RETIRED"


class AssignmentStatus(enum.StrEnum):
    SCHEDULED = "SCHEDULED"
    ACCEPTED = "ACCEPTED"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    DECLINED = "DECLINED"
    CANCELED = "CANCELED"


# Statuses that occupy a technician's time (SCHED-03).
ACTIVE_ASSIGNMENT_STATUSES = (
    AssignmentStatus.SCHEDULED,
    AssignmentStatus.ACCEPTED,
    AssignmentStatus.IN_PROGRESS,
    AssignmentStatus.BLOCKED,
)


class EstimateStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class NoteVisibility(enum.StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"


class FileKind(enum.StrEnum):
    REQUEST_IMAGE = "REQUEST_IMAGE"
    COMPLETION_PHOTO = "COMPLETION_PHOTO"
    NOTE_ATTACHMENT = "NOTE_ATTACHMENT"


class NotificationType(enum.StrEnum):
    ASSIGNMENT = "ASSIGNMENT"
    TECHNICIAN_DECLINED = "TECHNICIAN_DECLINED"
    ESTIMATE_SUBMITTED = "ESTIMATE_SUBMITTED"
    ESTIMATE_DECISION = "ESTIMATE_DECISION"
    COMPLETION = "COMPLETION"
    REOPENED = "REOPENED"
    SLA_OVERDUE = "SLA_OVERDUE"
    EN_ROUTE = "EN_ROUTE"


class Recurrence(enum.StrEnum):
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"


class SlaEventKind(enum.StrEnum):
    STARTED = "STARTED"
    PAUSED = "PAUSED"
    RESUMED = "RESUMED"
    PRIORITY_CHANGED = "PRIORITY_CHANGED"
    COMPLETED = "COMPLETED"
    ESCALATED = "ESCALATED"
