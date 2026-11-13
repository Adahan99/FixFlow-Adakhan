"""Assignments, candidate search and technician timeline (SCHED-01..07)."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from sqlalchemy import and_, select

from app.api.deps import DB, OrgContext, require_roles
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.models import (
    Assignment,
    Organization,
    ServiceRequest,
    TechnicianAvailability,
    TechnicianProfile,
    TechnicianTimeOff,
    User,
)
from app.models.enums import ACTIVE_ASSIGNMENT_STATUSES, AssignmentStatus, Role
from app.schemas.common import Page, Pagination
from app.schemas.scheduling import (
    AssignmentCreate,
    AssignmentReschedule,
    AssignmentView,
    Candidate,
    Timeline,
    TimelineAssignment,
    TimelineTechnician,
    TimelineWindow,
    TimeOffOut,
)
from app.services.assignments import create_assignment, reschedule_assignment
from app.services.idempotency import run_idempotent
from app.services.scheduling import (
    availability_windows,
    evaluate_technicians,
    validate_window,
    within_availability,
)
from app.services.visibility import get_visible_request

router = APIRouter(tags=["Scheduling"])
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]
MAX_TIMELINE_DAYS = 7


def _view(a: Assignment, name: str) -> dict:
    return AssignmentView(
        id=a.id,
        service_request_id=a.service_request_id,
        technician_profile_id=a.technician_profile_id,
        technician_name=name,
        start_at=a.start_at,
        end_at=a.end_at,
        timezone=a.timezone,
        status=a.status,
        reason=a.reason,
    ).model_dump(mode="json")


def _respond(result) -> JSONResponse:
    return JSONResponse(
        result.body,
        status_code=result.status_code,
        headers={"Idempotent-Replayed": "true"} if result.replayed else None,
    )


@router.post("/assignments", response_model=AssignmentView, status_code=201)
async def post_assignment(
    data: AssignmentCreate, ctx: Staff, db: DB, idempotency_key: IdempotencyKeyHeader = None
):
    """Assigns a technician and moves the request TRIAGED -> SCHEDULED in ONE transaction.

    Overlapping visits are rejected by the database (409 SCHEDULE_CONFLICT). Supports
    ``Idempotency-Key`` (API-03): a retry returns the original assignment.
    """

    async def execute() -> tuple[int, dict]:
        assignment, ev = await create_assignment(
            db,
            ctx,
            request_id=data.service_request_id,
            technician_profile_id=data.technician_profile_id,
            start=data.start_at,
            end=data.end_at,
        )
        return 201, _view(assignment, ev.full_name)

    result = await run_idempotent(
        db,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        scope="assignments.create",
        key=idempotency_key,
        payload=data.model_dump(mode="json"),
        execute=execute,
    )
    return _respond(result)


@router.post(
    "/assignments/{assignment_id}/reschedule", response_model=AssignmentView, status_code=201
)
async def post_reschedule(
    assignment_id: uuid.UUID,
    data: AssignmentReschedule,
    ctx: Staff,
    db: DB,
    idempotency_key: IdempotencyKeyHeader = None,
):
    """Moves a visit that is not accepted yet; the old row stays as CANCELED (SCHED-06)."""

    async def execute() -> tuple[int, dict]:
        assignment, ev = await reschedule_assignment(
            db,
            ctx,
            assignment_id=assignment_id,
            technician_profile_id=data.technician_profile_id,
            start=data.start_at,
            end=data.end_at,
            reason=data.reason,
        )
        return 201, _view(assignment, ev.full_name)

    result = await run_idempotent(
        db,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        scope=f"assignments.reschedule:{assignment_id}",
        key=idempotency_key,
        payload=data.model_dump(mode="json"),
        execute=execute,
    )
    return _respond(result)


@router.get("/requests/{request_id}/candidates", response_model=Page[Candidate])
async def list_candidates(
    request_id: uuid.UUID,
    ctx: Staff,
    db: DB,
    pg: Pagination,
    start_at: datetime,
    end_at: datetime,
    eligible: bool | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    include_inactive: bool = False,
):
    """Technicians with suitability flags and human-readable reasons for a visit window (SCHED-05)."""
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise BusinessRuleError(
            "start_at and end_at must include a timezone", "INVALID_TIME_WINDOW"
        )
    validate_window(start_at, end_at)
    request = await get_visible_request(db, ctx, request_id)
    if request is None:
        raise NotFoundError("Service request")
    tz = (
        await db.execute(
            select(Organization.timezone).where(Organization.id == ctx.organization_id)
        )
    ).scalar_one()
    evaluations = await evaluate_technicians(
        db,
        org=ctx.organization_id,
        tz_name=tz,
        category_id=request.category_id,
        start=start_at,
        end=end_at,
        include_inactive=include_inactive,
        ignore_request_id=request.id,  # the request's own current visit is not a conflict
    )
    if q and q.strip():
        needle = q.strip().lower()
        evaluations = [
            e for e in evaluations if needle in e.full_name.lower() or needle in e.email.lower()
        ]
    if eligible is not None:
        evaluations = [e for e in evaluations if e.eligible == eligible]
    evaluations.sort(key=lambda e: (not e.eligible, e.load_minutes, e.full_name))  # best first
    page = evaluations[pg.offset : pg.offset + pg.page_size]
    return Page(
        items=[
            Candidate(
                technician_profile_id=e.technician_profile_id,
                full_name=e.full_name,
                email=e.email,
                is_active=e.is_active,
                eligible=e.eligible,
                has_skills=e.has_skills,
                missing_skills=e.missing_skills,
                is_available=e.is_available,
                on_time_off=e.on_time_off,
                has_conflict=e.has_conflict,
                load_minutes=e.load_minutes,
                reasons=e.reasons,
            )
            for e in page
        ],
        total=len(evaluations),
        page=pg.page,
        page_size=pg.page_size,
    )


def _overlap_minutes(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> int:
    return max(0, int((min(a_end, b_end) - max(a_start, b_start)).total_seconds() // 60))


@router.get("/schedule", response_model=Timeline)
async def technician_timeline(
    ctx: Staff,
    db: DB,
    from_date: date,
    days: Annotated[int, Query(ge=1, le=MAX_TIMELINE_DAYS)] = 1,
    technician_profile_id: uuid.UUID | None = None,
    include_inactive: bool = False,
):
    """Load of every technician for 1..7 local days: availability, time off, visits (SCHED-07)."""
    org = ctx.organization_id
    tz_name = (
        await db.execute(select(Organization.timezone).where(Organization.id == org))
    ).scalar_one()
    tz = ZoneInfo(tz_name)
    range_start = datetime.combine(from_date, time(0), tzinfo=tz).astimezone(UTC)
    range_end = datetime.combine(from_date + timedelta(days=days), time(0), tzinfo=tz).astimezone(
        UTC
    )

    stmt = (
        select(TechnicianProfile, User)
        .join(User, User.id == TechnicianProfile.user_id)
        .where(TechnicianProfile.organization_id == org)
        .order_by(User.full_name, TechnicianProfile.id)
    )
    if technician_profile_id:
        stmt = stmt.where(TechnicianProfile.id == technician_profile_id)
    elif not include_inactive:
        stmt = stmt.where(TechnicianProfile.is_active)
    profiles = (await db.execute(stmt)).all()
    ids = [p.id for p, _ in profiles]

    weekly: dict[uuid.UUID, list] = {i: [] for i in ids}
    time_off: dict[uuid.UUID, list[TechnicianTimeOff]] = {i: [] for i in ids}
    visits: dict[uuid.UUID, list] = {i: [] for i in ids}
    if ids:
        for row in (
            await db.execute(
                select(TechnicianAvailability).where(
                    TechnicianAvailability.organization_id == org,
                    TechnicianAvailability.technician_profile_id.in_(ids),
                )
            )
        ).scalars():
            weekly[row.technician_profile_id].append((row.weekday, row.start_time, row.end_time))
        for off in (
            await db.execute(
                select(TechnicianTimeOff)
                .where(
                    TechnicianTimeOff.organization_id == org,
                    TechnicianTimeOff.technician_profile_id.in_(ids),
                    TechnicianTimeOff.start_at < range_end,
                    TechnicianTimeOff.end_at > range_start,
                )
                .order_by(TechnicianTimeOff.start_at)
            )
        ).scalars():
            time_off[off.technician_profile_id].append(off)
        for assignment, title, req_status in (
            await db.execute(
                select(Assignment, ServiceRequest.title, ServiceRequest.status)
                .join(
                    ServiceRequest,
                    and_(
                        ServiceRequest.id == Assignment.service_request_id,
                        ServiceRequest.organization_id == Assignment.organization_id,
                    ),
                )
                .where(
                    Assignment.organization_id == org,
                    Assignment.technician_profile_id.in_(ids),
                    Assignment.status.in_(
                        (*ACTIVE_ASSIGNMENT_STATUSES, AssignmentStatus.COMPLETED)
                    ),
                    Assignment.start_at < range_end,
                    Assignment.end_at > range_start,
                )
                .order_by(Assignment.start_at)
            )
        ).all():
            visits[assignment.technician_profile_id].append((assignment, title, req_status))

    technicians = []
    for profile, user in profiles:
        windows = []
        for offset in range(days):
            windows += availability_windows(
                weekly[profile.id], tz, from_date + timedelta(days=offset)
            )
        available = sum(int((e - s).total_seconds() // 60) for s, e in windows)
        items, assigned = [], 0
        for a, title, req_status in visits[profile.id]:
            issues = []
            if a.status in ACTIVE_ASSIGNMENT_STATUSES:
                if not within_availability(weekly[profile.id], tz, a.start_at, a.end_at):
                    issues.append("OUTSIDE_AVAILABILITY")
                if any(
                    o.start_at < a.end_at and o.end_at > a.start_at for o in time_off[profile.id]
                ):
                    issues.append("DURING_TIME_OFF")
            assigned += _overlap_minutes(a.start_at, a.end_at, range_start, range_end)
            items.append(
                TimelineAssignment(
                    id=a.id,
                    service_request_id=a.service_request_id,
                    request_title=title,
                    request_status=req_status,
                    status=a.status,
                    start_at=a.start_at,
                    end_at=a.end_at,
                    issues=issues,
                )
            )
        technicians.append(
            TimelineTechnician(
                technician_profile_id=profile.id,
                full_name=user.full_name,
                is_active=profile.is_active,
                availability=[TimelineWindow(start_at=s, end_at=e) for s, e in windows],
                time_off=[TimeOffOut.model_validate(o) for o in time_off[profile.id]],
                assignments=items,
                assigned_minutes=assigned,
                available_minutes=available,
                utilization_percent=round(assigned * 100 / available, 1) if available else None,
            )
        )
    return Timeline(
        timezone=tz_name, range_start=range_start, range_end=range_end, technicians=technicians
    )
