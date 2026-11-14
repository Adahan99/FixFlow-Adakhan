"""Requests, assignments, estimates, inventory, maintenance plans (REQ, SCHED, EST, INV, PM)."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    CURRENCY,
    TenantModel,
    check,
    enum_col,
    org_fk,
    org_unique,
)
from app.models.enums import (
    AssignmentStatus,
    EstimateStatus,
    Priority,
    Recurrence,
    RequestStatus,
    SlaEventKind,
)

_ACTIVE_ASSIGNMENT_SQL = "status IN ('SCHEDULED','ACCEPTED','IN_PROGRESS','BLOCKED')"


class MaintenancePlan(TenantModel):
    __tablename__ = "maintenance_plans"
    __table_args__ = (
        org_unique("maintenance_plans"),
        org_fk("maintenance_plans", "asset_id", "assets"),
        org_fk("maintenance_plans", "category_id", "service_categories"),
        Index("ix_maintenance_plans_org_active", "organization_id", "is_active"),
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    priority: Mapped[Priority] = enum_col(
        Priority, "plan_priority", default=Priority.NORMAL, nullable=False
    )
    first_date: Mapped[date] = mapped_column(Date, nullable=False)
    recurrence: Mapped[Recurrence] = enum_col(Recurrence, "recurrence", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


class ServiceRequest(TenantModel):
    __tablename__ = "service_requests"
    __table_args__ = (
        org_unique("service_requests"),
        org_fk("service_requests", "category_id", "service_categories"),
        org_fk("service_requests", "property_id", "properties"),
        org_fk("service_requests", "asset_id", "assets"),
        org_fk("service_requests", "duplicate_of_id", "service_requests"),
        org_fk("service_requests", "maintenance_plan_id", "maintenance_plans"),
        ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            [
                "organization_memberships.organization_id",
                "organization_memberships.user_id",
            ],
            name="fk_service_requests_customer_membership",
        ),
        # One generated request per plan event (PM-03).
        UniqueConstraint(
            "maintenance_plan_id", "maintenance_event_date", name="uq_requests_plan_event"
        ),
        check("title_length", "char_length(title) BETWEEN 5 AND 120"),
        check("description_length", "char_length(description) BETWEEN 20 AND 3000"),
        check(
            "desired_window_order",
            "desired_window_end IS NULL OR desired_window_start IS NULL "
            "OR desired_window_end > desired_window_start",
        ),
        check("sla_budget_positive", "sla_budget_minutes > 0"),
        check("not_own_duplicate", "duplicate_of_id IS NULL OR duplicate_of_id <> id"),
        Index("ix_requests_org_status", "organization_id", "status"),
        Index("ix_requests_org_created", "organization_id", "created_at"),
        Index("ix_requests_org_sla_due", "organization_id", "sla_due_at"),
        # SLA filters, overdue queue and escalation scan only running clocks (SLA-04/06, API-07).
        Index(
            "ix_requests_org_sla_running",
            "organization_id",
            "sla_due_at",
            "sla_at_risk_at",
            postgresql_where=text("sla_final_status IS NULL AND sla_paused_at IS NULL"),
        ),
        Index("ix_requests_org_priority", "organization_id", "priority"),
        Index("ix_requests_org_category", "organization_id", "category_id"),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    maintenance_plan_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    maintenance_event_date: Mapped[date | None] = mapped_column(Date)

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[Priority] = enum_col(
        Priority, "request_priority", default=Priority.NORMAL, nullable=False
    )
    status: Mapped[RequestStatus] = enum_col(
        RequestStatus, "request_status", default=RequestStatus.SUBMITTED, nullable=False
    )
    desired_window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    desired_window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # SLA (SLA-02..05): the due time is derived from working-hour calendar + SlaEvent history.
    sla_budget_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Moment at which the remaining SLA time drops to 25% of the budget (AT_RISK, SLA-04).
    sla_at_risk_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set while an estimate awaits approval: the SLA clock is frozen at this instant (SLA-03).
    sla_paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sla_final_status: Mapped[str | None] = mapped_column(String(16))
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RequestStatusHistory(TenantModel):
    __tablename__ = "request_status_history"
    __table_args__ = (
        org_unique("request_status_history"),
        org_fk("request_status_history", "service_request_id", "service_requests"),
        Index("ix_status_history_request_created", "service_request_id", "created_at"),
        # Completions / reports by period (REPORT-01/02).
        Index("ix_status_history_org_to_created", "organization_id", "to_status", "created_at"),
    )

    service_request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    from_status: Mapped[RequestStatus | None] = enum_col(
        RequestStatus, "history_from_status", nullable=True
    )
    to_status: Mapped[RequestStatus] = enum_col(RequestStatus, "history_to_status", nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    reason: Mapped[str | None] = mapped_column(Text)


class SlaEvent(TenantModel):
    __tablename__ = "sla_events"
    __table_args__ = (
        org_unique("sla_events"),
        org_fk("sla_events", "service_request_id", "service_requests"),
        Index("ix_sla_events_request_time", "service_request_id", "occurred_at"),
        # An escalation can be recorded once per request (SLA-06).
        Index(
            "uq_sla_events_one_escalation",
            "service_request_id",
            unique=True,
            postgresql_where=text("kind = 'ESCALATED'"),
        ),
    )

    service_request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    kind: Mapped[SlaEventKind] = enum_col(SlaEventKind, "sla_event_kind", nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Snapshot after the event (SLA-04): the due instant and status it produced.
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sla_status: Mapped[str | None] = mapped_column(String(16))
    data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class Assignment(TenantModel):
    __tablename__ = "assignments"
    __table_args__ = (
        org_unique("assignments"),
        org_fk("assignments", "service_request_id", "service_requests"),
        org_fk("assignments", "technician_profile_id", "technician_profiles"),
        check("end_after_start", "end_at > start_at"),
        check("min_duration_30m", "end_at - start_at >= interval '30 minutes'"),
        # SCHED-03/04: no two active visits of one technician may overlap, [start_at, end_at).
        ExcludeConstraint(
            ("technician_profile_id", "="),
            (text("tstzrange(start_at, end_at, '[)')"), "&&"),
            where=text(_ACTIVE_ASSIGNMENT_SQL),
            using="gist",
            name="ex_assignments_technician_no_overlap",
        ),
        # At most one active assignment per request.
        Index(
            "uq_assignments_one_active_per_request",
            "service_request_id",
            unique=True,
            postgresql_where=text(_ACTIVE_ASSIGNMENT_SQL),
        ),
        Index("ix_assignments_org_start", "organization_id", "start_at"),
    )

    service_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    technician_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)  # IANA, DATA-03
    status: Mapped[AssignmentStatus] = enum_col(
        AssignmentStatus, "assignment_status", default=AssignmentStatus.SCHEDULED, nullable=False
    )
    reason: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    # "On my way": set by the assigned technician before the visit (see api/v1/en_route.py).
    en_route_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    eta_minutes: Mapped[int | None] = mapped_column(SmallInteger)


class Feedback(TenantModel):
    __tablename__ = "feedback"
    __table_args__ = (
        org_unique("feedback"),
        org_fk("feedback", "service_request_id", "service_requests"),
        ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            [
                "organization_memberships.organization_id",
                "organization_memberships.user_id",
            ],
            name="fk_feedback_customer_membership",
        ),
        UniqueConstraint("service_request_id", name="uq_feedback_request"),
        check("rating_range", "rating BETWEEN 1 AND 5"),
    )

    service_request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)


class Estimate(TenantModel):
    __tablename__ = "estimates"
    __table_args__ = (
        org_unique("estimates"),
        org_fk("estimates", "service_request_id", "service_requests"),
        org_fk("estimates", "supersedes_id", "estimates"),
        UniqueConstraint("service_request_id", "version", name="uq_estimates_request_version"),
        Index("ix_estimates_org_status_decided", "organization_id", "status", "decided_at"),
        check("currency_kgs", f"currency = '{CURRENCY}'"),
        check("labor_non_negative", "labor_minutes >= 0 AND labor_rate_per_hour_tyiyn >= 0"),
        check(
            "totals_consistent",
            "total_tyiyn = labor_total_tyiyn + materials_total_tyiyn "
            "AND labor_total_tyiyn >= 0 AND materials_total_tyiyn >= 0",
        ),
        # At most one draft and at most one current (submitted, not superseded) version per
        # request (EST-02); submitting a new version supersedes the current one atomically.
        Index(
            "uq_estimates_one_draft_per_request",
            "service_request_id",
            unique=True,
            postgresql_where=text("status = 'DRAFT'"),
        ),
        Index(
            "uq_estimates_one_current_per_request",
            "service_request_id",
            unique=True,
            postgresql_where=text("status IN ('AWAITING_APPROVAL','APPROVED','REJECTED')"),
        ),
    )

    service_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[EstimateStatus] = enum_col(
        EstimateStatus, "estimate_status", default=EstimateStatus.DRAFT, nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), default=CURRENCY, nullable=False)
    labor_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    labor_rate_per_hour_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    labor_total_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    materials_total_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(Text)


class EstimateLine(TenantModel):
    __tablename__ = "estimate_lines"
    __table_args__ = (
        org_unique("estimate_lines"),
        org_fk("estimate_lines", "estimate_id", "estimates"),
        org_fk("estimate_lines", "inventory_item_id", "inventory_items"),
        check("quantity_positive", "quantity > 0"),
        check("price_non_negative", "unit_price_tyiyn >= 0"),
        check("total_consistent", "total_tyiyn = quantity * unit_price_tyiyn"),
    )

    estimate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    inventory_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)


class InventoryItem(TenantModel):
    __tablename__ = "inventory_items"
    __table_args__ = (
        org_unique("inventory_items"),
        UniqueConstraint("organization_id", "code", name="uq_inventory_org_code"),
        check("quantity_non_negative", "quantity >= 0"),
        check("threshold_non_negative", "reorder_threshold >= 0"),
        check("price_non_negative", "unit_price_tyiyn >= 0"),
    )

    code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), default="pcs", nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reorder_threshold: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_price_tyiyn: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class InventoryAdjustment(TenantModel):
    """Restock / correction ledger entry: quantity, reason, author, time (INV-02)."""

    __tablename__ = "inventory_adjustments"
    __table_args__ = (
        org_unique("inventory_adjustments"),
        org_fk("inventory_adjustments", "inventory_item_id", "inventory_items"),
        check("delta_non_zero", "delta <> 0"),
        check("quantity_after_non_negative", "quantity_after >= 0"),
    )

    inventory_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


class MaterialUsage(TenantModel):
    __tablename__ = "material_usages"
    __table_args__ = (
        org_unique("material_usages"),
        org_fk("material_usages", "service_request_id", "service_requests"),
        org_fk("material_usages", "inventory_item_id", "inventory_items"),
        org_fk("material_usages", "technician_profile_id", "technician_profiles"),
        # Command ids are unique per organization and survive restarts (INV-05, API-04).
        UniqueConstraint("organization_id", "client_command_id", name="uq_material_usage_command"),
        Index("ix_material_usages_org_used", "organization_id", "used_at"),
        check("quantity_positive", "quantity > 0"),
        check("snapshot_non_negative", "unit_price_snapshot_tyiyn >= 0"),
        check("total_consistent", "total_tyiyn = quantity * unit_price_snapshot_tyiyn"),
    )

    client_command_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    service_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    inventory_item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    technician_profile_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_snapshot_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_tyiyn: Mapped[int] = mapped_column(BigInteger, nullable=False)
    used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
