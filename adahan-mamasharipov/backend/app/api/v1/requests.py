import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_membership, require_roles
from app.core.database import get_db
from app.models.organization import Organization, OrganizationMembership, RoleEnum
from app.models.property_asset import Property
from app.models.request import RequestPriorityEnum, RequestStatusEnum, ServiceRequest, SLAStatusEnum
from app.schemas.request import (
    ServiceRequestCreate,
    ServiceRequestResponse,
    ServiceRequestStatusChange,
    ServiceRequestTriage,
)
from app.services.sla_service import BUDGET_HOURS, calculate_working_deadline
from app.services.state_machine import transition_service_request

router = APIRouter(prefix="/requests", tags=["Service Requests"])


@router.get("", response_model=dict)
async def list_service_requests(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = None,
    status_filter: RequestStatusEnum | None = None,
    priority_filter: RequestPriorityEnum | None = None,
    category_id: uuid.UUID | None = None,
    sla_status_filter: SLAStatusEnum | None = None,
):
    stmt = select(ServiceRequest).where(
        ServiceRequest.organization_id == membership.organization_id
    )

    # Multi-tenancy & role isolation (ROLE-03, REQ-06)
    if membership.role == RoleEnum.CUSTOMER:
        stmt = stmt.where(ServiceRequest.customer_id == membership.user_id)

    if status_filter:
        stmt = stmt.where(ServiceRequest.status == status_filter)
    if priority_filter:
        stmt = stmt.where(ServiceRequest.priority == priority_filter)
    if category_id:
        stmt = stmt.where(ServiceRequest.category_id == category_id)
    if sla_status_filter:
        stmt = stmt.where(ServiceRequest.sla_status == sla_status_filter)

    if search:
        search_term = f"%{search}%"
        stmt = stmt.where(
            or_(
                ServiceRequest.title.ilike(search_term),
                ServiceRequest.description.ilike(search_term),
            )
        )

    # Count total
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_count = (await db.execute(count_stmt)).scalar() or 0

    # Paginate and sort by created_at desc
    stmt = stmt.order_by(desc(ServiceRequest.created_at)).offset((page - 1) * limit).limit(limit)
    res = await db.execute(stmt)
    items = res.scalars().all()

    return {
        "items": [ServiceRequestResponse.model_validate(item) for item in items],
        "total": total_count,
        "page": page,
        "limit": limit,
    }


@router.post("", response_model=ServiceRequestResponse)
async def create_service_request(
    data: ServiceRequestCreate,
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify property exists in org (ASSET-03)
    stmt_prop = select(Property).where(
        Property.id == data.property_id,
        Property.organization_id == membership.organization_id,
    )
    if membership.role == RoleEnum.CUSTOMER:
        stmt_prop = stmt_prop.where(Property.customer_id == membership.user_id)
    prop = (await db.execute(stmt_prop)).scalar_one_or_none()
    if not prop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found or does not belong to your account in this organization",
        )

    # Get org settings for SLA deadline calculation
    org_stmt = select(Organization).where(Organization.id == membership.organization_id)
    org = (await db.execute(org_stmt)).scalar_one()

    now_utc = datetime.now(UTC)
    budget = BUDGET_HOURS[data.priority]
    sla_deadline = calculate_working_deadline(
        start_utc=now_utc,
        budget_working_hours=budget,
        tz_str=org.timezone,
        holidays=org.holidays,
    )

    req = ServiceRequest(
        id=uuid.uuid4(),
        organization_id=membership.organization_id,
        customer_id=membership.user_id,
        category_id=data.category_id,
        property_id=data.property_id,
        asset_id=data.asset_id,
        title=data.title,
        description=data.description,
        priority=data.priority,
        status=RequestStatusEnum.SUBMITTED,
        desired_visit_window_start=data.desired_visit_window_start,
        desired_visit_window_end=data.desired_visit_window_end,
        sla_budget_hours=budget,
        sla_deadline=sla_deadline,
        sla_status=SLAStatusEnum.ON_TRACK,
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)
    return ServiceRequestResponse.model_validate(req)


@router.get("/{request_id}", response_model=ServiceRequestResponse)
async def get_service_request_details(
    request_id: uuid.UUID,
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = (
        select(ServiceRequest)
        .where(
            ServiceRequest.id == request_id,
            ServiceRequest.organization_id == membership.organization_id,
        )
        .options(
            selectinload(ServiceRequest.assignments),
            selectinload(ServiceRequest.estimates),
            selectinload(ServiceRequest.notes),
            selectinload(ServiceRequest.evidence_files),
        )
    )
    if membership.role == RoleEnum.CUSTOMER:
        stmt = stmt.where(ServiceRequest.customer_id == membership.user_id)

    res = await db.execute(stmt)
    req = res.scalar_one_or_none()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Service request not found"
        )
    return ServiceRequestResponse.model_validate(req)


@router.post("/{request_id}/triage", response_model=ServiceRequestResponse)
async def triage_service_request(
    request_id: uuid.UUID,
    data: ServiceRequestTriage,
    membership: Annotated[
        OrganizationMembership, Depends(require_roles(RoleEnum.DISPATCHER, RoleEnum.ADMIN))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(ServiceRequest).where(
        ServiceRequest.id == request_id,
        ServiceRequest.organization_id == membership.organization_id,
    )
    req = (await db.execute(stmt)).scalar_one_or_none()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Service request not found"
        )

    if data.category_id:
        req.category_id = data.category_id
    if data.priority and data.priority != req.priority:
        req.priority = data.priority
    if data.duplicate_of_id:
        req.duplicate_of_id = data.duplicate_of_id
    if data.triage_notes:
        req.triage_notes = data.triage_notes

    # Perform transition to TRIAGED
    req = await transition_service_request(
        session=db,
        service_request=req,
        target_status=RequestStatusEnum.TRIAGED,
        user_id=membership.user_id,
        user_role=membership.role,
        reason=data.priority_change_reason or data.triage_notes,
    )
    await db.commit()
    await db.refresh(req)
    return ServiceRequestResponse.model_validate(req)


@router.post("/{request_id}/status", response_model=ServiceRequestResponse)
async def change_service_request_status(
    request_id: uuid.UUID,
    data: ServiceRequestStatusChange,
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(ServiceRequest).where(
        ServiceRequest.id == request_id,
        ServiceRequest.organization_id == membership.organization_id,
    )
    if membership.role == RoleEnum.CUSTOMER:
        stmt = stmt.where(ServiceRequest.customer_id == membership.user_id)

    req = (await db.execute(stmt)).scalar_one_or_none()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Service request not found"
        )

    updated_req = await transition_service_request(
        session=db,
        service_request=req,
        target_status=data.status,
        user_id=membership.user_id,
        user_role=membership.role,
        reason=data.reason,
        completion_summary=data.completion_summary,
    )
    await db.commit()
    await db.refresh(updated_req)
    return ServiceRequestResponse.model_validate(updated_req)
