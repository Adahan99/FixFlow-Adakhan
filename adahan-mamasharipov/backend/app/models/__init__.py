"""Importing this package registers every table on ``Base.metadata`` (needed by Alembic)."""

from app.core.database import Base
from app.models.catalog import (
    Asset,
    AssetServiceHistory,
    CategoryRequiredSkill,
    Property,
    PropertyCustomer,
    ServiceCategory,
    Skill,
    TechnicianAvailability,
    TechnicianProfile,
    TechnicianSkill,
    TechnicianTimeOff,
)
from app.models.comms import AuditEvent, EvidenceFile, IdempotencyKey, Notification, WorkNote
from app.models.enums import Role
from app.models.identity import AuthSession, LoginAttempt, User
from app.models.operations import (
    Assignment,
    Estimate,
    EstimateLine,
    Feedback,
    InventoryAdjustment,
    InventoryItem,
    MaintenancePlan,
    MaterialUsage,
    RequestStatusHistory,
    ServiceRequest,
    SlaEvent,
)
from app.models.organization import (
    Organization,
    OrganizationHoliday,
    OrganizationMembership,
    OrganizationWorkingHours,
)

__all__ = [
    "Asset",
    "AssetServiceHistory",
    "Assignment",
    "AuditEvent",
    "AuthSession",
    "Base",
    "CategoryRequiredSkill",
    "Estimate",
    "EstimateLine",
    "EvidenceFile",
    "Feedback",
    "IdempotencyKey",
    "InventoryAdjustment",
    "InventoryItem",
    "LoginAttempt",
    "MaintenancePlan",
    "MaterialUsage",
    "Notification",
    "Organization",
    "OrganizationHoliday",
    "OrganizationMembership",
    "OrganizationWorkingHours",
    "Property",
    "PropertyCustomer",
    "RequestStatusHistory",
    "Role",
    "ServiceCategory",
    "ServiceRequest",
    "Skill",
    "SlaEvent",
    "TechnicianAvailability",
    "TechnicianProfile",
    "TechnicianSkill",
    "TechnicianTimeOff",
    "User",
    "WorkNote",
]
