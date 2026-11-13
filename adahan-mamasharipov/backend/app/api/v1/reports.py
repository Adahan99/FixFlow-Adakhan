"""Reports for dispatchers and organization admins (REPORT-01..05); all numbers come from SQL."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import DB, OrgContext, require_roles
from app.models.enums import Role
from app.schemas.reports import (
    DailyReport,
    DistributionReport,
    FinancialsReport,
    SummaryReport,
    UtilizationReport,
)
from app.services import reports as svc

router = APIRouter(prefix="/reports", tags=["Reports"])
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]


async def _scope(
    ctx: Staff,
    db: DB,
    date_from: Annotated[date | None, Query(description="local date, inclusive")] = None,
    date_to: Annotated[date | None, Query(description="local date, inclusive")] = None,
    category_id: uuid.UUID | None = None,
    technician_id: Annotated[uuid.UUID | None, Query(description="technician profile id")] = None,
) -> svc.Scope:
    return await svc.make_scope(
        db, ctx.organization_id, date_from, date_to, category_id, technician_id
    )


ScopeDep = Annotated[svc.Scope, Depends(_scope)]


@router.get("/summary", response_model=SummaryReport)
async def summary(scope: ScopeDep, db: DB):
    return await svc.summary(db, scope)


@router.get("/daily", response_model=DailyReport)
async def daily(
    ctx: Staff,
    db: DB,
    days: Annotated[int, Query(ge=1, le=90)] = 14,
    date_to: Annotated[date | None, Query(description="last local date, inclusive")] = None,
    category_id: uuid.UUID | None = None,
    technician_id: uuid.UUID | None = None,
):
    """New vs completed per local day, zero-filled, for ``days`` days ending ``date_to``."""
    scope = await svc.make_scope(
        db, ctx.organization_id, None, date_to, category_id, technician_id, default_days=days
    )
    return await svc.daily(db, scope)


@router.get("/distribution", response_model=DistributionReport)
async def distribution(scope: ScopeDep, db: DB, by: Literal["priority", "category"] = "priority"):
    return await svc.distribution(db, scope, by)


@router.get("/utilization", response_model=UtilizationReport)
async def utilization(scope: ScopeDep, db: DB):
    return await svc.utilization(db, scope)


@router.get("/financials", response_model=FinancialsReport)
async def financials(scope: ScopeDep, db: DB):
    """Approved estimate amounts and the cost of materials used - not revenue (REPORT-04)."""
    return await svc.financials(db, scope)
