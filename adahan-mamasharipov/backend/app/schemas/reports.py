"""Report payloads (REPORT-01..05). Money is integer tyiyn (1 KGS = 100 tyiyn)."""

import uuid
from datetime import date

from pydantic import BaseModel


class Period(BaseModel):
    date_from: date
    date_to: date  # inclusive
    timezone: str


class SummaryReport(BaseModel):
    period: Period
    created: int
    by_status: dict[str, int]
    open_now: int
    overdue_now: int
    upcoming_visits: int  # active visits starting within the next 7 days
    completions: int  # transitions to COMPLETED inside the period


class DailyPoint(BaseModel):
    date: date
    created: int
    completed: int


class DailyReport(BaseModel):
    period: Period
    days: list[DailyPoint]


class DistributionBucket(BaseModel):
    key: str
    label: str
    count: int


class DistributionReport(BaseModel):
    period: Period
    by: str
    buckets: list[DistributionBucket]


class UtilizationRow(BaseModel):
    technician_id: uuid.UUID
    full_name: str
    scheduled_minutes: int
    available_minutes: int
    utilization_percent: float


class UtilizationReport(BaseModel):
    period: Period
    method: str
    technicians: list[UtilizationRow]
    scheduled_minutes: int
    available_minutes: int
    utilization_percent: float


class FinancialsReport(BaseModel):
    period: Period
    currency: str
    approved_estimates_count: int
    approved_estimates_total_tyiyn: int
    approved_labor_total_tyiyn: int
    approved_materials_total_tyiyn: int
    materials_used_count: int
    materials_used_cost_tyiyn: int
