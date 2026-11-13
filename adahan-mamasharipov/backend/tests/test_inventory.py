"""Inventory: restock ledger, atomic usage, races on the last units, idempotent retries (INV, E2E-06)."""

import asyncio
import uuid

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models import InventoryAdjustment, InventoryItem, MaterialUsage
from app.models.enums import RequestStatus
from tests.factories import build_world, login, make_request_in_state, make_technician

S = RequestStatus


async def _item(client, world, quantity=5, threshold=2, price=12_345, code=None):
    r = await client.post(
        "/api/v1/inventory",
        json={
            "code": code or f"P-{uuid.uuid4().hex[:6]}",
            "name": "Copper fitting",
            "unit": "pcs",
            "quantity": quantity,
            "reorder_threshold": threshold,
            "unit_price_tyiyn": price,
        },
        headers=world.admin.h(world.org),
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _task(world, status=S.IN_PROGRESS, profile=None):
    return await make_request_in_state(
        world.org, world.customer_id, status, technician_profile_id=profile or world.tech_profile
    )


async def _use(client, session, org, request_id, item_id, quantity, command=None):
    return await client.post(
        f"/api/v1/requests/{request_id}/materials",
        json={
            "client_command_id": str(command or uuid.uuid4()),
            "inventory_item_id": item_id,
            "quantity": quantity,
        },
        headers=session.h(org),
    )


async def _stock(item_id) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.execute(select(InventoryItem.quantity).where(InventoryItem.id == item_id))
        ).scalar_one()


async def _usages(item_id) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.execute(select(func.count()).where(MaterialUsage.inventory_item_id == item_id))
        ).scalar_one()


async def test_admin_manages_items_and_codes_are_unique(client, world):
    item = await _item(client, world, code="PIPE-1")
    assert item["quantity"] == 5 and item["unit_price_tyiyn"] == 12_345
    dup = await client.post(
        "/api/v1/inventory",
        json={"code": "PIPE-1", "name": "Again", "unit_price_tyiyn": 1},
        headers=world.admin.h(world.org),
    )
    assert dup.status_code == 409
    for session in (world.dispatcher, world.tech, world.customer):
        r = await client.post(
            "/api/v1/inventory",
            json={"code": "X", "name": "X", "unit_price_tyiyn": 1},
            headers=session.h(world.org),
        )
        assert r.status_code == 403
    assert (
        await client.get("/api/v1/inventory", headers=world.customer.h(world.org))
    ).status_code == 403
    listed = await client.get("/api/v1/inventory", headers=world.tech.h(world.org))
    assert listed.status_code == 200 and listed.json()["total"] == 1

    # Quantity cannot be edited directly, only through the ledger (INV-02).
    patched = await client.patch(
        f"/api/v1/inventory/{item['id']}",
        json={"quantity": 999, "unit_price_tyiyn": 20_000},
        headers=world.admin.h(world.org),
    )
    assert patched.status_code == 200
    assert patched.json()["quantity"] == 5 and patched.json()["unit_price_tyiyn"] == 20_000


async def test_restock_is_logged_with_reason_author_and_time(client, world):
    item = await _item(client, world, quantity=3)
    r = await client.post(
        f"/api/v1/inventory/{item['id']}/restock",
        json={"quantity": 7, "reason": "Supplier delivery #42"},
        headers=world.admin.h(world.org),
    )
    assert r.status_code == 200 and r.json()["quantity"] == 10
    bad = await client.post(
        f"/api/v1/inventory/{item['id']}/restock",
        json={"quantity": -1, "reason": "x"},
        headers=world.admin.h(world.org),
    )
    assert bad.status_code == 422
    ledger = await client.get(
        f"/api/v1/inventory/{item['id']}/adjustments", headers=world.admin.h(world.org)
    )
    entries = ledger.json()["items"]
    assert [(e["delta"], e["quantity_after"], e["reason"]) for e in entries] == [
        (7, 10, "Supplier delivery #42"),
        (3, 3, "Opening balance"),
    ]
    assert all(e["actor_id"] == world.admin.user_id and e["created_at"] for e in entries)


async def test_low_stock_lists_items_at_or_below_threshold(client, world):
    at = await _item(client, world, quantity=2, threshold=2)
    above = await _item(client, world, quantity=3, threshold=2)
    r = await client.get("/api/v1/inventory/low-stock", headers=world.dispatcher.h(world.org))
    ids = [i["id"] for i in r.json()["items"]]
    assert at["id"] in ids and above["id"] not in ids
    assert all(i["is_low_stock"] for i in r.json()["items"])
    flagged = await client.get("/api/v1/inventory?low_stock=true", headers=world.admin.h(world.org))
    assert [i["id"] for i in flagged.json()["items"]] == [at["id"]]


