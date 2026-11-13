"""Technician profiles, skills, availability, time off (SCHED-01, ORG-01, ROLE-05)."""

import uuid

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import AuditEvent, Role, TechnicianProfile
from tests.factories import (
    audit_actions,
    build_world,
    local_dt,
    make_skill,
    make_staff,
    make_user,
)


async def test_admin_creates_profiles_only_for_technician_members(client, world):
    org = world.org
    skill = await make_skill(org, "HVAC")
    new_user = await make_staff(org, "newtech@world.example.com", Role.TECHNICIAN)
    body = {"user_id": str(new_user), "phone": "+996 555 000 111", "skill_ids": [str(skill)]}

    r = await client.post("/api/v1/technicians", json=body, headers=world.admin.h(org))
    assert r.status_code == 201
    out = r.json()
    assert out["full_name"] and out["is_active"] and [s["name"] for s in out["skills"]] == ["HVAC"]
    assert (
        await client.post("/api/v1/technicians", json=body, headers=world.admin.h(org))
    ).status_code == 409

    for user in (world.customer_id, uuid.uuid4(), await make_user("outsider@example.com")):
        r = await client.post(
            "/api/v1/technicians", json={"user_id": str(user)}, headers=world.admin.h(org)
        )
        assert r.status_code == 400 and r.json()["error"]["code"] == "NOT_A_TECHNICIAN"
    foreign_skill = await make_skill(await build_world_org(client), "Welding")
    r = await client.post(
        "/api/v1/technicians",
        json={
            "user_id": str(await make_staff(org, "t3@world.example.com", Role.TECHNICIAN)),
            "skill_ids": [str(foreign_skill)],
        },
        headers=world.admin.h(org),
    )
    assert r.json()["error"]["code"] == "INVALID_SKILL"
    for session in (world.dispatcher, world.customer, world.tech):
        assert (
            await client.post("/api/v1/technicians", json=body, headers=session.h(org))
        ).status_code == 403
    assert "TECHNICIAN_CREATED" in await audit_actions(org)


async def build_world_org(client):
    from tests.factories import make_org

    return await make_org("Rival")


async def test_listing_filters_and_organization_isolation(client, world):
    skill = await make_skill(world.org, "Electrical")
    await client.put(
        f"/api/v1/technicians/{world.tech_profile}/skills",
        json={"skill_ids": [str(skill)]},
        headers=world.admin.h(world.org),
    )
    h = world.dispatcher.h(world.org)

    listing = (await client.get("/api/v1/technicians", headers=h)).json()
    assert listing["total"] == 2
    with_skill = (await client.get(f"/api/v1/technicians?skill_id={skill}", headers=h)).json()
    assert [t["id"] for t in with_skill["items"]] == [str(world.tech_profile)]
    assert (
        await client.get("/api/v1/technicians", headers=world.customer.h(world.org))
    ).status_code == 403
    assert (
        await client.get("/api/v1/technicians", headers=world.tech.h(world.org))
    ).status_code == 403

    rival = await build_world(client, "Rival")
    assert (await client.get("/api/v1/technicians", headers=rival.admin.h(rival.org))).json()[
        "total"
    ] == 2
    assert (
        await client.get(
            f"/api/v1/technicians/{world.tech_profile}", headers=rival.admin.h(rival.org)
        )
    ).status_code == 404
    assert (
        await client.put(
            f"/api/v1/technicians/{world.tech_profile}/skills",
            json={"skill_ids": []},
            headers=rival.admin.h(rival.org),
        )
    ).status_code == 404


async def test_skills_are_replaced_and_audited(client, world):
    s1, s2 = await make_skill(world.org, "HVAC"), await make_skill(world.org, "Plumbing")
    h = world.admin.h(world.org)
    r = await client.put(
        f"/api/v1/technicians/{world.tech_profile}/skills",
        json={"skill_ids": [str(s1), str(s2), str(s1)]},
        headers=h,
    )
    assert sorted(s["name"] for s in r.json()["skills"]) == ["HVAC", "Plumbing"]
    r = await client.put(
        f"/api/v1/technicians/{world.tech_profile}/skills", json={"skill_ids": [str(s2)]}, headers=h
    )
    assert [s["name"] for s in r.json()["skills"]] == ["Plumbing"]
    assert (
        await client.put(
            f"/api/v1/technicians/{world.tech_profile}/skills",
            json={"skill_ids": [str(uuid.uuid4())]},
            headers=h,
        )
    ).json()["error"]["code"] == "INVALID_SKILL"
    assert (
        await client.put(
            f"/api/v1/technicians/{world.tech_profile}/skills",
            json={"skill_ids": []},
            headers=world.dispatcher.h(world.org),
        )
    ).status_code == 403
    async with AsyncSessionLocal() as db:
        events = (
            (
                await db.execute(
                    select(AuditEvent)
                    .where(AuditEvent.action == "TECHNICIAN_SKILLS_UPDATED")
                    .order_by(AuditEvent.created_at)
                )
            )
            .scalars()
            .all()
        )
    assert (
        len(events) == 2
        and events[1].before is not None
        and events[1].before["skill_ids"] == sorted([str(s1), str(s2)])
    )


def week(*days, start="09:00:00", end="18:00:00"):
    return {"intervals": [{"weekday": d, "start_time": start, "end_time": end} for d in days]}


