"""Customer feedback (WEB-02) and the unified request timeline (COMM-07)."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import and_, select

from app.api.deps import DB, Org
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models import (
    Assignment,
    Estimate,
    Feedback,
    InventoryItem,
    MaterialUsage,
    RequestStatusHistory,
)
from app.models.enums import EstimateStatus, RequestStatus, Role
from app.schemas.common import ORMModel
from app.services.audit import record_audit
from app.services.notes import visible_files_stmt, visible_notes_stmt
from app.services.visibility import get_visible_request

router = APIRouter(tags=["Timeline"])


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackOut(ORMModel):
    id: uuid.UUID
    service_request_id: uuid.UUID
    customer_id: uuid.UUID
    rating: int
    comment: str | None
    created_at: datetime


class TimelineEntry(BaseModel):
    at: datetime
    kind: str
    actor_id: uuid.UUID | None
    summary: str
    ref_id: uuid.UUID | None
    data: dict[str, Any] = Field(default_factory=dict)


@router.post("/requests/{request_id}/feedback", response_model=FeedbackOut, status_code=201)
async def post_feedback(request_id: uuid.UUID, data: FeedbackIn, ctx: Org, db: DB):
    """The request's customer rates a CLOSED request once (unique per request in the database)."""
    request = await get_visible_request(db, ctx, request_id)
    if request is None:
        raise NotFoundError("Service request")
    if ctx.role != Role.CUSTOMER or request.customer_id != ctx.user_id:
        raise ForbiddenError("Only the request's customer can leave feedback", "INSUFFICIENT_ROLE")
    if request.status != RequestStatus.CLOSED:
        raise ConflictError("Feedback is accepted for closed requests", "INVALID_REQUEST_STATE")
    exists = (
        await db.execute(select(Feedback.id).where(Feedback.service_request_id == request_id))
    ).first()
    if exists is not None:
        raise ConflictError("Feedback was already given for this request", "FEEDBACK_EXISTS")
    row = Feedback(
        organization_id=ctx.organization_id,
        service_request_id=request_id,
        customer_id=ctx.user_id,
        rating=data.rating,
        comment=(data.comment or "").strip() or None,
    )
    db.add(row)
    await db.flush()  # a concurrent duplicate fails on uq_feedback_request -> 409
    record_audit(
        db,
        action="FEEDBACK_GIVEN",
        entity_type="Feedback",
        entity_id=row.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        after={"request_id": request_id, "rating": data.rating},
        ip_address=ctx.ip,
    )
    out = FeedbackOut.model_validate(row)
    await db.commit()
    return out


@router.get("/requests/{request_id}/timeline", response_model=list[TimelineEntry])
async def get_timeline(request_id: uuid.UUID, ctx: Org, db: DB):
    """Creation, status changes, assignments, estimates, notes, materials, files and feedback in
    one chronological list, filtered by what the caller may see."""
    req = await get_visible_request(db, ctx, request_id)
    if req is None:
        raise NotFoundError("Service request")
    org = ctx.organization_id
    entries: list[TimelineEntry] = [
        TimelineEntry(
            at=req.created_at,
            kind="REQUEST_CREATED",
            actor_id=req.customer_id,
            summary=req.title,
            ref_id=req.id,
        )
    ]
    for h in (
        await db.execute(
            select(RequestStatusHistory).where(
                RequestStatusHistory.organization_id == org,
                RequestStatusHistory.service_request_id == req.id,
            )
        )
    ).scalars():
        entries.append(
            TimelineEntry(
                at=h.created_at,
                kind="STATUS_CHANGED",
                actor_id=h.actor_id,
                summary=f"{h.from_status.value if h.from_status else '-'} -> {h.to_status.value}",
                ref_id=h.id,
                data={"reason": h.reason} if h.reason else {},
            )
        )
    for a in (
        await db.execute(
            select(Assignment).where(
                Assignment.organization_id == org, Assignment.service_request_id == req.id
            )
        )
    ).scalars():
        entries.append(
            TimelineEntry(
                at=a.created_at,
                kind="ASSIGNMENT",
                actor_id=a.created_by_id,
                summary=f"Visit {a.start_at.isoformat()} - {a.end_at.isoformat()} ({a.status.value})",
                ref_id=a.id,
                data={"technician_profile_id": str(a.technician_profile_id)},
            )
        )
    est_stmt = select(Estimate).where(
        Estimate.organization_id == org, Estimate.service_request_id == req.id
    )
    if ctx.role in (Role.CUSTOMER, Role.TECHNICIAN):
        est_stmt = est_stmt.where(Estimate.status != EstimateStatus.DRAFT)
    for e in (await db.execute(est_stmt)).scalars():
        if e.submitted_at:
            entries.append(
                TimelineEntry(
                    at=e.submitted_at,
                    kind="ESTIMATE_SUBMITTED",
                    actor_id=e.created_by_id,
                    summary=f"Estimate v{e.version}: {e.total_tyiyn} tyiyn",
                    ref_id=e.id,
                )
            )
        if e.decided_at:
            entries.append(
                TimelineEntry(
                    at=e.decided_at,
                    kind="ESTIMATE_DECIDED",
                    actor_id=e.decided_by_id,
                    summary=f"Estimate v{e.version} {e.status.value.lower()}",
                    ref_id=e.id,
                    data={"reason": e.decision_reason} if e.decision_reason else {},
                )
            )
    for n in (await db.execute(visible_notes_stmt(ctx, req.id))).scalars():
        entries.append(
            TimelineEntry(
                at=n.created_at,
                kind="NOTE",
                actor_id=n.author_id,
                summary=n.body,
                ref_id=n.id,
                data={"visibility": n.visibility.value},
            )
        )
    for m, item_name in (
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
        )
    ).all():
        entries.append(
            TimelineEntry(
                at=m.used_at,
                kind="MATERIAL_USED",
                actor_id=None,
                summary=f"{m.quantity} x {item_name}",
                ref_id=m.id,
                data={"total_tyiyn": m.total_tyiyn},
            )
        )
    for f in (await db.execute(visible_files_stmt(ctx, req.id))).scalars():
        entries.append(
            TimelineEntry(
                at=f.created_at,
                kind="FILE_ADDED",
                actor_id=f.uploaded_by_id,
                summary=f.kind.value,
                ref_id=f.id,
            )
        )
    fb = (
        await db.execute(select(Feedback).where(Feedback.service_request_id == req.id))
    ).scalar_one_or_none()
    if fb is not None:
        entries.append(
            TimelineEntry(
                at=fb.created_at,
                kind="FEEDBACK",
                actor_id=fb.customer_id,
                summary=f"Rated {fb.rating}/5",
                ref_id=fb.id,
                data={"comment": fb.comment} if fb.comment else {},
            )
        )
    entries.sort(key=lambda e: e.at)
    return entries