async def test_usage_decrements_stock_and_snapshots_price(client, world):
    item = await _item(client, world, quantity=5, price=1_000)
    task = await _task(world)
    r = await _use(client, world.tech, world.org, task, item["id"], 2)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["unit_price_snapshot_tyiyn"] == 1_000 and body["total_tyiyn"] == 2_000
    assert await _stock(item["id"]) == 3

    # A later price change does not alter the recorded usage (INV-05).
    await client.patch(
        f"/api/v1/inventory/{item['id']}",
        json={"unit_price_tyiyn": 5_000},
        headers=world.admin.h(world.org),
    )
    listed = await client.get(
        f"/api/v1/requests/{task}/materials", headers=world.customer.h(world.org)
    )
    assert [m["unit_price_snapshot_tyiyn"] for m in listed.json()] == [1_000]


async def test_insufficient_stock_changes_nothing(client, world):
    item = await _item(client, world, quantity=1)
    task = await _task(world)
    r = await _use(client, world.tech, world.org, task, item["id"], 2)
    assert r.status_code == 409 and r.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert await _stock(item["id"]) == 1 and await _usages(item["id"]) == 0


async def test_usage_rules_state_assignment_and_role(client, world):
    item = await _item(client, world, quantity=10)
    for status in (S.ACCEPTED, S.BLOCKED, S.COMPLETED):
        r = await _use(client, world.tech, world.org, await _task(world, status), item["id"], 1)
        assert r.status_code == 409, status
    task = await _task(world)
    assert (await _use(client, world.tech2, world.org, task, item["id"], 1)).status_code == 404
    assert (await _use(client, world.dispatcher, world.org, task, item["id"], 1)).status_code == 403
    assert (await _use(client, world.tech, world.org, task, item["id"], 0)).status_code == 422
    assert await _stock(item["id"]) == 10


async def test_retry_with_same_command_does_not_decrement_twice(client, world):
    item = await _item(client, world, quantity=5)
    task = await _task(world)
    command = uuid.uuid4()
    first = await _use(client, world.tech, world.org, task, item["id"], 2, command)
    again = await _use(client, world.tech, world.org, task, item["id"], 2, command)
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["id"] == again.json()["id"]
    assert await _stock(item["id"]) == 3 and await _usages(item["id"]) == 1

    different = await _use(client, world.tech, world.org, task, item["id"], 3, command)
    assert different.status_code == 409
    assert different.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert await _stock(item["id"]) == 3


async def test_concurrent_duplicate_deliveries_apply_once(client, world):
    item = await _item(client, world, quantity=5)
    task = await _task(world)
    command = uuid.uuid4()
    results = await asyncio.gather(
        *[_use(client, world.tech, world.org, task, item["id"], 2, command) for _ in range(6)]
    )
    assert sorted(r.status_code for r in results) == [200] * 5 + [201]
    assert len({r.json()["id"] for r in results}) == 1
    assert await _stock(item["id"]) == 3 and await _usages(item["id"]) == 1


async def test_race_for_the_last_units_never_goes_negative_e2e_06(client, world):
    """Two technicians on two tasks try to take 3 of the last 4 units at the same time."""
    tech3_user, tech3_profile = await make_technician(world.org, "tech3@world.example.com")
    tech3 = await login(client, "tech3@world.example.com")
    for _ in range(5):
        item = await _item(client, world, quantity=4)
        a = await _task(world)
        b = await _task(world, profile=tech3_profile)
        r1, r2 = await asyncio.gather(
            _use(client, world.tech, world.org, a, item["id"], 3),
            _use(client, tech3, world.org, b, item["id"], 3),
        )
        assert sorted([r1.status_code, r2.status_code]) == [201, 409]
        loser = r1 if r1.status_code == 409 else r2
        assert loser.json()["error"]["code"] == "INSUFFICIENT_STOCK"
        assert await _stock(item["id"]) == 1 and await _usages(item["id"]) == 1


async def test_many_concurrent_single_units_take_exactly_the_stock(client, world):
    item = await _item(client, world, quantity=3)
    task = await _task(world)
    results = await asyncio.gather(
        *[_use(client, world.tech, world.org, task, item["id"], 1) for _ in range(8)]
    )
    assert sorted(r.status_code for r in results) == [201] * 3 + [409] * 5
    assert await _stock(item["id"]) == 0 and await _usages(item["id"]) == 3


async def test_other_organization_items_are_invisible(client, world):
    other = await build_world(client, "Elsewhere")
    foreign = await _item(client, other, quantity=5)
    task = await _task(world)
    assert (
        await client.get(f"/api/v1/inventory/{foreign['id']}", headers=world.admin.h(world.org))
    ).status_code == 404
    r = await _use(client, world.tech, world.org, task, foreign["id"], 1)
    assert r.status_code == 404
    assert await _stock(foreign["id"]) == 5
    async with AsyncSessionLocal() as db:
        assert (
            await db.execute(select(func.count()).select_from(InventoryAdjustment))
        ).scalar_one() == 1
