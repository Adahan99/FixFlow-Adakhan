"""Notifications, SLA escalation, feedback, timeline and the live channel (COMM-03..07, SLA-06, API-06)."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from app.core.database import AsyncSessionLocal
from app.models import Notification, ServiceRequest, SlaEvent
from app.models.enums import NotificationType, RequestStatus, Role, SlaEventKind
from app.services.escalation import escalate_overdue
from app.services.live import Viewer, allowed, hub
from tests.factories import build_world, make_request_in_state

S = RequestStatus


async def _task(world, status=S.IN_PROGRESS):
    return await make_request_in_state(
        world.org, world.customer_id, status, technician_profile_id=world.tech_profile
    )


async def _note(client, session, org, rid, vis="PUBLIC"):
    r = await client.post(
        f"/api/v1/requests/{rid}/notes",
        json={"client_command_id": str(uuid.uuid4()), "visibility": vis, "body": "On my way"},
        headers=session.h(org),
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _make_overdue(rid):
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ServiceRequest)
            .where(ServiceRequest.id == rid)
            .values(
                sla_due_at=datetime.now(UTC) - timedelta(hours=1),
                sla_at_risk_at=datetime.now(UTC) - timedelta(hours=3),
            )
        )
        await db.commit()


async def test_notifications_are_private_to_the_recipient(client, world):
    rid = await _task(world, S.SUBMITTED)
    await _make_overdue(rid)
    async with AsyncSessionLocal() as db:
        await escalate_overdue(db, datetime.now(UTC))

    mine = await client.get("/api/v1/notifications", headers=world.dispatcher.h(world.org))
    items = mine.json()["items"]
    assert [n["type"] for n in items] == ["SLA_OVERDUE"]
    count = await client.get(
        "/api/v1/notifications/unread-count", headers=world.dispatcher.h(world.org)
    )
    assert count.json()["count"] == 1

    # Another member of the same organization (even an admin) cannot read or mark it.
    nid = items[0]["id"]
    customer_view = await client.get("/api/v1/notifications", headers=world.customer.h(world.org))
    assert customer_view.json()["total"] == 0
    foreign = await client.post(
        f"/api/v1/notifications/{nid}/read", headers=world.customer.h(world.org)
    )
    assert foreign.status_code == 404

    read = await client.post(
        f"/api/v1/notifications/{nid}/read", headers=world.dispatcher.h(world.org)
    )
    assert read.status_code == 200 and read.json()["read_at"]
    again = await client.post(
        f"/api/v1/notifications/{nid}/read", headers=world.dispatcher.h(world.org)
    )
    assert again.json()["read_at"] == read.json()["read_at"]
    unread = await client.get(
        "/api/v1/notifications?unread_only=true", headers=world.dispatcher.h(world.org)
    )
    assert unread.json()["total"] == 0


async def test_escalation_happens_once_even_when_runs_overlap(client, world):
    rid = await _task(world, S.TRIAGED)
    await _make_overdue(rid)
    paused = await _task(world, S.ACCEPTED)
    await _make_overdue(paused)
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ServiceRequest)
            .where(ServiceRequest.id == paused)
            .values(sla_paused_at=datetime.now(UTC))
        )
        await db.commit()

    async def run():
        async with AsyncSessionLocal() as db:
            return await escalate_overdue(db, datetime.now(UTC))

    counts = await asyncio.gather(run(), run(), run())
    assert sum(counts) == 1
    assert await run() == 0
    async with AsyncSessionLocal() as db:
        events = (
            await db.execute(
                select(func.count()).where(
                    SlaEvent.service_request_id == rid, SlaEvent.kind == SlaEventKind.ESCALATED
                )
            )
        ).scalar_one()
        notes = (
            await db.execute(
                select(func.count()).where(
                    Notification.service_request_id == rid,
                    Notification.type == NotificationType.SLA_OVERDUE,
                )
            )
        ).scalar_one()
        paused_escalated = (
            await db.execute(select(ServiceRequest.escalated_at).where(ServiceRequest.id == paused))
        ).scalar_one()
    assert events == 1
    assert notes == 2  # one per staff member (admin + dispatcher), never duplicated
    assert paused_escalated is None  # the clock is paused while an estimate awaits approval


async def test_feedback_only_from_the_customer_on_a_closed_request_once(client, world):
    open_rid = await _task(world, S.COMPLETED)
    r = await client.post(
        f"/api/v1/requests/{open_rid}/feedback",
        json={"rating": 5},
        headers=world.customer.h(world.org),
    )
    assert r.status_code == 409
    rid = await _task(world, S.CLOSED)
    assert (
        await client.post(
            f"/api/v1/requests/{rid}/feedback",
            json={"rating": 6},
            headers=world.customer.h(world.org),
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/requests/{rid}/feedback",
            json={"rating": 4},
            headers=world.dispatcher.h(world.org),
        )
    ).status_code == 403
    ok = await client.post(
        f"/api/v1/requests/{rid}/feedback",
        json={"rating": 4, "comment": "Quick and tidy"},
        headers=world.customer.h(world.org),
    )
    assert ok.status_code == 201 and ok.json()["rating"] == 4
    twice = await client.post(
        f"/api/v1/requests/{rid}/feedback", json={"rating": 1}, headers=world.customer.h(world.org)
    )
    assert twice.status_code == 409


async def test_timeline_merges_sources_and_hides_internal_items_from_customers(client, world):
    rid = await _task(world)
    await _note(client, world.tech, world.org, rid, "PUBLIC")
    await _note(client, world.dispatcher, world.org, rid, "INTERNAL")
    staff = await client.get(
        f"/api/v1/requests/{rid}/timeline", headers=world.dispatcher.h(world.org)
    )
    customer = await client.get(
        f"/api/v1/requests/{rid}/timeline", headers=world.customer.h(world.org)
    )
    staff_kinds = [e["kind"] for e in staff.json()]
    assert staff_kinds[0] == "REQUEST_CREATED"
    assert {"ASSIGNMENT", "NOTE", "FILE_ADDED"} <= set(staff_kinds)
    assert staff_kinds.count("NOTE") == 2
    assert [e["kind"] for e in customer.json()].count("NOTE") == 1
    times = [e["at"] for e in staff.json()]
    assert times == sorted(times)
    other = await build_world(client, "Outer")
    assert (
        await client.get(f"/api/v1/requests/{rid}/timeline", headers=other.dispatcher.h(other.org))
    ).status_code == 404


async def test_live_events_arrive_after_commit_through_listen_notify(client, world):
    rid = await _task(world)
    queue = await hub.subscribe()
    try:
        await asyncio.sleep(1.0)  # let the listener connection start
        note = await _note(client, world.tech, world.org, rid, "PUBLIC")
        event = None
        for _ in range(20):
            candidate = await asyncio.wait_for(queue.get(), 5)
            if candidate.get("entity") == "work_notes":
                event = candidate
                break
        assert event is not None
        assert event["id"] == note["id"] and event["request_id"] == str(rid)
        assert event["org"] == str(world.org) and event["op"] == "INSERT"
    finally:
        hub.unsubscribe(queue)


async def test_live_filtering_per_recipient(client, world):
    rid = await _task(world)
    org = str(world.org)

    def viewer(role, user_id):
        return Viewer(world.org, uuid.UUID(str(user_id)), role, uuid.uuid4())

    customer = viewer(Role.CUSTOMER, world.customer_id)
    customer2 = viewer(Role.CUSTOMER, world.customer2_id)
    dispatcher = viewer(Role.DISPATCHER, world.dispatcher.user_id)
    tech2 = viewer(Role.TECHNICIAN, world.tech2.user_id)
    base = {"org": org, "request_id": str(rid), "id": str(uuid.uuid4()), "op": "INSERT"}
    async with AsyncSessionLocal() as db:
        internal = {**base, "entity": "work_notes", "visibility": "INTERNAL"}
        public = {**base, "entity": "work_notes", "visibility": "PUBLIC"}
        draft = {**base, "entity": "estimates", "status": "DRAFT"}
        assert await allowed(db, dispatcher, internal)
        assert not await allowed(db, customer, internal)
        assert await allowed(db, customer, public)
        assert not await allowed(db, customer2, public)  # not their request
        assert not await allowed(db, tech2, public)  # not assigned
        assert not await allowed(db, customer, draft)
        assert await allowed(db, dispatcher, draft)
        assert not await allowed(db, dispatcher, {**public, "org": str(uuid.uuid4())})
        mine = {"org": org, "entity": "notifications", "recipient_id": str(world.customer_id)}
        assert await allowed(db, customer, mine)
        assert not await allowed(db, dispatcher, mine)


async def test_stream_requires_authentication_and_membership(client, world):
    assert (await client.get("/api/v1/stream")).status_code == 401
    other = await build_world(client, "Stranger")
    r = await client.get("/api/v1/stream", headers=world.dispatcher.h(other.org))
    assert r.status_code == 403
