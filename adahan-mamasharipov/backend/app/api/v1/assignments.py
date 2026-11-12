import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_membership, require_roles
from app.core.database import get_db
from app.models.assignment import Assignment, AssignmentStatusEnum
from app.models.organization import OrganizationMembership, RoleEnum
from app.models.request import RequestStatusEnum, ServiceRequest
from app.schemas.assignment import (
    AssignmentCreate,
    AssignmentReject,
    AssignmentResponse,
)
from app.services.schedule_service import create_assignment_with_conflict_check

router = APIRouter(prefix="/assignments", tags=["Assignments"])


@router.post("", response_model=AssignmentResponse)
async def create_assignment(
    data: AssignmentCreate,
    membership: Annotated[
        OrganizationMembership, Depends(require_roles(RoleEnum.DISPATCHER, RoleEnum.ADMIN))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    assignment = await create_assignment_with_conflict_check(
        session=db,
        organization_id=membership.organization_id,
        service_request_id=data.service_request_id,
        technician_id=data.technician_id,
        start_at=data.start_at,
        end_at=data.end_at,
    )
    return AssignmentResponse.model_validate(assignment)


@router.get("", response_model=list[AssignmentResponse])
async def list_assignments(
    membership: Annotated[OrganizationMembership, Depends(get_current_membership)],
    db: Annotated[AsyncSession, Depends(get_db)],
    technician_id: uuid.UUID | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
):
    stmt = select(Assignment).where(Assignment.organization_id == membership.organization_id)
    if membership.role == RoleEnum.TECHNICIAN:
        stmt = stmt.where(Assignment.technician_id == membership.user_id)
    elif technician_id:
        stmt = stmt.where(Assignment.technician_id == technician_id)

    if start_date:
        stmt = stmt.where(Assignment.end_at >= start_date)
    if end_date:
        stmt = stmt.where(Assignment.start_at <= end_date)

    res = await db.execute(stmt)
    return [AssignmentResponse.model_validate(a) for a in res.scalars().all()]


@router.post("/{assignment_id}/reject", response_model=AssignmentResponse)
async def reject_assignment(
    assignment_id: uuid.UUID,
    data: AssignmentReject,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.TECHNICIAN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = select(Assignment).where(
        Assignment.id == assignment_id,
        Assignment.organization_id == membership.organization_id,
        Assignment.technician_id == membership.user_id,
    )
    res = await db.execute(stmt)
    assignment = res.scalar_one_or_none()
    if not assignment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")

    if assignment.status not in (AssignmentStatusEnum.SCHEDULED, AssignmentStatusEnum.ACCEPTED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Can only reject task before work started",
        )

    assignment.status = AssignmentStatusEnum.REJECTED
    assignment.rejection_reason = data.reason

    # Revert request back to TRIAGED (LIFE-03)
    stmt_req = select(ServiceRequest).where(ServiceRequest.id == assignment.service_request_id)
    req = (await db.execute(stmt_req)).scalar_one_or_none()
    if req:
        req.status = RequestStatusEnum.TRIAGED

    await db.commit()
    await db.refresh(assignment)
    return AssignmentResponse.model_validate(assignment)
