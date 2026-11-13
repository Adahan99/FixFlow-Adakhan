"""Service request lifecycle: ONE transition table and ONE atomic apply function (LIFE-01..09).

A transition is a compare-and-set on the status column::

    UPDATE service_requests SET status = :new
     WHERE id = :id AND organization_id = :org AND status = :expected RETURNING id

Zero rows means somebody else moved the request first -> 409 INVALID_TRANSITION. The status
history row, audit event, assignment update and notifications are written in the same
transaction, so either all of them exist or none (LIFE-08, API-05).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgContext
from app.core.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.models import (
    AssetServiceHistory,
    Assignment,
    Estimate,
    EvidenceFile,
    Notification,
    OrganizationMembership,
    RequestStatusHistory,
    ServiceRequest,
    SlaEvent,
    TechnicianProfile,
    WorkNote,
)
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    AssignmentStatus,
    EstimateStatus,
    FileKind,
    NoteVisibility,
    NotificationType,
    RequestStatus,
    Role,
    SlaEventKind,
)
from app.services.audit import record_audit
from app.services.sla_calendar import sla_status
from app.services.visibility import get_visible_request, technician_profile_id

S = RequestStatus
STAFF = frozenset({Role.DISPATCHER, Role.ORG_ADMIN})
CUSTOMER = frozenset({Role.CUSTOMER})
TECH = frozenset({Role.TECHNICIAN})

MIN_SUMMARY_LENGTH = 20


@dataclass(frozen=True)
class Rule:
    action: str
    from_status: RequestStatus
    to_status: RequestStatus
    roles: frozenset[Role]
    actor: str = "any"  # "any" | "owner" (request's customer) | "assigned" (technician)
    reason_required: bool = False
    internal: bool = False  # performed only by another use-case (assignment creation)


# The single source of truth for allowed transitions (LIFE-01..07). Anything else is refused.
TRANSITIONS: tuple[Rule, ...] = (
    Rule("triage", S.SUBMITTED, S.TRIAGED, STAFF),
    Rule("cancel", S.SUBMITTED, S.CANCELED, CUSTOMER, actor="owner"),
    Rule("cancel", S.SUBMITTED, S.CANCELED, STAFF, reason_required=True),
    Rule("cancel", S.TRIAGED, S.CANCELED, STAFF, reason_required=True),
    Rule("cancel", S.SCHEDULED, S.CANCELED, STAFF, reason_required=True),
    Rule("schedule", S.TRIAGED, S.SCHEDULED, STAFF, internal=True),
    Rule("accept", S.SCHEDULED, S.ACCEPTED, TECH, actor="assigned"),
    Rule("decline", S.SCHEDULED, S.TRIAGED, TECH, actor="assigned", reason_required=True),
    Rule("decline", S.ACCEPTED, S.TRIAGED, TECH, actor="assigned", reason_required=True),
    Rule("unassign", S.SCHEDULED, S.TRIAGED, STAFF, reason_required=True),
    Rule("unassign", S.ACCEPTED, S.TRIAGED, STAFF, reason_required=True),
    Rule("start", S.ACCEPTED, S.IN_PROGRESS, TECH, actor="assigned"),
    Rule("block", S.IN_PROGRESS, S.BLOCKED, TECH, actor="assigned", reason_required=True),
    Rule("unblock", S.BLOCKED, S.IN_PROGRESS, TECH, actor="assigned", reason_required=True),
    Rule("complete", S.IN_PROGRESS, S.COMPLETED, TECH, actor="assigned"),
    Rule("close", S.COMPLETED, S.CLOSED, CUSTOMER, actor="owner"),
    Rule("close", S.COMPLETED, S.CLOSED, STAFF, reason_required=True),
    Rule("reopen", S.COMPLETED, S.REOPENED, CUSTOMER, actor="owner", reason_required=True),
    Rule("retriage", S.REOPENED, S.TRIAGED, STAFF),
)

TERMINAL_STATUSES = frozenset({S.CLOSED, S.CANCELED})

# Assignment status after each action (None = leave alone).
_ASSIGNMENT_AFTER: dict[str, AssignmentStatus] = {
    "accept": AssignmentStatus.ACCEPTED,
    "start": AssignmentStatus.IN_PROGRESS,
    "block": AssignmentStatus.BLOCKED,
    "unblock": AssignmentStatus.IN_PROGRESS,
    "complete": AssignmentStatus.COMPLETED,
    "decline": AssignmentStatus.DECLINED,
    "unassign": AssignmentStatus.CANCELED,
    "cancel": AssignmentStatus.CANCELED,
}


def rules_between(from_status: RequestStatus, to_status: RequestStatus) -> list[Rule]:
    return [r for r in TRANSITIONS if r.from_status == from_status and r.to_status == to_status]


def allowed_actions(
    ctx: OrgContext, request: ServiceRequest, my_assignment: AssignmentStatus | None
) -> list[dict[str, Any]]:
    """Actions the current user may perform now (LIFE-09). The server re-checks on execution."""
    result: list[dict[str, Any]] = []
    for rule in TRANSITIONS:
        if rule.internal or rule.from_status != request.status or ctx.role not in rule.roles:
            continue
        if rule.actor == "owner" and request.customer_id != ctx.user_id:
            continue
        if rule.actor == "assigned" and my_assignment != AssignmentStatus(rule.from_status.value):
            continue
        result.append(
            {
                "action": rule.action,
                "to_status": rule.to_status.value,
                "reason_required": rule.reason_required,
            }
        )
    if ctx.role in STAFF and request.status in (S.SUBMITTED, S.TRIAGED, S.REOPENED):
        result.append({"action": "edit_triage", "to_status": None, "reason_required": False})
    return result


def _notify(
    db: AsyncSession,
    org_id: uuid.UUID,
    recipients: set[uuid.UUID],
    kind: NotificationType,
    title: str,
    body: str,
    request_id: uuid.UUID,
) -> None:
    for recipient in recipients:
        db.add(
            Notification(
                organization_id=org_id,
                recipient_id=recipient,
                type=kind,
                title=title,
                body=body,
                service_request_id=request_id,
            )
        )


async def _staff_user_ids(db: AsyncSession, org_id: uuid.UUID) -> set[uuid.UUID]:
    rows = await db.execute(
        select(OrganizationMembership.user_id).where(
            OrganizationMembership.organization_id == org_id,
            OrganizationMembership.role.in_(STAFF),
            OrganizationMembership.is_active,
        )
    )
    return set(rows.scalars())


async def apply_transition(
    db: AsyncSession,
    ctx: OrgContext,
    request_id: uuid.UUID,
    to_status: RequestStatus,
    *,
    reason: str | None = None,
    summary: str | None = None,
    materials_confirmed: bool = False,
    internal: bool = False,
    commit: bool = True,
) -> ServiceRequest:
    request = await get_visible_request(db, ctx, request_id)
    if request is None:
        raise NotFoundError("Service request")
    current = request.status

    candidates = rules_between(current, to_status)
    if not candidates or (not internal and all(r.internal for r in candidates)):
        details: dict[str, Any] = {"from_status": current.value, "to_status": to_status.value}
        if any(r.internal for r in candidates):
            details["hint"] = "This transition is performed by creating an assignment"
        raise ConflictError(
            f"Transition {current.value} -> {to_status.value} is not allowed",
            code="INVALID_TRANSITION",
            details=details,
        )
    rule = next((r for r in candidates if ctx.role in r.roles), None)
    if rule is None:
        raise ForbiddenError(
            f"Role {ctx.role.value} may not perform {current.value} -> {to_status.value}",
            "INSUFFICIENT_ROLE",
        )
    if rule.actor == "owner" and request.customer_id != ctx.user_id:
        raise NotFoundError("Service request")

    reason_text = (reason or "").strip()
    if rule.reason_required and not reason_text:
        raise BusinessRuleError(f"A reason is required to {rule.action}", "REASON_REQUIRED")

    my_assignment: Assignment | None = None
    if rule.actor == "assigned":
        profile_id = await technician_profile_id(db, ctx)
        my_assignment = (
            (
                await db.execute(
                    select(Assignment).where(
                        Assignment.organization_id == ctx.organization_id,
                        Assignment.service_request_id == request.id,
                        Assignment.technician_profile_id == profile_id,
                        Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
                    )
                )
            )
            .scalars()
            .first()
            if profile_id
            else None
        )
        if my_assignment is None:
            raise ForbiddenError("This task is not assigned to you", "NOT_ASSIGNED")
        if my_assignment.status != AssignmentStatus(current.value):
            raise ConflictError(
                "Assignment state does not match the request state", code="INVALID_TRANSITION"
            )

    summary_text = (summary or "").strip()
    if rule.action == "start":
        blocking = await db.execute(
            select(
                exists().where(
                    Estimate.organization_id == ctx.organization_id,
                    Estimate.service_request_id == request.id,
                    Estimate.status.in_(
                        (EstimateStatus.AWAITING_APPROVAL, EstimateStatus.REJECTED)
                    ),
                )
            )
        )
        if blocking.scalar_one():  # EST-04
            raise ConflictError(
                "Work cannot start until the submitted estimate is approved "
                "(a rejected estimate must be replaced or withdrawn)",
                code="ESTIMATE_BLOCKS_START",
            )
    if rule.action == "complete":
        if len(summary_text) < MIN_SUMMARY_LENGTH:
            raise BusinessRuleError(
                f"A completion summary of at least {MIN_SUMMARY_LENGTH} characters is required",
                "SUMMARY_TOO_SHORT",
            )
        if not materials_confirmed:
            raise BusinessRuleError(
                "Confirm that all used materials are recorded (materials_confirmed=true)",
                "MATERIALS_NOT_CONFIRMED",
            )
        photos = await db.execute(
            select(
                exists().where(
                    EvidenceFile.organization_id == ctx.organization_id,
                    EvidenceFile.service_request_id == request.id,
                    EvidenceFile.kind == FileKind.COMPLETION_PHOTO,
                )
            )
        )
        if not photos.scalar_one():
            raise BusinessRuleError(
                "At least one completion photo is required", "COMPLETION_PHOTO_REQUIRED"
            )

    now = datetime.now(UTC)
    values: dict[str, Any] = {"status": to_status}
    final_sla: str | None = None
    if rule.action == "complete":
        final_sla = sla_status(
            now=now,
            status=to_status,
            due_at=request.sla_due_at,
            at_risk_at=request.sla_at_risk_at,
            final_status=None,
        )
        values["sla_final_status"] = final_sla

    # Compare-and-set on the status: the only place where a request changes state.
    moved = await db.execute(
        update(ServiceRequest)
        .where(
            ServiceRequest.id == request.id,
            ServiceRequest.organization_id == ctx.organization_id,
            ServiceRequest.status == current,
        )
        .values(**values)
        .returning(ServiceRequest.id)
    )
    if moved.first() is None:
        raise ConflictError(
            "The request was changed by someone else; reload and retry",
            code="INVALID_TRANSITION",
            details={"from_status": current.value, "to_status": to_status.value},
        )

    # --- effects, all inside the same transaction ---------------------------------------
    note_text = summary_text if rule.action == "complete" else reason_text
    affected_tech_users: set[uuid.UUID] = set()
    if rule.action in _ASSIGNMENT_AFTER:
        target = _ASSIGNMENT_AFTER[rule.action]
        stmt = update(Assignment).where(
            Assignment.organization_id == ctx.organization_id,
            Assignment.service_request_id == request.id,
        )
        if my_assignment is not None:
            stmt = stmt.where(
                Assignment.id == my_assignment.id, Assignment.status == my_assignment.status
            )
        else:  # staff action: whichever visit is currently active
            stmt = stmt.where(Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES))
            affected_tech_users = set(
                (
                    await db.execute(
                        select(TechnicianProfile.user_id)
                        .join(
                            Assignment,
                            (Assignment.technician_profile_id == TechnicianProfile.id)
                            & (Assignment.organization_id == TechnicianProfile.organization_id),
                        )
                        .where(
                            Assignment.organization_id == ctx.organization_id,
                            Assignment.service_request_id == request.id,
                            Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
                        )
                    )
                ).scalars()
            )
        values_a: dict[str, Any] = {"status": target}
        if target in (AssignmentStatus.DECLINED, AssignmentStatus.CANCELED):
            values_a["reason"] = reason_text
        result = await db.execute(stmt.values(**values_a))
        if my_assignment is not None and getattr(result, "rowcount", 0) != 1:
            raise ConflictError("The assignment was changed concurrently", "INVALID_TRANSITION")

    db.add(
        RequestStatusHistory(
            organization_id=ctx.organization_id,
            service_request_id=request.id,
            from_status=current,
            to_status=to_status,
            actor_id=ctx.user_id,
            reason=note_text or None,
        )
    )
    if rule.action in ("unblock", "complete") and note_text:
        db.add(  # the resolution note / final summary is kept as a work note (LIFE-04, LIFE-05)
            WorkNote(
                organization_id=ctx.organization_id,
                service_request_id=request.id,
                author_id=ctx.user_id,
                visibility=NoteVisibility.PUBLIC
                if rule.action == "complete"
                else NoteVisibility.INTERNAL,
                body=note_text,
            )
        )
    if rule.action == "complete":
        db.add(
            SlaEvent(
                organization_id=ctx.organization_id,
                service_request_id=request.id,
                kind=SlaEventKind.COMPLETED,
                occurred_at=now,
                data={"result": final_sla},
            )
        )
        if request.asset_id is not None:  # ASSET-04: equipment history
            db.add(
                AssetServiceHistory(
                    organization_id=ctx.organization_id,
                    asset_id=request.asset_id,
                    service_request_id=request.id,
                    event_type="SERVICE_COMPLETED",
                    summary=summary_text,
                    occurred_at=now,
                )
            )

    title = f"Request '{request.title}'"
    if rule.action == "decline":
        _notify(
            db,
            ctx.organization_id,
            await _staff_user_ids(db, ctx.organization_id),
            NotificationType.TECHNICIAN_DECLINED,
            f"{title}: technician declined",
            reason_text,
            request.id,
        )
    elif rule.action == "complete":
        _notify(
            db,
            ctx.organization_id,
            {request.customer_id},
            NotificationType.COMPLETION,
            f"{title} was completed",
            summary_text,
            request.id,
        )
    elif rule.action == "reopen":
        _notify(
            db,
            ctx.organization_id,
            await _staff_user_ids(db, ctx.organization_id),
            NotificationType.REOPENED,
            f"{title}: customer requested rework",
            reason_text,
            request.id,
        )
    elif rule.action in ("unassign", "cancel") and affected_tech_users:
        _notify(
            db,
            ctx.organization_id,
            affected_tech_users - {ctx.user_id},
            NotificationType.ASSIGNMENT,
            f"{title}: assignment removed",
            reason_text,
            request.id,
        )

    record_audit(
        db,
        action="REQUEST_TRANSITION",
        entity_type="ServiceRequest",
        entity_id=request.id,
        organization_id=ctx.organization_id,
        actor_id=ctx.user_id,
        before={"status": current.value},
        after={"status": to_status.value, "action": rule.action, "reason": note_text or None},
        ip_address=ctx.ip,
    )
    if commit:  # callers composing a larger transaction (assignment creation) pass False
        await db.commit()
    return (
        await db.execute(
            select(ServiceRequest)
            .where(ServiceRequest.id == request.id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
