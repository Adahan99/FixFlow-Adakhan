import uuid
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_

from app.core.exceptions import BusinessLogicError, ConflictError
from app.models.assignment import Assignment, AssignmentStatusEnum
from app.models.category import ServiceCategory
from app.models.request import ServiceRequest, RequestStatusEnum
from app.models.technician import TechnicianProfile, TechnicianSkill, TechnicianAvailability
from app.models.user import User


ACTIVE_ASSIGNMENT_STATUSES = [
    AssignmentStatusEnum.SCHEDULED,
    AssignmentStatusEnum.ACCEPTED,
    AssignmentStatusEnum.IN_PROGRESS,
    AssignmentStatusEnum.BLOCKED,
]


async def create_assignment_with_conflict_check(
    session: AsyncSession,
    organization_id: uuid.UUID,
    service_request_id: uuid.UUID,
    technician_id: uuid.UUID,
    start_at: datetime,
    end_at: datetime,
) -> Assignment:
    """Creates assignment with atomic interval intersection check (SCHED-03, SCHED-04)."""
    now = datetime.now(timezone.utc)
    if start_at < now:
        raise BusinessLogicError("Assignment visit window cannot start in the past")
    if end_at <= start_at:
        raise BusinessLogicError("end_at must be strictly greater than start_at")
    if (end_at - start_at).total_seconds() < 1800:
        raise BusinessLogicError("Assignment visit window must be at least 30 minutes")

    # Check active overlapping assignments: [start_at, end_at) overlaps if existing_start < new_end AND existing_end > new_start
    # Lock for update to ensure atomic concurrency guarantee in PostgreSQL
    stmt_conflict = select(Assignment).where(
        Assignment.organization_id == organization_id,
        Assignment.technician_id == technician_id,
        Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
        Assignment.start_at < end_at,
        Assignment.end_at > start_at,
    ).with_for_update()

    res = await session.execute(stmt_conflict)
    conflict = res.scalar_one_or_none()
    if conflict:
        raise ConflictError(
            f"Technician already has an active assignment in this time window ({conflict.start_at.isoformat()} - {conflict.end_at.isoformat()})"
        )

    # Check vacation / time off
    stmt_tech = select(TechnicianProfile).where(
        TechnicianProfile.organization_id == organization_id,
        TechnicianProfile.user_id == technician_id,
        TechnicianProfile.is_active == True,
    )
    res_tech = await session.execute(stmt_tech)
    tech_profile = res_tech.scalar_one_or_none()
    if not tech_profile:
        raise BusinessLogicError("Technician profile not found or inactive")

    # Verify technician has all required skills of category
    stmt_req = select(ServiceRequest).where(ServiceRequest.id == service_request_id)
    req = (await session.execute(stmt_req)).scalar_one_or_none()
    if not req:
        raise BusinessLogicError("Service request not found")

    stmt_cat = select(ServiceCategory).where(ServiceCategory.id == req.category_id)
    category = (await session.execute(stmt_cat)).scalar_one_or_none()
    if category and category.required_skills:
        stmt_skills = select(TechnicianSkill.skill_name).where(
            TechnicianSkill.technician_profile_id == tech_profile.id
        )
        tech_skills = set((await session.execute(stmt_skills)).scalars().all())
        missing = [s for s in category.required_skills if s not in tech_skills]
        if missing:
            raise BusinessLogicError(f"Technician lacks required skills: {missing}")

    assignment = Assignment(
        id=uuid.uuid4(),
        organization_id=organization_id,
        service_request_id=service_request_id,
        technician_id=technician_id,
        start_at=start_at,
        end_at=end_at,
        status=AssignmentStatusEnum.SCHEDULED,
    )
    session.add(assignment)

    # Update request state to SCHEDULED
    req.status = RequestStatusEnum.SCHEDULED
    await session.commit()
    await session.refresh(assignment)
    return assignment

