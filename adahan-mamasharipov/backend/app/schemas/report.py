from datetime import date
from pydantic import BaseModel


class StatusCount(BaseModel):
    status: str
    count: int


class CategoryCount(BaseModel):
    category_name: str
    count: int


class DailyTrendPoint(BaseModel):
    date: str
    created_count: int
    completed_count: int


class TechnicianLoadInfo(BaseModel):
    technician_id: str
    technician_name: str
    assigned_minutes: int
    available_minutes: int
    utilization_percentage: float


class DashboardMetricsResponse(BaseModel):
    total_requests: int
    open_requests: int
    overdue_requests: int
    completed_period_count: int
    technician_overall_utilization_percentage: float
    total_approved_estimates_tyiyn: int
    total_materials_used_cost_tyiyn: int
    status_breakdown: list[StatusCount]
    category_breakdown: list[CategoryCount]
    daily_14_days_trend: list[DailyTrendPoint]
    technicians_load: list[TechnicianLoadInfo]

