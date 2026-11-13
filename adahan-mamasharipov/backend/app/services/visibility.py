"""Row-level visibility of service requests per role (ROLE-03, REQ-06)."""

import uuid
from typing import Protocol

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Assignment, ServiceRequest, TechnicianProfile
from app.models.enums import ACTIVE_ASSIGNMENT_STATUSES, AssignmentStatus, Role


class Scope(Protocol):
    """Who is asking: satisfied by OrgContext and by the live-stream Viewer."""

    @property
    def organization_id(self) -> uuid.UUID: ...

    @property
    def user_id(self) -> uuid.UUID: ...

    @property
    def role(self) -> Role: ...


# A technician keeps seeing a task after finishing it, but not after declining/being unassigned.
TECHNICIAN_VISIBLE_ASSIGNMENT_STATUSES = (*ACTIVE_ASSIGNMENT_STATUSES, AssignmentStatus.COMPLETED)


def visible_request_ids(ctx: Scope) -> Select:
    """Subquery of request ids the caller may see (staff: all of the organization)."""
    stmt = select(ServiceRequest.id).where(ServiceRequest.organization_id == ctx.organization_id)
    if ctx.role == Role.CUSTOMER:
        stmt = stmt.where(ServiceRequest.customer_id == ctx.user_id)
    elif ctx.role == Role.TECHNICIAN:
        stmt = stmt.where(
            ServiceRequest.id.in_(
                select(Assignment.service_request_id)
                .join(
                    TechnicianProfile,
                    (TechnicianProfile.id == Assignment.technician_profile_id)
                    & (TechnicianProfile.organization_id == Assignment.organization_id),
                )
                .where(
                    Assignment.organization_id == ctx.organization_id,
                    TechnicianProfile.user_id == ctx.user_id,
                    Assignment.status.in_(TECHNICIAN_VISIBLE_ASSIGNMENT_STATUSES),
                )
            )
        )
    return stmt


async def get_visible_request(
    db: AsyncSession, ctx: Scope, request_id: uuid.UUID
) -> ServiceRequest | None:
    """None when the request does not exist OR is not visible: callers answer 404 either way."""
    return (
        await db.execute(
            select(ServiceRequest).where(
                ServiceRequest.id == request_id,
                ServiceRequest.id.in_(visible_request_ids(ctx)),
            )
        )
    ).scalar_one_or_none()


async def technician_profile_id(db: AsyncSession, ctx: Scope) -> uuid.UUID | None:
    return (
        await db.execute(
            select(TechnicianProfile.id).where(
                TechnicianProfile.organization_id == ctx.organization_id,
                TechnicianProfile.user_id == ctx.user_id,
                TechnicianProfile.is_active,
            )
        )
    ).scalar_one_or_none()
