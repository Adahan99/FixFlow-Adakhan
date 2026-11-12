import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.exceptions import BusinessLogicError, ConflictError
from app.models.estimate import Estimate, EstimateStatusEnum
from app.models.file import EvidenceFile, FileTypeEnum
from app.models.organization import RoleEnum
from app.models.request import RequestStatusEnum, ServiceRequest

VALID_TRANSITIONS: dict[RequestStatusEnum, list[RequestStatusEnum]] = {
    RequestStatusEnum.SUBMITTED: [RequestStatusEnum.TRIAGED, RequestStatusEnum.CANCELED],
    RequestStatusEnum.TRIAGED: [RequestStatusEnum.SCHEDULED, RequestStatusEnum.CANCELED],
    RequestStatusEnum.SCHEDULED: [
        RequestStatusEnum.ACCEPTED,
        RequestStatusEnum.TRIAGED,
        RequestStatusEnum.CANCELED,
    ],
    RequestStatusEnum.ACCEPTED: [RequestStatusEnum.IN_PROGRESS, RequestStatusEnum.TRIAGED],
    RequestStatusEnum.IN_PROGRESS: [RequestStatusEnum.BLOCKED, RequestStatusEnum.COMPLETED],
    RequestStatusEnum.BLOCKED: [RequestStatusEnum.IN_PROGRESS],
    RequestStatusEnum.COMPLETED: [RequestStatusEnum.CLOSED, RequestStatusEnum.REOPENED],
    RequestStatusEnum.REOPENED: [RequestStatusEnum.TRIAGED],
    RequestStatusEnum.CLOSED: [],  # Terminal
    RequestStatusEnum.CANCELED: [],  # Terminal
}


async def transition_service_request(
    session: AsyncSession,
    service_request: ServiceRequest,
    target_status: RequestStatusEnum,
    user_id: uuid.UUID,
    user_role: RoleEnum,
    reason: str | None = None,
    completion_summary: str | None = None,
) -> ServiceRequest:
    current_status = service_request.status

    if target_status not in VALID_TRANSITIONS.get(current_status, []):
        raise BusinessLogicError(
            f"Invalid status transition from {current_status.value} to {target_status.value}."
        )

    # Permission checks for transitions
    if current_status == RequestStatusEnum.SUBMITTED and target_status == RequestStatusEnum.TRIAGED:
        if user_role not in (RoleEnum.DISPATCHER, RoleEnum.ADMIN):
            raise BusinessLogicError("Only dispatcher or administrator can triage requests")

    elif target_status == RequestStatusEnum.SCHEDULED:
        if user_role not in (RoleEnum.DISPATCHER, RoleEnum.ADMIN):
            raise BusinessLogicError("Only dispatcher or administrator can schedule requests")

    elif (
        current_status == RequestStatusEnum.SCHEDULED
        and target_status == RequestStatusEnum.ACCEPTED
    ):
        if user_role != RoleEnum.TECHNICIAN:
            raise BusinessLogicError("Only the assigned technician can accept the task")

    elif (
        current_status == RequestStatusEnum.ACCEPTED
        and target_status == RequestStatusEnum.IN_PROGRESS
    ):
        if user_role != RoleEnum.TECHNICIAN:
            raise BusinessLogicError("Only technician can start work")
        # EST-04: If estimate is in AWAITING_APPROVAL, start is blocked
        stmt = select(Estimate).where(
            Estimate.service_request_id == service_request.id,
            Estimate.status == EstimateStatusEnum.AWAITING_APPROVAL,
        )
        res = await session.execute(stmt)
        if res.scalar_one_or_none() is not None:
            raise ConflictError("Cannot start work while an estimate is awaiting customer approval")

    elif target_status == RequestStatusEnum.BLOCKED:
        if not reason or len(reason.strip()) == 0:
            raise BusinessLogicError("Blocking a task requires a mandatory reason (LIFE-04)")
        service_request.blocked_reason = reason

    elif (
        current_status == RequestStatusEnum.BLOCKED
        and target_status == RequestStatusEnum.IN_PROGRESS
    ):
        if not reason or len(reason.strip()) == 0:
            raise BusinessLogicError("Resuming a blocked task requires a resolution note (LIFE-04)")

    elif target_status == RequestStatusEnum.COMPLETED:
        if user_role != RoleEnum.TECHNICIAN:
            raise BusinessLogicError("Only technician can mark task completed")
        # LIFE-05: summary note >= 20 chars, >= 1 valid photo
        if not completion_summary or len(completion_summary.strip()) < 20:
            raise BusinessLogicError("Completion summary must be at least 20 characters (LIFE-05)")
        service_request.completion_summary = completion_summary

        # Check at least one photo
        stmt_photos = select(func.count(EvidenceFile.id)).where(
            EvidenceFile.service_request_id == service_request.id,
            EvidenceFile.file_type == FileTypeEnum.COMPLETION_PHOTO,
        )
        photo_count = (await session.execute(stmt_photos)).scalar() or 0
        if photo_count < 1:
            raise BusinessLogicError("Completion requires at least one completion photo (LIFE-05)")

    elif target_status == RequestStatusEnum.CLOSED:
        if user_role == RoleEnum.CUSTOMER:
            pass
        elif user_role in (RoleEnum.DISPATCHER, RoleEnum.ADMIN):
            if not reason:
                raise BusinessLogicError(
                    "Closing completed request by dispatcher/admin requires reason (LIFE-06)"
                )
        else:
            raise BusinessLogicError("Unauthorized role for closing request")

    elif target_status == RequestStatusEnum.REOPENED:
        if user_role != RoleEnum.CUSTOMER:
            raise BusinessLogicError("Only customer can reopen a completed request (LIFE-06)")
        if not reason:
            raise BusinessLogicError("Reopening requires a reason (LIFE-06)")
        service_request.reopen_reason = reason

    elif target_status == RequestStatusEnum.CANCELED:
        if user_role == RoleEnum.CUSTOMER:
            if current_status != RequestStatusEnum.SUBMITTED:
                raise BusinessLogicError("Customer can only cancel SUBMITTED requests (LIFE-07)")
        elif user_role in (RoleEnum.DISPATCHER, RoleEnum.ADMIN):
            if not reason:
                raise BusinessLogicError(
                    "Cancellation by dispatcher/admin requires reason (LIFE-07)"
                )
            service_request.cancellation_reason = reason
        else:
            raise BusinessLogicError("Unauthorized role to cancel request")

    # Record audit & update state
    old_status = service_request.status.value
    service_request.status = target_status

    await record_audit_event(
        session=session,
        organization_id=service_request.organization_id,
        action=f"TRANSITION_{target_status.value}",
        target_type="ServiceRequest",
        target_id=str(service_request.id),
        user_id=user_id,
        changes_before={"status": old_status},
        changes_after={"status": target_status.value, "reason": reason},
    )

    return service_request
