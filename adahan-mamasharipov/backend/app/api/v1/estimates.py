"""Estimates: drafts, immutable submitted versions, customer decision (EST-01..06)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DB, Org, OrgContext, require_roles
from app.core.exceptions import NotFoundError
from app.models import Estimate
from app.models.enums import EstimateStatus, Role
from app.schemas.estimates import (
    EstimateDecision,
    EstimateIn,
    EstimateLineOut,
    EstimateOut,
    EstimateWithdraw,
)
from app.services import estimates as svc
from app.services.idempotency import run_idempotent
from app.services.visibility import get_visible_request

router = APIRouter(tags=["Estimates"])
Staff = Annotated[OrgContext, Depends(require_roles(Role.ORG_ADMIN, Role.DISPATCHER))]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


async def _out(db: AsyncSession, estimate: Estimate) -> dict:
    lines = (await svc.lines_of(db, [estimate.id]))[estimate.id]
    data = EstimateOut.model_validate(
        {
            **{c: getattr(estimate, c) for c in EstimateOut.model_fields if c != "lines"},
            "lines": [EstimateLineOut.model_validate(line) for line in lines],
        }
    )
    return data.model_dump(mode="json")


def _respond(result) -> JSONResponse:
    return JSONResponse(
        result.body,
        status_code=result.status_code,
        headers={"Idempotent-Replayed": "true"} if result.replayed else None,
    )


@router.get("/requests/{request_id}/estimates", response_model=list[EstimateOut])
async def list_estimates(request_id: uuid.UUID, ctx: Org, db: DB):
    """All versions, oldest first. Customers and technicians do not see drafts."""
    if await get_visible_request(db, ctx, request_id) is None:
        raise NotFoundError("Service request")
    stmt = select(Estimate).where(
        Estimate.organization_id == ctx.organization_id,
        Estimate.service_request_id == request_id,
    )
    if ctx.role in (Role.CUSTOMER, Role.TECHNICIAN):
        stmt = stmt.where(Estimate.status != EstimateStatus.DRAFT)
    rows = list((await db.execute(stmt.order_by(Estimate.version))).scalars())
    return [await _out(db, e) for e in rows]


@router.post("/requests/{request_id}/estimates", response_model=EstimateOut, status_code=201)
async def create_estimate(
    request_id: uuid.UUID,
    data: EstimateIn,
    ctx: Staff,
    db: DB,
    idempotency_key: IdempotencyKeyHeader = None,
):
    """Creates the next version as a DRAFT (EST-01)."""

    async def execute() -> tuple[int, dict]:
        estimate = await svc.create_draft(db, ctx, request_id, data)
        return 201, await _out(db, estimate)

    return _respond(
        await run_idempotent(
            db,
            organization_id=ctx.organization_id,
            actor_id=ctx.user_id,
            scope=f"estimates.create:{request_id}",
            key=idempotency_key,
            payload=data.model_dump(mode="json"),
            execute=execute,
        )
    )


@router.get("/estimates/{estimate_id}", response_model=EstimateOut)
async def get_estimate(estimate_id: uuid.UUID, ctx: Org, db: DB):
    return await _out(db, await svc.visible_estimate(db, ctx, estimate_id))


@router.put("/estimates/{estimate_id}", response_model=EstimateOut)
async def put_estimate(estimate_id: uuid.UUID, data: EstimateIn, ctx: Staff, db: DB):
    """Replaces labor and lines of a DRAFT. Submitted versions are immutable (EST-02)."""
    estimate = await svc.update_draft(db, ctx, estimate_id, data)
    body = await _out(db, estimate)
    await db.commit()
    return body


@router.post("/estimates/{estimate_id}/submit", response_model=EstimateOut)
async def submit_estimate(estimate_id: uuid.UUID, ctx: Staff, db: DB):
    """DRAFT -> AWAITING_APPROVAL; the previous current version becomes SUPERSEDED."""
    estimate = await svc.submit(db, ctx, estimate_id)
    body = await _out(db, estimate)
    await db.commit()
    return body


@router.post("/estimates/{estimate_id}/decision", response_model=EstimateOut)
async def decide_estimate(
    estimate_id: uuid.UUID,
    data: EstimateDecision,
    ctx: Org,
    db: DB,
    idempotency_key: IdempotencyKeyHeader = None,
):
    """The request's customer approves or rejects (reason required) the awaiting version."""

    async def execute() -> tuple[int, dict]:
        estimate = await svc.decide(
            db, ctx, estimate_id, approve=data.decision == "APPROVE", reason=data.reason
        )
        return 200, await _out(db, estimate)

    return _respond(
        await run_idempotent(
            db,
            organization_id=ctx.organization_id,
            actor_id=ctx.user_id,
            scope=f"estimates.decision:{estimate_id}",
            key=idempotency_key,
            payload=data.model_dump(mode="json"),
            execute=execute,
        )
    )


@router.post("/estimates/{estimate_id}/withdraw", response_model=EstimateOut)
async def withdraw_estimate(estimate_id: uuid.UUID, data: EstimateWithdraw, ctx: Staff, db: DB):
    """Withdraws an awaiting or rejected version so work can start without one (EST-04)."""
    estimate = await svc.withdraw(db, ctx, estimate_id, data.reason.strip())
    body = await _out(db, estimate)
    await db.commit()
    return body
