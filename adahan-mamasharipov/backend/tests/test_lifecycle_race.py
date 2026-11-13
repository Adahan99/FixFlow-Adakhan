"""Concurrent transitions: the compare-and-set on status lets exactly one request win (LIFE-08)."""

import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import (
    AssetServiceHistory,
    Assignment,
    AuditEvent,
    Notification,
    RequestStatusHistory,
    ServiceRequest,
    SlaEvent,
)
from app.models.enums import AssignmentStatus, RequestStatus
from tests.factories import make_asset, make_request_in_state
from tests.test_lifecycle import count, post, status_of

S = RequestStatus


async def _fresh(world, status, **kw):
    return await make_request_in_state(
        world.org, world.customer_id, status, technician_profile_id=world.tech_profile, **kw
    )


async def test_identical_concurrent_transitions_succeed_exactly_once(client, world):
    request_id = await _fresh(world, S.SUBMITTED)

    results = await asyncio.gather(
        *[post(client, world.dispatcher, world.org, request_id, S.TRIAGED) for _ in range(8)]
    )

    codes = sorted(r.status_code for r in results)
    assert codes == [200] + [409] * 7
    for r in results:
        if r.status_code == 409:
            assert r.json()["error"]["code"] == "INVALID_TRANSITION"
    assert await status_of(request_id) == S.TRIAGED
    # Exactly one history row and one audit event for the single successful transition.
    assert await count(RequestStatusHistory, service_request_id=request_id) == 1
    assert await count(AuditEvent, action="REQUEST_TRANSITION") == 1


async def test_competing_transitions_one_winner_and_consistent_history(client, world):
    for _ in range(5):
        request_id = await _fresh(world, S.SUBMITTED)
        cancel, triage = await asyncio.gather(
            post(client, world.customer, world.org, request_id, S.CANCELED, reason=None),
            post(client, world.dispatcher, world.org, request_id, S.TRIAGED),
        )
        assert sorted([cancel.status_code, triage.status_code]) == [200, 409]
        winner = S.CANCELED if cancel.status_code == 200 else S.TRIAGED
        assert await status_of(request_id) == winner
        async with AsyncSessionLocal() as db:
            rows = (
                (
                    await db.execute(
                        select(RequestStatusHistory.to_status).where(
                            RequestStatusHistory.service_request_id == request_id
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert rows == [winner]


async def test_concurrent_completion_has_exactly_one_set_of_side_effects(client, world):
    asset = await make_asset(world.org, world.property_id)
    request_id = await _fresh(world, S.IN_PROGRESS, asset_id=asset)

    results = await asyncio.gather(
        *[post(client, world.tech, world.org, request_id, S.COMPLETED) for _ in range(6)]
    )

    assert sorted(r.status_code for r in results) == [200] + [409] * 5
    assert await count(Notification) == 1
    assert await count(SlaEvent) == 1
    assert await count(AssetServiceHistory) == 1
    assert await count(RequestStatusHistory, service_request_id=request_id) == 1


async def test_technician_accept_versus_dispatcher_unassign_leave_a_consistent_state(client, world):
    for _ in range(4):
        request_id = await _fresh(world, S.SCHEDULED)
        accept, unassign = await asyncio.gather(
            post(client, world.tech, world.org, request_id, S.ACCEPTED),
            post(client, world.dispatcher, world.org, request_id, S.TRIAGED, reason="Re-plan"),
        )
        statuses = sorted([accept.status_code, unassign.status_code])
        # Accept first -> ACCEPTED, then unassign is still legal (ACCEPTED->TRIAGED), so both may
        # succeed in sequence; what must never happen is a state mismatch between request and visit.
        assert statuses in ([200, 200], [200, 404], [200, 409]), statuses
        async with AsyncSessionLocal() as db:
            request_status = (
                await db.execute(
                    select(ServiceRequest.status).where(ServiceRequest.id == request_id)
                )
            ).scalar_one()
            visit = (
                await db.execute(
                    select(Assignment.status).where(Assignment.service_request_id == request_id)
                )
            ).scalar_one()
        expected = {
            S.ACCEPTED: AssignmentStatus.ACCEPTED,
            S.TRIAGED: AssignmentStatus.CANCELED,
        }
        assert visit == expected[request_status], (request_status, visit)
