"""Reusable idempotency mechanism (API-03, API-04)."""

import asyncio
import uuid

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models import AuditEvent, IdempotencyKey, Property, Role
from tests.factories import login, make_member, make_org, make_staff, make_user

PAYLOAD = {"name": "Warehouse 7", "address": "Industrial Road 7"}


async def _count(model) -> int:
    async with AsyncSessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def _setup(client):
    org = await make_org()
    await make_staff(org, "boss@example.com", Role.ORG_ADMIN)
    return org, await login(client, "boss@example.com")


async def test_same_key_and_payload_replays_the_original_result(client):
    org, s = await _setup(client)
    h = s.h(org) | {"Idempotency-Key": "create-warehouse-7"}

    first = await client.post("/api/v1/properties", json=PAYLOAD, headers=h)
    second = await client.post("/api/v1/properties", json=PAYLOAD, headers=h)

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert "idempotent-replayed" not in first.headers
    assert second.headers["Idempotent-Replayed"] == "true"
    assert await _count(Property) == 1
    async with AsyncSessionLocal() as db:
        creates = (
            await db.execute(select(func.count()).where(AuditEvent.action == "PROPERTY_CREATED"))
        ).scalar_one()
        stored = (await db.execute(select(IdempotencyKey))).scalar_one()
    assert creates == 1  # the effect (and its audit event) happened once
    assert stored.response_status == 201 and stored.response_body == first.json()


async def test_same_key_with_different_payload_is_a_conflict(client):
    org, s = await _setup(client)
    h = s.h(org) | {"Idempotency-Key": "k-1"}
    assert (await client.post("/api/v1/properties", json=PAYLOAD, headers=h)).status_code == 201

    r = await client.post(
        "/api/v1/properties", json=PAYLOAD | {"address": "Elsewhere 99"}, headers=h
    )

    assert r.status_code == 409
    assert r.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert await _count(Property) == 1


async def test_without_a_key_every_call_executes(client):
    org, s = await _setup(client)
    await client.post("/api/v1/properties", json=PAYLOAD, headers=s.h(org))
    await client.post("/api/v1/properties", json=PAYLOAD, headers=s.h(org))
    assert await _count(Property) == 2
    assert await _count(IdempotencyKey) == 0


async def test_keys_are_scoped_per_actor_and_organization(client):
    org, boss = await _setup(client)
    await make_staff(org, "disp@example.com", Role.DISPATCHER)
    disp = await login(client, "disp@example.com")
    other_org = await make_org("Other")
    uid = await make_user("multi@example.com")
    await make_member(org, uid, Role.DISPATCHER)
    await make_member(other_org, uid, Role.ORG_ADMIN)
    multi = await login(client, "multi@example.com")
    key = {"Idempotency-Key": "shared-key"}

    a = await client.post("/api/v1/properties", json=PAYLOAD, headers=boss.h(org) | key)
    b = await client.post("/api/v1/properties", json=PAYLOAD, headers=disp.h(org) | key)
    c = await client.post("/api/v1/properties", json=PAYLOAD, headers=multi.h(other_org) | key)

    assert {a.status_code, b.status_code, c.status_code} == {201}
    assert len({a.json()["id"], b.json()["id"], c.json()["id"]}) == 3
    assert await _count(Property) == 3


async def test_concurrent_requests_with_one_key_execute_exactly_once(client):
    org, s = await _setup(client)
    h = s.h(org) | {"Idempotency-Key": "race-key"}

    results = await asyncio.gather(
        *[client.post("/api/v1/properties", json=PAYLOAD, headers=h) for _ in range(8)]
    )

    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1
    assert await _count(Property) == 1
    assert sum(1 for r in results if "idempotent-replayed" not in r.headers) == 1


async def test_a_failed_command_does_not_consume_the_key(client):
    org, s = await _setup(client)
    h = s.h(org) | {"Idempotency-Key": "retry-me"}
    bad = await client.post(
        "/api/v1/properties", json=PAYLOAD | {"customer_ids": [str(uuid.uuid4())]}, headers=h
    )
    assert bad.status_code == 400
    assert await _count(IdempotencyKey) == 0  # rolled back together with the failed command

    good = await client.post("/api/v1/properties", json=PAYLOAD, headers=h)
    assert good.status_code == 201
    assert await _count(Property) == 1


async def test_invalid_key_is_rejected(client):
    org, s = await _setup(client)
    r = await client.post(
        "/api/v1/properties", json=PAYLOAD, headers=s.h(org) | {"Idempotency-Key": "x" * 129}
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_IDEMPOTENCY_KEY"
