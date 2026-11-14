"""Technician "on my way" signal

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-14 18:00:00

* ``assignments.en_route_at`` / ``eta_minutes``: the technician told the customer they are on
  the way (announced to live clients by the existing assignments trigger).
* ``notifications.type`` accepts ``EN_ROUTE``.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = (
    "ASSIGNMENT",
    "TECHNICIAN_DECLINED",
    "ESTIMATE_SUBMITTED",
    "ESTIMATE_DECISION",
    "COMPLETION",
    "REOPENED",
    "SLA_OVERDUE",
)
CHECK = "notification_type"  # the naming convention adds ck_notifications_


def _replace_check(values: tuple[str, ...]) -> None:
    op.drop_constraint(CHECK, "notifications", type_="check")
    listed = ", ".join(f"'{v}'" for v in values)
    op.create_check_constraint(CHECK, "notifications", f"type IN ({listed})")


def upgrade() -> None:
    op.add_column(
        "assignments", sa.Column("en_route_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("assignments", sa.Column("eta_minutes", sa.SmallInteger(), nullable=True))
    _replace_check((*OLD, "EN_ROUTE"))


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type = 'EN_ROUTE'")
    _replace_check(OLD)
    op.drop_column("assignments", "eta_minutes")
    op.drop_column("assignments", "en_route_at")
