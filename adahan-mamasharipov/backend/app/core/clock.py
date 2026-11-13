"""The single source of "now" for SLA start instants, so tests can pin a wall-clock moment
(e.g. Friday 16:00 for E2E-07) while everything else still runs against real PostgreSQL."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)
