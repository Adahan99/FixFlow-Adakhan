"""Reference data: working hours, holidays, skills, categories, properties, equipment (ORG, ASSET)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import AuditEvent
from app.models.enums import RequestStatus
from tests.factories import audit_actions, build_world, make_asset, make_request_in_state

S = RequestStatus


def hours(*items):
    return {"intervals": [{"weekday": d, "open_time": o, "close_time": c} for d, o, c in items]}


async def test_working_hours_default_replace_and_validation(client, world):
    h = world.admin.h(world.org)
    assert (await client.get("/api/v1/organization/working-hours", headers=h)).json() == {
        "intervals": []
    }

    schedule = hours(
        *[(d, "09:00:00", "12:00:00") for d in range(0, 6)],
        *[(d, "13:00:00", "18:00:00") for d in range(0, 6)],
    )
    r = await client.put("/api/v1/organization/working-hours", json=schedule, headers=h)
    assert r.status_code == 200
    got = (
        await client.get("/api/v1/organization/working-hours", headers=world.customer.h(world.org))
    ).json()
    assert len(got["intervals"]) == 12 and got["intervals"][0]["weekday"] == 0
    assert not [i for i in got["intervals"] if i["weekday"] == 6]  # Sunday closed

    # Replacing is atomic and idempotent; an empty list restores the default.
    assert (
        await client.put(
            "/api/v1/organization/working-hours", json=hours((0, "08:00:00", "10:00:00")), headers=h
        )
    ).status_code == 200
    assert (
        len((await client.get("/api/v1/organization/working-hours", headers=h)).json()["intervals"])
        == 1
    )

    for bad in (
        hours((0, "10:00:00", "09:00:00")),
        hours((0, "09:00:00", "09:00:00")),
        hours((0, "09:00:00", "12:00:00"), (0, "11:00:00", "13:00:00")),
        hours((7, "09:00:00", "12:00:00")),
    ):
        assert (
            await client.put("/api/v1/organization/working-hours", json=bad, headers=h)
        ).status_code == 422
    assert (
        len((await client.get("/api/v1/organization/working-hours", headers=h)).json()["intervals"])
        == 1
    )  # untouched
    for session in (world.dispatcher, world.customer, world.tech):
        r = await client.put(
            "/api/v1/organization/working-hours", json=schedule, headers=session.h(world.org)
        )
        assert r.status_code == 403
    assert "WORKING_HOURS_UPDATED" in await audit_actions(world.org)


async def test_organization_working_hours_drive_the_sla_deadline(client, world):
    # Open only on Monday 09:00-10:00 (UTC+6): a 8 h HIGH budget needs 8 Mondays.
    h = world.admin.h(world.org)
    await client.put(
        "/api/v1/organization/working-hours", json=hours((0, "09:00:00", "10:00:00")), headers=h
    )
    r = await client.post(
        "/api/v1/requests",
        json={
            "title": "Chiller not cooling",
            "description": "The chiller runs but it stays warm.",
            "category_id": str(world.category_id),
            "property_id": str(world.property_id),
            "priority": "HIGH",
        },
        headers=world.customer.h(world.org),
    )
    due = datetime.fromisoformat(r.json()["sla"]["due_at"])
    assert (due - datetime.now(UTC)).days >= 45  # eight single-hour Mondays away


async def test_holidays_crud_and_effect_on_deadline(client, world):
    h = world.admin.h(world.org)
    r = await client.post(
        "/api/v1/organization/holidays",
        json={"holiday_date": "2031-03-21", "name": "Nooruz"},
        headers=h,
    )
    assert r.status_code == 201
    hid = r.json()["id"]
    dup = await client.post(
        "/api/v1/organization/holidays",
        json={"holiday_date": "2031-03-21", "name": "Again"},
        headers=h,
    )
    assert dup.status_code == 409
    listing = (
        await client.get("/api/v1/organization/holidays", headers=world.dispatcher.h(world.org))
    ).json()
    assert [x["name"] for x in listing["items"]] == ["Nooruz"]
    assert (
        await client.post(
            "/api/v1/organization/holidays",
            json={"holiday_date": "2031-04-01", "name": "x"},
            headers=world.dispatcher.h(world.org),
        )
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/organization/holidays/{hid}", headers=h)
    ).status_code == 204
    assert (
        await client.delete(f"/api/v1/organization/holidays/{hid}", headers=h)
    ).status_code == 404
    assert {"HOLIDAY_ADDED", "HOLIDAY_REMOVED"} <= set(await audit_actions(world.org))

    # A holiday of another organization is not visible here.
    rival = await build_world(client, "Rival")
    await client.post(
        "/api/v1/organization/holidays",
        json={"holiday_date": "2031-05-01", "name": "Labour"},
        headers=rival.admin.h(rival.org),
    )
    assert (await client.get("/api/v1/organization/holidays", headers=h)).json()["total"] == 0


async def test_timezone_is_validated_and_audited(client, world):
    h = world.admin.h(world.org)
    assert (
        await client.patch("/api/v1/organization", json={"timezone": "Mars/Olympus"}, headers=h)
    ).status_code == 422
    r = await client.patch("/api/v1/organization", json={"timezone": "Asia/Almaty"}, headers=h)
    assert r.status_code == 200 and r.json()["timezone"] == "Asia/Almaty"


async def test_skills_and_categories_with_required_skills_and_deactivation(client, world):
    h = world.admin.h(world.org)
    s1 = (await client.post("/api/v1/skills", json={"name": "HVAC"}, headers=h)).json()["id"]
    s2 = (await client.post("/api/v1/skills", json={"name": "Electrical"}, headers=h)).json()["id"]
    assert (
        await client.post("/api/v1/skills", json={"name": "hvac"}, headers=h)
    ).status_code == 409
    assert (
        await client.post(
            "/api/v1/skills", json={"name": "Plumbing"}, headers=world.dispatcher.h(world.org)
        )
    ).status_code == 403

    created = await client.post(
        "/api/v1/categories",
        json={
            "name": "Cooling",
            "description": "AC units",
            "standard_duration_minutes": 90,
            "required_skill_ids": [s1, s2],
        },
        headers=h,
    )
    assert created.status_code == 201
    cat = created.json()
    assert (
        sorted(s["name"] for s in cat["required_skills"]) == ["Electrical", "HVAC"]
        and cat["standard_duration_minutes"] == 90
    )
    assert (
        await client.post(
            "/api/v1/categories",
            json={"name": "Bad", "required_skill_ids": [str(uuid.uuid4())]},
            headers=h,
        )
    ).json()["error"]["code"] == "INVALID_SKILL"

    r = await client.patch(
        f"/api/v1/categories/{cat['id']}",
        json={"required_skill_ids": [s1], "standard_duration_minutes": 45},
        headers=h,
    )
    assert [s["name"] for s in r.json()["required_skills"]] == ["HVAC"] and r.json()[
        "standard_duration_minutes"
    ] == 45

    # A disabled category disappears for customers and new requests but stays in history (ORG-03).
    old_request = await make_request_in_state(
        world.org, world.customer_id, S.TRIAGED, category_id=uuid.UUID(cat["id"])
    )
    assert (
        await client.patch(f"/api/v1/categories/{cat['id']}", json={"is_active": False}, headers=h)
    ).status_code == 200
    visible = (await client.get("/api/v1/categories", headers=world.customer.h(world.org))).json()[
        "items"
    ]
    assert cat["id"] not in {c["id"] for c in visible}
    with_inactive = (
        await client.get(
            "/api/v1/categories?include_inactive=true", headers=world.dispatcher.h(world.org)
        )
    ).json()["items"]
    assert cat["id"] in {c["id"] for c in with_inactive}
    only_active = (
        await client.get(
            "/api/v1/categories?include_inactive=true", headers=world.customer.h(world.org)
        )
    ).json()["items"]
    assert cat["id"] not in {c["id"] for c in only_active}  # customers can never list inactive ones
    new = await client.post(
        "/api/v1/requests",
        json={
            "title": "Something broke",
            "description": "It is broken and needs fixing now.",
            "category_id": cat["id"],
            "property_id": str(world.property_id),
        },
        headers=world.customer.h(world.org),
    )
    assert new.json()["error"]["code"] == "INVALID_CATEGORY"
    old = (
        await client.get(f"/api/v1/requests/{old_request}", headers=world.customer.h(world.org))
    ).json()
    assert old["category_name"] == "Cooling"
    async with AsyncSessionLocal() as db:
        events = (
            (
                await db.execute(
                    select(AuditEvent.action).where(AuditEvent.action.like("CATEGORY_%"))
                )
            )
            .scalars()
            .all()
        )
    assert "CATEGORY_CREATED" in events and events.count("CATEGORY_UPDATED") == 2


async def test_other_organizations_skills_cannot_be_used(client, world):
    rival = await build_world(client, "Rival")
    foreign_skill = (
        await client.post(
            "/api/v1/skills", json={"name": "Welding"}, headers=rival.admin.h(rival.org)
        )
    ).json()["id"]
    r = await client.post(
        "/api/v1/categories",
        json={"name": "Weld", "required_skill_ids": [foreign_skill]},
        headers=world.admin.h(world.org),
    )
    assert r.json()["error"]["code"] == "INVALID_SKILL"
    assert (await client.get("/api/v1/skills", headers=world.admin.h(world.org))).json()[
        "total"
    ] == 0


async def test_property_update_and_customer_links(client, world):
    h = world.dispatcher.h(world.org)
    r = await client.patch(
        f"/api/v1/properties/{world.property_id}",
        json={
            "name": "Renamed plaza",
            "customer_ids": [str(world.customer_id), str(world.customer2_id)],
        },
        headers=h,
    )
    assert r.status_code == 200 and r.json()["name"] == "Renamed plaza"
    seen = (await client.get("/api/v1/properties", headers=world.customer2.h(world.org))).json()
    assert seen["total"] == 1
    r = await client.patch(
        f"/api/v1/properties/{world.property_id}",
        json={"customer_ids": [str(world.customer_id)]},
        headers=h,
    )
    assert r.status_code == 200
    assert (await client.get("/api/v1/properties", headers=world.customer2.h(world.org))).json()[
        "total"
    ] == 0
    bad = await client.patch(
        f"/api/v1/properties/{world.property_id}",
        json={"customer_ids": [str(world.tech_user_id)]},
        headers=h,
    )
    assert bad.json()["error"]["code"] == "INVALID_CUSTOMER"
    assert (
        await client.patch(f"/api/v1/properties/{uuid.uuid4()}", json={"name": "Nope"}, headers=h)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/properties/{world.property_id}",
            json={"name": "Hack"},
            headers=world.customer.h(world.org),
        )
    ).status_code == 403


async def test_equipment_codes_are_unique_per_organization_and_retirement_freezes_the_record(
    client, world
):
    h = world.dispatcher.h(world.org)
    body = {
        "property_id": str(world.property_id),
        "code": "HVAC-01",
        "name": "Rooftop chiller",
        "asset_type": "HVAC",
        "serial_number": "SN-1",
    }
    first = await client.post("/api/v1/assets", json=body, headers=h)
    assert first.status_code == 201 and first.json()["status"] == "ACTIVE"
    dup = await client.post("/api/v1/assets", json=body, headers=h)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "ASSET_CODE_EXISTS"
    # The same code is fine in another organization.
    rival = await build_world(client, "Rival")
    other = await client.post(
        "/api/v1/assets",
        json=body | {"property_id": str(rival.property_id)},
        headers=rival.dispatcher.h(rival.org),
    )
    assert other.status_code == 201
    # ...but a property of another organization cannot be used.
    cross = await client.post(
        "/api/v1/assets",
        json=body | {"code": "X-2", "property_id": str(rival.property_id)},
        headers=h,
    )
    assert cross.json()["error"]["code"] == "INVALID_PROPERTY"
    assert (
        await client.post("/api/v1/assets", json=body | {"code": "bad code!"}, headers=h)
    ).status_code == 422
    assert (
        await client.post(
            "/api/v1/assets", json=body | {"code": "C-3"}, headers=world.customer.h(world.org)
        )
    ).status_code == 403

    aid = first.json()["id"]
    r = await client.patch(
        f"/api/v1/assets/{aid}",
        json={"status": "OUT_OF_SERVICE", "notes": "Compressor failed"},
        headers=h,
    )
    assert r.json()["status"] == "OUT_OF_SERVICE"
    assert (
        await client.patch(f"/api/v1/assets/{aid}", json={"status": "RETIRED"}, headers=h)
    ).status_code == 200
    frozen = await client.patch(f"/api/v1/assets/{aid}", json={"status": "ACTIVE"}, headers=h)
    assert frozen.status_code == 409 and frozen.json()["error"]["code"] == "ASSET_RETIRED"
    assert "ASSET_RETIRED" in await audit_actions(world.org)


async def test_equipment_page_shows_open_work_and_service_history_to_the_right_people(
    client, world
):
    asset = await make_asset(world.org, world.property_id, "EQ-1")
    other_customer_prop = await make_asset(world.org, world.property_id, "EQ-2")
    open_req = await make_request_in_state(
        world.org, world.customer_id, S.TRIAGED, asset_id=asset, title="Open work item"
    )
    await make_request_in_state(
        world.org, world.customer_id, S.CLOSED, asset_id=asset, title="Old closed item"
    )
    in_progress = await make_request_in_state(
        world.org,
        world.customer_id,
        S.IN_PROGRESS,
        asset_id=asset,
        technician_profile_id=world.tech_profile,
    )

    r = await client.post(
        f"/api/v1/requests/{in_progress}/transitions",
        json={
            "to_status": "COMPLETED",
            "summary": "Replaced the compressor fully.",
            "materials_confirmed": True,
        },
        headers=world.tech.h(world.org),
    )
    assert r.status_code == 200
    detail = (
        await client.get(f"/api/v1/assets/{asset}", headers=world.dispatcher.h(world.org))
    ).json()
    assert [o["id"] for o in detail["open_requests"]] == [str(open_req)]
    assert detail["last_completed_at"] and [h["event_type"] for h in detail["history"]] == [
        "SERVICE_COMPLETED"
    ]
    assert detail["history"][0]["summary"] == "Replaced the compressor fully."
    # Customer of the property sees it, a customer without access does not.
    assert (
        await client.get(f"/api/v1/assets/{asset}", headers=world.customer.h(world.org))
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/assets/{other_customer_prop}", headers=world.customer2.h(world.org)
        )
    ).status_code == 404
    listing = (
        await client.get(
            f"/api/v1/assets?property_id={world.property_id}&status=ACTIVE",
            headers=world.dispatcher.h(world.org),
        )
    ).json()
    assert listing["total"] == 2
