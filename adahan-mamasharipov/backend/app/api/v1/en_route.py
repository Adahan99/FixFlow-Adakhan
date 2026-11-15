"""Technician "on my way": tells the customer the visit is starting and when to expect it."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import and_, select

from app.api.deps import DB, OrgContext, require_roles
from app.core.exceptions import BusinessRuleError, ForbiddenError, NotFoundError
from app.models import Assignment, TechnicianProfile
from app.models.enums import ACTIVE_ASSIGNMENT_STATUSES, NotificationType, RequestStatus, Role
from app.schemas.requests import EnRouteIn, EnRouteOut
from app.services.notifications import notify
from app.services.visibility import get_visible_request

router = APIRouter(tags=["Requests"])
EN_ROUTE_STATUSES = (RequestStatus.SCHEDULED, RequestStatus.ACCEPTED)


@router.post("/requests/{request_id}/en-route", response_model=EnRouteOut)
async def post_en_route(
    request_id: uuid.UUID,
    data: EnRouteIn,
    db: DB,
    ctx: OrgContext = Depends(require_roles(Role.TECHNICIAN)),
):
    """The assigned technician announces they are on the way (ETA in minutes).

    Allowed while the visit is SCHEDULED or ACCEPTED. Repeating the call with another ETA updates
    it and tells the customer again; repeating it with the same ETA changes nothing.
    """
    request = await get_visible_request(db, ctx, request_id)
    if request is None:
        raise NotFoundError("Service request")
    assignment = (
        await db.execute(
            select(Assignment)
            .join(
                TechnicianProfile,
                and_(
                    TechnicianProfile.id == Assignment.technician_profile_id,
                    TechnicianProfile.organization_id == Assignment.organization_id,
                ),
            )
            .where(
                Assignment.organization_id == ctx.organization_id,
                Assignment.service_request_id == request.id,
                Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
                TechnicianProfile.user_id == ctx.user_id,
            )
        )
    ).scalar_one_or_none()
    if assignment is None:
        raise ForbiddenError("This request is not assigned to you")
    if request.status not in EN_ROUTE_STATUSES:
        raise BusinessRuleError(
            "You can only announce the trip for a scheduled or accepted visit", "NOT_EN_ROUTE_STATE"
        )

    if assignment.en_route_at is None or assignment.eta_minutes != data.eta_minutes:
        assignment.en_route_at = datetime.now(UTC)
        assignment.eta_minutes = data.eta_minutes
        notify(
            db,
            ctx.organization_id,
            {request.customer_id},
            NotificationType.EN_ROUTE,
            f"Your technician is on the way (about {data.eta_minutes} min)",
            f"Request '{request.title}': the technician is heading to you.",
            request.id,
        )
    en_route_at = assignment.en_route_at
    eta_minutes = assignment.eta_minutes
    if en_route_at is None or eta_minutes is None:  # unreachable: set just above
        raise BusinessRuleError("ETA was not recorded", "NOT_EN_ROUTE_STATE")
    result = EnRouteOut(en_route_at=en_route_at, eta_minutes=eta_minutes)
    await db.commit()
    return result