async def test_weekly_availability_replace_read_and_validation(client, world):
    h = world.dispatcher.h(world.org)
    url = f"/api/v1/technicians/{world.tech_profile}/availability"
    assert (await client.get(url, headers=h)).json() == {"intervals": []}
    assert (await client.put(url, json=week(0, 1, 2, 3, 4), headers=h)).status_code == 200
    got = (await client.get(url, headers=h)).json()["intervals"]
    assert [i["weekday"] for i in got] == [0, 1, 2, 3, 4] and got[0]["start_time"] == "09:00:00"
    assert (await client.put(url, json=week(0), headers=h)).status_code == 200
    assert len((await client.get(url, headers=h)).json()["intervals"]) == 1  # replaced, not merged

    split = {
        "intervals": [
            {"weekday": 0, "start_time": "09:00:00", "end_time": "12:00:00"},
            {"weekday": 0, "start_time": "13:00:00", "end_time": "17:00:00"},
        ]
    }
    assert (await client.put(url, json=split, headers=h)).status_code == 200
    for bad in (
        week(0, start="18:00:00", end="09:00:00"),
        week(0, start="09:00:00", end="09:00:00"),
        week(7),
        {
            "intervals": [
                {"weekday": 1, "start_time": "09:00:00", "end_time": "12:00:00"},
                {"weekday": 1, "start_time": "11:00:00", "end_time": "13:00:00"},
            ]
        },
    ):
        assert (await client.put(url, json=bad, headers=h)).status_code == 422
    assert (
        len((await client.get(url, headers=h)).json()["intervals"]) == 2
    )  # failed attempts changed nothing
    assert (
        await client.put(url, json=week(0), headers=world.customer.h(world.org))
    ).status_code == 403
    assert (await client.put(url, json=week(0), headers=world.tech.h(world.org))).status_code == 403
    assert "TECHNICIAN_AVAILABILITY_UPDATED" in await audit_actions(world.org)


async def test_time_off_validation_listing_and_removal(client, world):
    h = world.dispatcher.h(world.org)
    url = f"/api/v1/technicians/{world.tech_profile}/time-off"
    start, end = local_dt(0, 0), local_dt(2, 0)
    ok = await client.post(
        url,
        json={"start_at": start.isoformat(), "end_at": end.isoformat(), "reason": "Vacation"},
        headers=h,
    )
    assert ok.status_code == 201 and ok.json()["reason"] == "Vacation"
    for bad in (
        {"start_at": end.isoformat(), "end_at": start.isoformat()},
        {"start_at": start.isoformat(), "end_at": start.isoformat()},
        {"start_at": "2031-01-01T10:00:00", "end_at": "2031-01-02T10:00:00"},  # no timezone
    ):
        assert (await client.post(url, json=bad, headers=h)).status_code == 422
    listing = (await client.get(url, headers=h)).json()
    assert listing["total"] == 1
    tid = listing["items"][0]["id"]
    assert (
        await client.delete(f"{url}/{tid}", headers=world.customer.h(world.org))
    ).status_code == 403
    assert (await client.delete(f"{url}/{tid}", headers=h)).status_code == 204
    assert (await client.delete(f"{url}/{tid}", headers=h)).status_code == 404
    other = f"/api/v1/technicians/{world.tech2_profile}/time-off/{tid}"
    assert (await client.delete(other, headers=h)).status_code == 404
    assert {"TECHNICIAN_TIME_OFF_ADDED", "TECHNICIAN_TIME_OFF_REMOVED"} <= set(
        await audit_actions(world.org)
    )


async def test_deactivated_technician_keeps_history_and_gets_no_new_work(client, world):
    h = world.admin.h(world.org)
    r = await client.patch(
        f"/api/v1/technicians/{world.tech_profile}",
        json={"is_active": False, "phone": "123"},
        headers=h,
    )
    assert r.status_code == 200 and r.json()["is_active"] is False and r.json()["phone"] == "123"
    assert "TECHNICIAN_DEACTIVATED" in await audit_actions(world.org)
    assert (await client.get("/api/v1/technicians?is_active=false", headers=h)).json()["total"] == 1
    assert (await client.get("/api/v1/technicians?is_active=true", headers=h)).json()["total"] == 1
    async with AsyncSessionLocal() as db:
        assert (
            await db.execute(
                select(TechnicianProfile.id).where(TechnicianProfile.id == world.tech_profile)
            )
        ).scalar_one()  # not deleted
    assert (
        await client.patch(
            f"/api/v1/technicians/{world.tech_profile}",
            json={"is_active": False},
            headers=world.dispatcher.h(world.org),
        )
    ).status_code == 403
    # Reactivation works and is audited.
    r = await client.patch(
        f"/api/v1/technicians/{world.tech_profile}", json={"is_active": True}, headers=h
    )
    assert r.json()["is_active"] is True


async def test_technician_reads_only_own_profile_availability_and_time_off(client, world):
    staff = world.dispatcher.h(world.org)
    base = f"/api/v1/technicians/{world.tech_profile}"
    await client.put(f"{base}/availability", json=week(0, 2), headers=staff)
    start, end = local_dt(1, 0), local_dt(2, 0)
    await client.post(
        f"{base}/time-off",
        json={"start_at": start.isoformat(), "end_at": end.isoformat(), "reason": "Course"},
        headers=staff,
    )
    mine = world.tech.h(world.org)

    me = (await client.get("/api/v1/technicians/me", headers=mine)).json()
    assert me["id"] == str(world.tech_profile)
    av = (await client.get("/api/v1/technicians/me/availability", headers=mine)).json()
    assert [i["weekday"] for i in av["intervals"]] == [0, 2]
    off = (await client.get("/api/v1/technicians/me/time-off", headers=mine)).json()
    assert off["total"] == 1 and off["items"][0]["reason"] == "Course"

    # Not a technician: forbidden. Write access for technicians is unchanged.
    for who in (world.customer, world.dispatcher):
        r = await client.get("/api/v1/technicians/me/availability", headers=who.h(world.org))
        assert r.status_code == 403
    assert (await client.put(f"{base}/availability", json=week(0), headers=mine)).status_code == 403
