"""SLA event snapshots and indexes for SLA filters, reports and plans

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-13 18:00:00

* SLA-04: every ``sla_events`` row stores the due instant and SLA status it produced.
* API-07: indexes for SLA filters / overdue queue, report aggregations and maintenance plans.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEXES: list[tuple[str, str, list[str], str | None]] = [
    (
        "ix_requests_org_sla_running",
        "service_requests",
        ["organization_id", "sla_due_at", "sla_at_risk_at"],
        "sla_final_status IS NULL AND sla_paused_at IS NULL",
    ),
    ("ix_requests_org_priority", "service_requests", ["organization_id", "priority"], None),
    ("ix_requests_org_category", "service_requests", ["organization_id", "category_id"], None),
    (
        "ix_status_history_org_to_created",
        "request_status_history",
        ["organization_id", "to_status", "created_at"],
        None,
    ),
    (
        "ix_estimates_org_status_decided",
        "estimates",
        ["organization_id", "status", "decided_at"],
        None,
    ),
    ("ix_material_usages_org_used", "material_usages", ["organization_id", "used_at"], None),
    (
        "ix_maintenance_plans_org_active",
        "maintenance_plans",
        ["organization_id", "is_active"],
        None,
    ),
    (
        "ix_audit_org_action_created",
        "audit_events",
        ["organization_id", "action", "created_at"],
        None,
    ),
]


def upgrade() -> None:
    op.add_column("sla_events", sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("sla_events", sa.Column("sla_status", sa.String(length=16), nullable=True))
    for name, table, columns, where in INDEXES:
        op.create_index(
            name,
            table,
            columns,
            postgresql_where=sa.text(where) if where else None,
        )


def downgrade() -> None:
    for name, table, _columns, _where in reversed(INDEXES):
        op.drop_index(name, table_name=table)
    op.drop_column("sla_events", "sla_status")
    op.drop_column("sla_events", "due_at")
