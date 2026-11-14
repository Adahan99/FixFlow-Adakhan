"""Technician "on my way": ETA, who may send it, customer notification, no duplicates."""

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models import Notification
from app.models.enums import NotificationType, RequestStatus
from tests.factories import make_request_in_state

S = RequestStatus


async def _job(world, status=S.SCHEDULED):
    return await make_request_in_state(
        world.org, world.customer_id, status, technician_profile_id=world.tech_profile
    )


async def _count(rid) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(Notification)
                .where(
                    Notification.service_request_id == rid,
                    Notification.type == NotificationType.EN_ROUTE,
                )
            )
        ).scalar_one()


async def test_assigned_technician_announces_and_customer_is_notified(client, world):
    rid = await _job(world)
    r = await client.post(
        f"/api/v1/requests/{rid}/en-route",
        json={"eta_minutes": 20},
        headers=world.tech.h(world.org),
    )
    assert r.status_code == 200, r.text
    assert r.json()["eta_minutes"] == 20

    detail = await client.get(f"/api/v1/requests/{rid}", headers=world.customer.h(world.org))
    assignment = detail.json()["assignments"][0]
    assert assignment["eta_minutes"] == 20 and assignment["en_route_at"] is not None

    inbox = await client.get("/api/v1/notifications", headers=world.customer.h(world.org))
    assert [n["type"] for n in inbox.json()["items"]] == ["EN_ROUTE"]


async def test_same_eta_is_idempotent_and_new_eta_notifies_again(client, world):
    rid = await _job(world, S.ACCEPTED)
    url = f"/api/v1/requests/{rid}/en-route"
    for eta in (15, 15):
        assert (
            await client.post(url, json={"eta_minutes": eta}, headers=world.tech.h(world.org))
        ).status_code == 200
    assert await _count(rid) == 1
    await client.post(url, json={"eta_minutes": 30}, headers=world.tech.h(world.org))
    assert await _count(rid) == 2


async def test_only_the_assigned_technician_in_a_visit_state_may_announce(client, world):
    rid = await _job(world)
    url = f"/api/v1/requests/{rid}/en-route"
    body = {"eta_minutes": 20}
    # Another technician, the customer and staff are refused; none of them creates a notification.
    other = await client.post(url, json=body, headers=world.tech2.h(world.org))
    assert other.status_code in (403, 404)
    assert (
        await client.post(url, json=body, headers=world.customer.h(world.org))
    ).status_code == 403
    assert (
        await client.post(url, json=body, headers=world.dispatcher.h(world.org))
    ).status_code == 403
    assert await _count(rid) == 0

    started = await _job(world, S.IN_PROGRESS)
    late = await client.post(
        f"/api/v1/requests/{started}/en-route", json=body, headers=world.tech.h(world.org)
    )
    assert late.status_code == 400 and late.json()["error"]["code"] == "NOT_EN_ROUTE_STATE"


async def test_eta_must_be_reasonable(client, world):
    rid = await _job(world)
    for bad in (0, 4, 181, -1):
        r = await client.post(
            f"/api/v1/requests/{rid}/en-route",
            json={"eta_minutes": bad},
            headers=world.tech.h(world.org),
        )
        assert r.status_code == 422
