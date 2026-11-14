"""Service requests: create, list, detail, lifecycle transitions, triage (REQ-01..06, LIFE-*)."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, and_, case, cast, func, literal, null, or_, select, true
from sqlalchemy.orm import aliased

from app.api.deps import DB, Org, OrgContext, require_roles
from app.core import clock
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models import (
    Asset,
    Assignment,
    Estimate,
    EvidenceFile,
    InventoryItem,
    MaterialUsage,
    Property,
    RequestStatusHistory,
    ServiceCategory,
    ServiceRequest,
    TechnicianProfile,
    User,
    WorkNote,
)
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    AssetStatus,
    EstimateStatus,
    NoteVisibility,
    Priority,
    RequestStatus,
    Role,
    SlaEventKind,
)
from app.schemas.common import MAX_PAGE_SIZE, Page, Pagination
from app.schemas.requests import (
    AllowedAction,
    AssignmentOut,
    EstimateBrief,
    FileOut,
    HistoryOut,
    MaterialBrief,
    NoteOut,
    RequestCreate,
    RequestDetail,
    RequestSummary,
    SlaOut,
    TransitionRequest,
    TransitionResult,
    TriageUpdate,
)
from app.services import sla_clock
from app.services.audit import record_audit
from app.services.escalation import FINISHED as SLA_FINISHED
from app.services.lifecycle import allowed_actions, apply_transition
from app.services.notes import visible_files_stmt, visible_notes_stmt
from app.services.sla_calendar import (
    BUDGET_MINUTES,
    WorkingCalendar,
    load_calendar,
    recalculated_window,
    remaining_minutes,
    sla_status,
    sla_window,
)
from app.services.visibility import get_visible_request, visible_request_ids

router = APIRouter(prefix="/requests", tags=["Service requests"])
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]
CustomerOnly = Annotated[OrgContext, Depends(require_roles(Role.CUSTOMER))]

_STAFF = (Role.ORG_ADMIN, Role.DISPATCHER)
_PRIORITY_RANK = case(
    (ServiceRequest.priority == Priority.HIGH, 3),
    (ServiceRequest.priority == Priority.NORMAL, 2),
    else_=1,
)


class SortField(StrEnum):
    created_at = "created_at"
    priority = "priority"
    sla_due_at = "sla_due_at"


class SortOrder(StrEnum):
    asc = "asc"
    desc = "desc"


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _sla_sql():
    """SQL twin of services.sla_calendar.sla_status, used for filtering."""
    return case(
        (ServiceRequest.sla_final_status.is_not(None), ServiceRequest.sla_final_status),
        (ServiceRequest.status == RequestStatus.CANCELED, null()),
        (ServiceRequest.sla_due_at.is_(None), null()),
        (ServiceRequest.sla_paused_at.is_not(None), literal("PAUSED")),
        (func.now() > ServiceRequest.sla_due_at, literal("OVERDUE")),
        (func.now() >= ServiceRequest.sla_at_risk_at, literal("AT_RISK")),
        else_=literal("ON_TRACK"),
    )


def _summary_select(ctx: OrgContext):
    a, tp, tu = aliased(Assignment), aliased(TechnicianProfile), aliased(User)
    stmt = (
        select(
            ServiceRequest,
            ServiceCategory.name,
            Property.name,
            Property.address,
            a.technician_profile_id,
            tu.full_name,
            a.start_at,
            a.end_at,
        )
        .join(
            ServiceCategory,
            and_(
                ServiceCategory.id == ServiceRequest.category_id,
                ServiceCategory.organization_id == ServiceRequest.organization_id,
            ),
        )
        .join(
            Property,
            and_(
                Property.id == ServiceRequest.property_id,
                Property.organization_id == ServiceRequest.organization_id,
            ),
        )
        .outerjoin(
            a,
            and_(
                a.service_request_id == ServiceRequest.id,
                a.organization_id == ServiceRequest.organization_id,
                a.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
            ),
        )
        .outerjoin(
            tp, and_(tp.id == a.technician_profile_id, tp.organization_id == a.organization_id)
        )
        .outerjoin(tu, tu.id == tp.user_id)
        .where(ServiceRequest.id.in_(visible_request_ids(ctx)))
    )
    return stmt, a


def _to_summary(ctx: OrgContext, row, now: datetime, calendar: WorkingCalendar) -> RequestSummary:
    req, category_name, prop_name, prop_address, tech_id, tech_name, v_start, v_end = row
    running = req.sla_final_status is None and req.status != RequestStatus.CANCELED
    return RequestSummary(
        id=req.id,
        title=req.title,
        status=req.status,
        priority=req.priority,
        category_id=req.category_id,
        category_name=category_name,
        property_id=req.property_id,
        property_name=prop_name,
        property_address=prop_address,
        asset_id=req.asset_id,
        customer_id=None if ctx.role == Role.TECHNICIAN else req.customer_id,
        technician_profile_id=tech_id,
        technician_name=tech_name,
        visit_start=v_start,
        visit_end=v_end,
        sla=SlaOut(
            due_at=req.sla_due_at,
            at_risk_at=req.sla_at_risk_at,
            status=sla_status(
                now=now,
                status=req.status,
                due_at=req.sla_due_at,
                at_risk_at=req.sla_at_risk_at,
                final_status=req.sla_final_status,
                paused_at=req.sla_paused_at,
            ),
            budget_minutes=req.sla_budget_minutes,
            remaining_minutes=remaining_minutes(calendar, req.sla_paused_at or now, req.sla_due_at)
            if running
            else None,
            paused=req.sla_paused_at is not None,
            escalated_at=req.escalated_at,
        ),
        created_at=req.created_at,
    )


@router.get("", response_model=Page[RequestSummary])
async def list_requests(
    ctx: Org,
    db: DB,
    pg: Pagination,
    q: Annotated[str | None, Query(max_length=200, description="id, title or address")] = None,
    status: RequestStatus | None = None,
    priority: Priority | None = None,
    category_id: uuid.UUID | None = None,
    technician_id: Annotated[uuid.UUID | None, Query(description="technician profile id")] = None,
    property_id: uuid.UUID | None = None,
    sla: Annotated[
        str | None, Query(pattern="^(ON_TRACK|AT_RISK|OVERDUE|PAUSED|MET|BREACHED)$")
    ] = None,
    sort_by: SortField = SortField.created_at,
    order: SortOrder = SortOrder.desc,
):
    """Server-side pagination (max page_size 100), search, filters and sorting (REQ-04)."""
    stmt, a = _summary_select(ctx)
    if q and q.strip():
        term = _escape_like(q.strip())
        conditions = [
            ServiceRequest.title.ilike(f"%{term}%", escape="\\"),
            Property.address.ilike(f"%{term}%", escape="\\"),
            cast(ServiceRequest.id, String).ilike(f"{term}%", escape="\\"),
        ]
        stmt = stmt.where(or_(*conditions))
    if status:
        stmt = stmt.where(ServiceRequest.status == status)
    if priority:
        stmt = stmt.where(ServiceRequest.priority == priority)
    if category_id:
        stmt = stmt.where(ServiceRequest.category_id == category_id)
    if property_id:
        stmt = stmt.where(ServiceRequest.property_id == property_id)
    if technician_id:
        stmt = stmt.where(a.technician_profile_id == technician_id)
    if sla:
        stmt = stmt.where(_sla_sql() == sla)

    total = (
        await db.execute(select(func.count()).select_from(stmt.order_by(None).subquery()))
    ).scalar_one()

    sort_col = {
        SortField.created_at: ServiceRequest.created_at,
        SortField.priority: _PRIORITY_RANK,
        SortField.sla_due_at: ServiceRequest.sla_due_at,
    }[sort_by]
    primary = sort_col.asc() if order == SortOrder.asc else sort_col.desc()
    if sort_by == SortField.sla_due_at:
        primary = primary.nulls_last()
    rows = (
        await db.execute(
            stmt.order_by(primary, ServiceRequest.id).offset(pg.offset).limit(pg.page_size)
        )
    ).all()
    now = datetime.now(UTC)
    calendar = await load_calendar(db, ctx.organization_id)
    return Page(
        items=[_to_summary(ctx, r, now, calendar) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


async def _detail(db, ctx: OrgContext, request_id: uuid.UUID) -> RequestDetail:
    stmt, _ = _summary_select(ctx)
    row = (await db.execute(stmt.where(ServiceRequest.id == request_id))).one_or_none()
    if row is None:
        raise NotFoundError("Service request")
    req: ServiceRequest = row[0]
    summary = _to_summary(ctx, row, datetime.now(UTC), await load_calendar(db, ctx.organization_id))
    org = ctx.organization_id
    is_staff = ctx.role in _STAFF

    prop = (
        await db.execute(
            select(Property).where(Property.id == req.property_id, Property.organization_id == org)
        )
    ).scalar_one()
    asset_name = None
    if req.asset_id:
        asset_name = (
            await db.execute(
                select(Asset.name).where(Asset.id == req.asset_id, Asset.organization_id == org)
            )
        ).scalar_one_or_none()
    customer_name = None
    if is_staff:
        customer_name = (
            await db.execute(select(User.full_name).where(User.id == req.customer_id))
        ).scalar_one_or_none()

    tp, tu = aliased(TechnicianProfile), aliased(User)
    assignment_rows = (
        await db.execute(
            select(Assignment, tu.full_name)
            .join(
                tp,
                and_(
                    tp.id == Assignment.technician_profile_id,
                    tp.organization_id == Assignment.organization_id,
                ),
            )
            .join(tu, tu.id == tp.user_id)
            .where(Assignment.organization_id == org, Assignment.service_request_id == req.id)
            .order_by(Assignment.created_at)
        )
    ).all()
    my_assignment = None
    if ctx.role == Role.TECHNICIAN:
        mine = (
            await db.execute(
                select(Assignment.status)
                .join(
                    TechnicianProfile,
                    and_(
                        TechnicianProfile.id == Assignment.technician_profile_id,
                        TechnicianProfile.organization_id == Assignment.organization_id,
                    ),
                )
                .where(
                    Assignment.organization_id == org,
                    Assignment.service_request_id == req.id,
                    TechnicianProfile.user_id == ctx.user_id,
                    Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
                )
            )
        ).scalar_one_or_none()
        my_assignment = mine
        assignment_rows = [
            r for r in assignment_rows if r[0].status in ACTIVE_ASSIGNMENT_STATUSES or my_assignment
        ]

    estimates = (
        await db.execute(
            select(Estimate)
            .where(
                Estimate.organization_id == org,
                Estimate.service_request_id == req.id,
                # drafts are internal to staff (EST-02)
                Estimate.status != EstimateStatus.DRAFT
                if ctx.role in (Role.CUSTOMER, Role.TECHNICIAN)
                else true(),
            )
            .order_by(Estimate.version)
        )
    ).scalars()
    materials = (
        await db.execute(
            select(MaterialUsage, InventoryItem.name)
            .join(
                InventoryItem,
                and_(
                    InventoryItem.id == MaterialUsage.inventory_item_id,
                    InventoryItem.organization_id == MaterialUsage.organization_id,
                ),
            )
            .where(MaterialUsage.organization_id == org, MaterialUsage.service_request_id == req.id)
            .order_by(MaterialUsage.used_at)
        )
    ).all()
    # internal notes and their attachments are never shown to customers (COMM-01)
    notes = (
        await db.execute(visible_notes_stmt(ctx, req.id).order_by(WorkNote.created_at, WorkNote.id))
    ).scalars()
    files = (
        await db.execute(visible_files_stmt(ctx, req.id).order_by(EvidenceFile.created_at))
    ).scalars()
    history = (
        await db.execute(
            select(RequestStatusHistory)
            .where(
                RequestStatusHistory.organization_id == org,
                RequestStatusHistory.service_request_id == req.id,
            )
            .order_by(RequestStatusHistory.created_at, RequestStatusHistory.id)
        )
    ).scalars()

    return RequestDetail(
        **summary.model_dump(),
        organization_id=org,
        description=req.description,
        customer_name=customer_name,
        asset_name=asset_name,
        property_contact_instructions=prop.contact_instructions,
        desired_window_start=req.desired_window_start,
        desired_window_end=req.desired_window_end,
        duplicate_of_id=req.duplicate_of_id,
        assignments=[
            AssignmentOut(
                id=a.id,
                technician_profile_id=a.technician_profile_id,
                technician_name=name,
                start_at=a.start_at,
                end_at=a.end_at,
                timezone=a.timezone,
                status=a.status,
                reason=a.reason,
                en_route_at=a.en_route_at,
                eta_minutes=a.eta_minutes,
            )
            for a, name in assignment_rows
        ],
        estimates=[EstimateBrief.model_validate(e) for e in estimates],
        materials=[
            MaterialBrief(
                id=m.id,
                item_name=name,
                quantity=m.quantity,
                unit_price_snapshot_tyiyn=m.unit_price_snapshot_tyiyn,
                total_tyiyn=m.total_tyiyn,
                used_at=m.used_at,
            )
            for m, name in materials
        ],
        notes=[NoteOut.model_validate(n) for n in notes],
        files=[FileOut.model_validate(f) for f in files],
        history=[HistoryOut.model_validate(h) for h in history],
        allowed_actions=[AllowedAction(**x) for x in allowed_actions(ctx, req, my_assignment)],
    )


@router.get("/overdue", response_model=Page[RequestSummary])
async def overdue_queue(ctx: Staff, db: DB, pg: Pagination):
    """SLA-06/07: running requests past their due instant, the latest first (oldest due_at).

    Paused (SLA-03), finished and canceled requests are not in the queue."""
    stmt, _ = _summary_select(ctx)
    stmt = stmt.where(
        ServiceRequest.sla_final_status.is_(None),
        ServiceRequest.sla_paused_at.is_(None),
        ServiceRequest.status.not_in(SLA_FINISHED),
        ServiceRequest.sla_due_at < func.now(),
    )
    total = (
        await db.execute(select(func.count()).select_from(stmt.order_by(None).subquery()))
    ).scalar_one()
    rows = (
        await db.execute(
            stmt.order_by(ServiceRequest.sla_due_at.asc(), ServiceRequest.id)
            .offset(pg.offset)
            .limit(pg.page_size)
        )
    ).all()
    now = datetime.now(UTC)
    calendar = await load_calendar(db, ctx.organization_id)
    return Page(
        items=[_to_summary(ctx, r, now, calendar) for r in rows],
        total=total,
        page=pg.page,
        page_size=pg.page_size,
    )


@router.post("", response_model=RequestDetail, status_code=201)
async def create_request(data: RequestCreate, ctx: CustomerOnly, db: DB):
    """A customer submits a request; every referenced id is validated server-side (REQ-01/02)."""
    org = ctx.organization_id
    category = (
        await db.execute(
            select(ServiceCategory).where(
                ServiceCategory.id == data.category_id,
                ServiceCategory.organization_id == org,
                ServiceCategory.is_active,
            )
        )
    ).scalar_one_or_none()
    if category is None:
        raise BusinessRuleError("Category does not exist or is not active", "INVALID_CATEGORY")

    from app.models import PropertyCustomer

    prop = (
        await db.execute(
            select(Property).where(
                Property.id == data.property_id,
                Property.organization_id == org,
                Property.is_active,
                Property.id.in_(
                    select(PropertyCustomer.property_id).where(
                        PropertyCustomer.organization_id == org,
                        PropertyCustomer.user_id == ctx.user_id,
                    )
                ),
            )
        )
    ).scalar_one_or_none()
    if prop is None:
        raise BusinessRuleError("Property is not available to you", "INVALID_PROPERTY")

    if data.asset_id is not None:
        asset = (
            await db.execute(
                select(Asset).where(
                    Asset.id == data.asset_id,
                    Asset.organization_id == org,
                    Asset.property_id == prop.id,
                    Asset.status != AssetStatus.RETIRED,
                )
            )
        ).scalar_one_or_none()
        if asset is None:
            raise BusinessRuleError(
                "Equipment does not belong to this property or is retired", "INVALID_ASSET"
            )

    now = clock.utcnow()
    budget = BUDGET_MINUTES[data.priority]
    due, at_risk = sla_window(await load_calendar(db, org), now, budget)  # SLA-02
    request = ServiceRequest(
        id=uuid.uuid4(),
        organization_id=org,
        created_at=now,  # the SLA starts at creation (SLA-02)
        customer_id=ctx.user_id,
        category_id=category.id,
        property_id=prop.id,
        asset_id=data.asset_id,
        title=data.title.strip(),
        description=data.description.strip(),
        priority=data.priority,
        status=RequestStatus.SUBMITTED,
        desired_window_start=data.desired_window_start,
        desired_window_end=data.desired_window_end,
        sla_budget_minutes=budget,
        sla_due_at=due,
        sla_at_risk_at=at_risk,
    )
    db.add(request)
    await db.flush()
    db.add(
        RequestStatusHistory(
            organization_id=org,
            service_request_id=request.id,
            from_status=None,
            to_status=RequestStatus.SUBMITTED,
            actor_id=ctx.user_id,
        )
    )
    db.add(
        sla_clock.event(
            request,
            SlaEventKind.STARTED,
            now,
            {"budget_minutes": budget, "priority": data.priority.value},
        )
    )
    record_audit(
        db,
        action="REQUEST_CREATED",
        entity_type="ServiceRequest",
        entity_id=request.id,
        organization_id=org,
        actor_id=ctx.user_id,
        after={"title": request.title, "priority": data.priority, "category_id": category.id},
        ip_address=ctx.ip,
    )
    await db.commit()
    return await _detail(db, ctx, request.id)


@router.get("/{request_id}", response_model=RequestDetail)
async def get_request(request_id: uuid.UUID, ctx: Org, db: DB):
    return await _detail(db, ctx, request_id)


@router.post("/{request_id}/transitions", response_model=TransitionResult)
async def transition_request(request_id: uuid.UUID, data: TransitionRequest, ctx: Org, db: DB):
    """Every status change goes through the single transition table (LIFE-01..09)."""
    updated = await apply_transition(
        db,
        ctx,
        request_id,
        data.to_status,
        reason=data.reason,
        summary=data.summary,
        materials_confirmed=data.materials_confirmed,
    )
    try:
        detail = await _detail(db, ctx, request_id)
    except NotFoundError:  # the actor lost access through this very transition
        detail = None
    return TransitionResult(id=updated.id, status=updated.status, request=detail)


@router.patch("/{request_id}/triage", response_model=RequestDetail)
async def update_triage(request_id: uuid.UUID, data: TriageUpdate, ctx: Staff, db: DB):
    """Change category/priority (with reason), mark a duplicate, add triage notes (REQ-03)."""
    org = ctx.organization_id
    visible = await get_visible_request(db, ctx, request_id)
    if visible is None:
        raise NotFoundError("Service request")
    request = (
        await db.execute(
            select(ServiceRequest)
            .where(ServiceRequest.id == request_id, ServiceRequest.organization_id == org)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    if request.status not in (
        RequestStatus.SUBMITTED,
        RequestStatus.TRIAGED,
        RequestStatus.REOPENED,
    ):
        raise ConflictError(
            "Triage can only be edited before the request is scheduled",
            code="INVALID_REQUEST_STATE",
            details={"status": request.status.value},
        )
    reason = (data.reason or "").strip()
    before: dict = {}
    after: dict = {}

    if data.category_id is not None and data.category_id != request.category_id:
        category = (
            await db.execute(
                select(ServiceCategory.id).where(
                    ServiceCategory.id == data.category_id,
                    ServiceCategory.organization_id == org,
                    ServiceCategory.is_active,
                )
            )
        ).scalar_one_or_none()
        if category is None:
            raise BusinessRuleError("Category does not exist or is not active", "INVALID_CATEGORY")
        if not reason:
            raise BusinessRuleError(
                "A reason is required to change the category", "REASON_REQUIRED"
            )
        before["category_id"], after["category_id"] = request.category_id, data.category_id
        request.category_id = data.category_id

    if data.priority is not None and data.priority != request.priority:
        if not reason:
            raise BusinessRuleError(
                "A reason is required to change the priority", "REASON_REQUIRED"
            )
        now = datetime.now(UTC)
        budget = BUDGET_MINUTES[data.priority]
        calendar = await load_calendar(db, org)
        # While paused (SLA-03) the clock stands still at the pause instant; paused working
        # time is never counted as used (SLA-05).
        ref = request.sla_paused_at or now
        due, at_risk = recalculated_window(
            calendar,
            request.created_at,
            ref,
            budget,
            await sla_clock.paused_minutes(db, calendar, request, ref),
        )
        old_priority = request.priority
        before["priority"], after["priority"] = old_priority, data.priority
        before["sla_due_at"], after["sla_due_at"] = request.sla_due_at, due
        request.priority = data.priority
        request.sla_budget_minutes, request.sla_due_at, request.sla_at_risk_at = (
            budget,
            due,
            at_risk,
        )
        # remaining = new budget - working time used so far (SLA-05), counted from ``ref``.
        db.add(
            sla_clock.event(
                request,
                SlaEventKind.PRIORITY_CHANGED,
                now,
                {
                    "from": old_priority.value,
                    "to": data.priority.value,
                    "reason": reason,
                    "budget_minutes": budget,
                    "remaining_minutes": calendar.working_minutes_between(ref, due),
                },
            )
        )

    if data.duplicate_of_id is not None:
        if data.duplicate_of_id == request.id:
            raise BusinessRuleError("A request cannot duplicate itself", "INVALID_DUPLICATE")
        original = (
            await db.execute(
                select(ServiceRequest.id).where(
                    ServiceRequest.id == data.duplicate_of_id,
                    ServiceRequest.organization_id == org,
                )
            )
        ).scalar_one_or_none()
        if original is None:
            raise BusinessRuleError("The original request was not found", "INVALID_DUPLICATE")
        before["duplicate_of_id"], after["duplicate_of_id"] = request.duplicate_of_id, original
        request.duplicate_of_id = original

    if data.note and data.note.strip():
        db.add(
            WorkNote(
                organization_id=org,
                service_request_id=request.id,
                author_id=ctx.user_id,
                visibility=NoteVisibility.INTERNAL,
                body=data.note.strip(),
            )
        )
        after["note_added"] = True

    record_audit(
        db,
        action="REQUEST_TRIAGE_UPDATED",
        entity_type="ServiceRequest",
        entity_id=request.id,
        organization_id=org,
        actor_id=ctx.user_id,
        before=before,
        after=after | ({"reason": reason} if reason else {}),
        ip_address=ctx.ip,
    )
    await db.commit()
    return await _detail(db, ctx, request_id)


__all__ = ["MAX_PAGE_SIZE", "router"]
