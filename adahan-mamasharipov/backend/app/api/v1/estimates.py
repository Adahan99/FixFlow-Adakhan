import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import require_roles
from app.core.database import get_db
from app.models.estimate import Estimate, EstimateLine, EstimateStatusEnum
from app.models.organization import OrganizationMembership, RoleEnum
from app.schemas.estimate import EstimateCreate, EstimateDecision, EstimateResponse

router = APIRouter(prefix="/estimates", tags=["Estimates"])


@router.post("", response_model=EstimateResponse)
async def create_estimate(
    data: EstimateCreate,
    membership: Annotated[
        OrganizationMembership, Depends(require_roles(RoleEnum.DISPATCHER, RoleEnum.ADMIN))
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Find latest version for this request
    stmt_v = (
        select(Estimate.version)
        .where(Estimate.service_request_id == data.service_request_id)
        .order_by(desc(Estimate.version))
        .limit(1)
    )
    latest_v = (await db.execute(stmt_v)).scalar_one_or_none() or 0
    new_version = latest_v + 1

    # Mark previous estimates as SUPERSEDED
    stmt_prev = select(Estimate).where(
        Estimate.service_request_id == data.service_request_id,
        Estimate.status.in_(
            [
                EstimateStatusEnum.DRAFT,
                EstimateStatusEnum.AWAITING_APPROVAL,
                EstimateStatusEnum.REJECTED,
            ]
        ),
    )
    res_prev = await db.execute(stmt_prev)
    for prev in res_prev.scalars().all():
        prev.status = EstimateStatusEnum.SUPERSEDED

    # Calculate labor total
    labor_total_tyiyn = int((data.labor_minutes / 60.0) * data.labor_hourly_rate_tyiyn)

    # Calculate materials total
    materials_total_tyiyn = sum(line.quantity * line.unit_price_tyiyn for line in data.lines)
    grand_total_tyiyn = labor_total_tyiyn + materials_total_tyiyn

    estimate = Estimate(
        id=uuid.uuid4(),
        organization_id=membership.organization_id,
        service_request_id=data.service_request_id,
        version=new_version,
        labor_minutes=data.labor_minutes,
        labor_hourly_rate_tyiyn=data.labor_hourly_rate_tyiyn,
        labor_total_tyiyn=labor_total_tyiyn,
        materials_total_tyiyn=materials_total_tyiyn,
        grand_total_tyiyn=grand_total_tyiyn,
        status=EstimateStatusEnum.AWAITING_APPROVAL,
    )
    db.add(estimate)
    await db.flush()

    for line in data.lines:
        eline = EstimateLine(
            id=uuid.uuid4(),
            estimate_id=estimate.id,
            inventory_item_id=line.inventory_item_id,
            name=line.name,
            quantity=line.quantity,
            unit_price_tyiyn=line.unit_price_tyiyn,
            total_price_tyiyn=line.quantity * line.unit_price_tyiyn,
        )
        db.add(eline)

    await db.commit()
    await db.refresh(estimate, ["lines"])
    return EstimateResponse.model_validate(estimate)


@router.post("/{estimate_id}/decision", response_model=EstimateResponse)
async def decide_estimate(
    estimate_id: uuid.UUID,
    data: EstimateDecision,
    membership: Annotated[OrganizationMembership, Depends(require_roles(RoleEnum.CUSTOMER))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    stmt = (
        select(Estimate)
        .where(
            Estimate.id == estimate_id,
            Estimate.organization_id == membership.organization_id,
        )
        .options(selectinload(Estimate.lines))
        .with_for_update()
    )
    estimate = (await db.execute(stmt)).scalar_one_or_none()
    if not estimate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Estimate not found")

    if estimate.status != EstimateStatusEnum.AWAITING_APPROVAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Estimate is not awaiting approval"
        )

    if data.action.upper() == "APPROVE":
        estimate.status = EstimateStatusEnum.APPROVED
        estimate.approved_by_user_id = membership.user_id
        estimate.approved_at = datetime.now(UTC)
    elif data.action.upper() == "REJECT":
        if not data.reason:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Rejection requires reason (EST-03)"
            )
        estimate.status = EstimateStatusEnum.REJECTED
        estimate.rejection_reason = data.reason
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Action must be APPROVE or REJECT"
        )

    await db.commit()
    await db.refresh(estimate)
    return EstimateResponse.model_validate(estimate)
