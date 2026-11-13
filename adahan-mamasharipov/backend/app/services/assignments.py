"""Assignment use-cases: create and reschedule a technician visit (SCHED-01..06, LIFE-02/03).

Everything below runs inside the caller's transaction (assignment row, request status,
history, notification, audit): the caller commits once, or the whole command rolls back.
Overlap between visits is rejected by PostgreSQL's EXCLUDE constraint when the row is flushed
(SQLSTATE 23P01 -> 409 SCHEDULE_CONFLICT in the error handler); this module never decides
conflicts itself.
"""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgContext
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import Assignment, Notification, Organization, ServiceRequest
from app.models.enums import AssignmentStatus, NotificationType, RequestStatus
from app.services.audit import record_audit
from app.services.lifecycle import apply_transition
from app.services.scheduling import Evaluation, evaluate_technicians, validate_window


async def _org_timezone(db: AsyncSession, org: uuid.UUID) -> str:
    return (
        await db.execute(select(Organization.timezone).where(Organization.id == org))
    ).scalar_one()


async def _suitable_technician(
    db: AsyncSession,
    ctx: OrgContext,
    request: ServiceRequest,
    technician_profile_id: uuid.UUID,
    start: datetime,
    end: datetime,
    tz: str,
) -> Evaluation:
    evaluations = await evaluate_technicians(
        db,
        org=ctx.organization_id,
        tz_name=tz,
        category_id=request.category_id,
        start=start,
        end=end,
        technician_ids=[technician_profile_id],
        include_inactive=True,
    )
    if not evaluations:
        raise BusinessRuleError(
            "Technician does not exist in this organization", "INVALID_TECHNICIAN"
        )
    ev = evaluations[0]
    if not ev.is_active:  # ROLE-05: no new assignments for a disabled technician
        raise BusinessRuleError("The technician is deactivated", "TECHNICIAN_INACTIVE")
    if not ev.has_skills:
        raise BusinessRuleError(
            "Technician lacks required skills: " + ", ".join(ev.missing_skills),
            "MISSING_SKILLS",
            {"missing_skills": ev.missing_skills},
        )
    if not ev.is_available:
        raise BusinessRuleError(
            "The visit is outside the technician's availability", "OUTSIDE_AVAILABILITY"
        )
    if ev.on_time_off:
        raise BusinessRuleError(
            "The technician is on time off during the visit", "TECHNICIAN_ON_TIME_OFF"
        )
    return ev


def _notify_technician(
    db: AsyncSession,
    ctx: OrgContext,
    ev: Evaluation,
    request: ServiceRequest,
    start: datetime,
    end: datetime,
    verb: str,
) -> None:
    db.add(
        Notification(
            organization_id=ctx.organization_id,
            recipient_id=ev.user_id,
            type=NotificationType.ASSIGNMENT,
            title=f"{verb}: '{request.title}'",
            body=f"Visit {start.isoformat()} - {end.isoformat()}",
            service_request_id=request.id,
        )
    )


async def create_assignment(
    db: AsyncSession,
    ctx: OrgContext,
    *,
    request_id: uuid.UUID,
    technician_profile_id: uuid.UUID,
    start: datetime,
    end: datetime,
) -> tuple[Assignment, Evaluation]:
    validate_window(start, end)
    # TRIAGED -> SCHEDULED through the single transition table; the compare-and-set on the
    # status also makes two concurrent assignments for the same request impossible.
    request = await apply_transition(
        db, ctx, request_id, RequestStatus.SCHEDULED, internal=True, commit=False
    )
    tz = await _org_timezone(db, ctx.organization_id)
    ev = await _suitable_technician(db, ctx, request, technician_profile_id, start, end, tz)

    assignment = Assignment(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        service_request_id=request.id,
        technician_profile_id=technician_profile_id,
        start_at=start,
        end_at=end,
        timezone=tz,  # DATA-03: the zone the visit was planned in
        status=AssignmentStatus.SCHEDULED,
        created_by_id=ctx.user_id,
    )
    db.add(assignment)
    await db.flush()  # the EXCLUDE constraint is checked here
    _notify_technician(db, ctx, ev, request, start, end, "New assignment")
    record_audit(
        db,
        action="ASSIGNMENT_CREATED",
        entity_type="Assignment",
        entity_id=assignment.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={
            "request_id": request.id,
            "technician_profile_id": technician_profile_id,
            "start_at": start,
            "end_at": end,
            "timezone": tz,
        },
        ip_address=ctx.ip,
    )
    return assignment, ev


async def reschedule_assignment(
    db: AsyncSession,
    ctx: OrgContext,
    *,
    assignment_id: uuid.UUID,
    technician_profile_id: uuid.UUID | None,
    start: datetime,
    end: datetime,
    reason: str | None,
) -> tuple[Assignment, Evaluation]:
    """Moves a not-yet-accepted visit. The old row is kept as CANCELED (history, SCHED-06)."""
    validate_window(start, end)
    old = (
        await db.execute(
            select(Assignment)
            .where(
                Assignment.id == assignment_id, Assignment.organization_id == ctx.organization_id
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if old is None:
        raise NotFoundError("Assignment")
    request = (
        await db.execute(
            select(ServiceRequest)
            .where(
                ServiceRequest.id == old.service_request_id,
                ServiceRequest.organization_id == ctx.organization_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    await db.refresh(old)  # state after the locks were acquired
    if old.status != AssignmentStatus.SCHEDULED or request.status != RequestStatus.SCHEDULED:
        raise ConflictError(
            "Only a visit that the technician has not accepted yet can be rescheduled; "
            "unassign it first (request returns to TRIAGED)",
            code="INVALID_REQUEST_STATE",
            details={"assignment_status": old.status.value, "request_status": request.status.value},
        )
    new_tech = technician_profile_id or old.technician_profile_id
    tz = await _org_timezone(db, ctx.organization_id)
    ev = await _suitable_technician(db, ctx, request, new_tech, start, end, tz)

    old.status = AssignmentStatus.CANCELED
    old.reason = (reason or "").strip() or "Rescheduled"
    await db.flush()  # frees the old slot inside this transaction before the new row is checked

    new = Assignment(
        id=uuid.uuid4(),
        organization_id=ctx.organization_id,
        service_request_id=request.id,
        technician_profile_id=new_tech,
        start_at=start,
        end_at=end,
        timezone=tz,
        status=AssignmentStatus.SCHEDULED,
        created_by_id=ctx.user_id,
    )
    db.add(new)
    await db.flush()
    _notify_technician(db, ctx, ev, request, start, end, "Visit rescheduled")
    if new_tech != old.technician_profile_id:
        previous = await evaluate_technicians(
            db,
            org=ctx.organization_id,
            tz_name=tz,
            category_id=request.category_id,
            start=start,
            end=end,
            technician_ids=[old.technician_profile_id],
            include_inactive=True,
        )
        if previous:
            _notify_technician(
                db, ctx, previous[0], request, old.start_at, old.end_at, "Assignment removed"
            )
    record_audit(
        db,
        action="ASSIGNMENT_RESCHEDULED",
        entity_type="Assignment",
        entity_id=new.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={
            "assignment_id": old.id,
            "technician_profile_id": old.technician_profile_id,
            "start_at": old.start_at,
            "end_at": old.end_at,
        },
        after={
            "technician_profile_id": new_tech,
            "start_at": start,
            "end_at": end,
            "reason": old.reason,
        },
        ip_address=ctx.ip,
    )
    return new, ev
