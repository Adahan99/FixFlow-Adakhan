"""estimate version indexes, SLA pause marker, live-event triggers

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-13 12:00:00

* EST-02: one DRAFT and one current (AWAITING_APPROVAL/APPROVED/REJECTED) estimate per request.
* SLA-03: ``service_requests.sla_paused_at`` freezes the SLA clock during estimate approval.
* EST-01: ``estimate_lines.position`` keeps the entered line order.
* API-06: every change of a request-related row is announced with ``pg_notify`` from a trigger,
  inside the writing transaction, so the event is delivered only after COMMIT and reaches every
  API worker that LISTENs on the channel.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHANNEL = "fixflow_events"
LIVE_TABLES = (
    "service_requests",
    "assignments",
    "estimates",
    "work_notes",
    "material_usages",
    "evidence_files",
    "notifications",
    "feedback",
)


def upgrade() -> None:
    op.drop_index("uq_estimates_one_open_per_request", table_name="estimates")
    op.create_index(
        "uq_estimates_one_draft_per_request",
        "estimates",
        ["service_request_id"],
        unique=True,
        postgresql_where=sa.text("status = 'DRAFT'"),
    )
    op.create_index(
        "uq_estimates_one_current_per_request",
        "estimates",
        ["service_request_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('AWAITING_APPROVAL','APPROVED','REJECTED')"),
    )
    op.add_column(
        "service_requests", sa.Column("sla_paused_at", sa.DateTime(timezone=True), nullable=True)
    )
    # Stable display order of estimate lines (rows of one version share created_at).
    op.add_column(
        "estimate_lines",
        sa.Column("position", sa.SmallInteger(), server_default="0", nullable=False),
    )

    # Payload is deliberately small (ids + the fields needed for per-recipient filtering);
    # clients re-read the canonical state through the authorized REST endpoints.
    op.execute(
        f"""
        CREATE FUNCTION fixflow_notify_change() RETURNS trigger AS $$
        DECLARE
            r jsonb := to_jsonb(NEW);
        BEGIN
            PERFORM pg_notify('{CHANNEL}', json_build_object(
                'org', r->>'organization_id',
                'entity', TG_TABLE_NAME,
                'op', TG_OP,
                'id', r->>'id',
                'request_id', CASE WHEN TG_TABLE_NAME = 'service_requests'
                                   THEN r->>'id' ELSE r->>'service_request_id' END,
                'recipient_id', r->>'recipient_id',
                'visibility', r->>'visibility',
                'status', r->>'status'
            )::text);
            RETURN NULL;
        END
        $$ LANGUAGE plpgsql;
        """
    )
    for table in LIVE_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_{table}_notify AFTER INSERT OR UPDATE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION fixflow_notify_change()"
        )


def downgrade() -> None:
    for table in LIVE_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_notify ON {table}")
    op.execute("DROP FUNCTION IF EXISTS fixflow_notify_change()")
    op.drop_column("estimate_lines", "position")
    op.drop_column("service_requests", "sla_paused_at")
    op.drop_index("uq_estimates_one_current_per_request", table_name="estimates")
    op.drop_index("uq_estimates_one_draft_per_request", table_name="estimates")
    op.create_index(
        "uq_estimates_one_open_per_request",
        "estimates",
        ["service_request_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('DRAFT','AWAITING_APPROVAL')"),
    )
