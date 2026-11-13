"""Assignments (SCHED-01..06, LIFE-02/03, E2E-02): rules, DB-enforced overlap, atomicity, races."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from app.core.database import AsyncSessionLocal
from app.models import (
    Assignment,
    AuditEvent,
    Notification,
    OrganizationMembership,
    RequestStatusHistory,
    ServiceRequest,
)
from app.models.enums import AssignmentStatus, NotificationType, RequestStatus, Role
from tests.factories import (
    add_time_off,
    build_sched,
    give_skill,
    local_dt,
    login,
    make_user,
    set_weekly,
    triaged_request,
)

S = RequestStatus


async def assign(
    client, sched, request_id, tech=None, start=None, end=None, key=None, session=None
):
    start = start or local_dt(0, 10)
    headers = (session or sched.dispatcher).h(sched.org) | ({"Idempotency-Key": key} if key else {})
    return await client.post(
        "/api/v1/assignments",
        json={
            "service_request_id": str(request_id),
            "technician_profile_id": str(tech or sched.tech_profile),
            "start_at": start.isoformat(),
            "end_at": (end or start + timedelta(hours=1)).isoformat(),
        },
        headers=headers,
    )


async def request_status(rid) -> RequestStatus:
    async with AsyncSessionLocal() as db:
        return (
            await db.execute(select(ServiceRequest.status).where(ServiceRequest.id == rid))
        ).scalar_one()


async def n(model, **filters) -> int:
    async with AsyncSessionLocal() as db:
        stmt = select(func.count()).select_from(model)
        for k, v in filters.items():
            stmt = stmt.where(getattr(model, k) == v)
        return (await db.execute(stmt)).scalar_one()


async def code(r) -> str:
    return r.json()["error"]["code"]


# --------------------------------------------------------------------------- happy path -----
async def test_assignment_schedules_the_request_notifies_the_technician_and_audits(client, sched):
    rid = await triaged_request(sched)
    start = local_dt(0, 10)
    r = await assign(client, sched, rid, start=start)

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "SCHEDULED" and body["timezone"] == "Asia/Bishkek"
    assert datetime.fromisoformat(body["start_at"]) == start
    assert body["technician_name"] and body["technician_profile_id"] == str(sched.tech_profile)
    assert await request_status(rid) == S.SCHEDULED

    async with AsyncSessionLocal() as db:
        notif = (await db.execute(select(Notification))).scalar_one()
        assert (notif.recipient_id, notif.type) == (sched.tech_user_id, NotificationType.ASSIGNMENT)
        assert notif.organization_id == sched.org and notif.service_request_id == rid
        actions = set((await db.execute(select(AuditEvent.action))).scalars())
        hist = (await db.execute(select(RequestStatusHistory))).scalar_one()
    assert {"ASSIGNMENT_CREATED", "REQUEST_TRANSITION"} <= actions
    assert (hist.from_status, hist.to_status) == (S.TRIAGED, S.SCHEDULED)

    # The technician sees exactly this task and can accept it.
    listing = (await client.get("/api/v1/requests", headers=sched.tech.h(sched.org))).json()
    assert [i["id"] for i in listing["items"]] == [str(rid)]
    accepted = await client.post(
        f"/api/v1/requests/{rid}/transitions",
        json={"to_status": "ACCEPTED"},
        headers=sched.tech.h(sched.org),
    )
    assert accepted.status_code == 200


async def test_adjacent_visits_are_allowed_and_overlapping_ones_are_refused_by_the_database(
    client, sched
):
    r1, r2, r3, r4 = [await triaged_request(sched) for _ in range(4)]
    assert (
        await assign(client, sched, r1, start=local_dt(0, 11), end=local_dt(0, 12))
    ).status_code == 201
    assert (
        await assign(client, sched, r2, start=local_dt(0, 12), end=local_dt(0, 13))
    ).status_code == 201  # touching
    assert (
        await assign(client, sched, r4, start=local_dt(0, 10), end=local_dt(0, 11))
    ).status_code == 201  # touching

    for start, end in [
        (local_dt(0, 11, 30), local_dt(0, 12, 30)),  # overlaps both neighbours
        (local_dt(0, 11), local_dt(0, 12)),  # identical
        (local_dt(0, 10, 30), local_dt(0, 13, 30)),  # swallows them
        (local_dt(0, 11, 15), local_dt(0, 11, 45)),  # contained
    ]:
        r = await assign(client, sched, r3, start=start, end=end)
        assert r.status_code == 409 and await code(r) == "SCHEDULE_CONFLICT", (start, end)

    # The failed attempts left no trace: the request is still TRIAGED, nothing was notified twice.
    assert await request_status(r3) == S.TRIAGED
    assert await n(Assignment, service_request_id=r3) == 0
    assert await n(Notification) == 3
    assert await n(RequestStatusHistory, service_request_id=r3) == 0
    # Another technician is free at the same time.
    assert (
        await assign(
            client, sched, r3, tech=sched.tech2_profile, start=local_dt(0, 11), end=local_dt(0, 12)
        )
    ).status_code == 201


async def test_two_concurrent_overlapping_assignments_yield_exactly_one_success(client, sched):
    """E2E-02: separate connections race for the same technician slot."""
    for round_no in range(4):
        r1, r2 = await triaged_request(sched), await triaged_request(sched)
        day = round_no  # a fresh day each round
        a, b = await asyncio.gather(
            assign(client, sched, r1, start=local_dt(day, 14), end=local_dt(day, 15)),
            assign(client, sched, r2, start=local_dt(day, 14, 30), end=local_dt(day, 15, 30)),
        )
        assert sorted([a.status_code, b.status_code]) == [201, 409], (a.text, b.text)
        loser = a if a.status_code == 409 else b
        assert await code(loser) == "SCHEDULE_CONFLICT"
        winner_req, loser_req = (r1, r2) if a.status_code == 201 else (r2, r1)
        assert await request_status(winner_req) == S.SCHEDULED
        assert await request_status(loser_req) == S.TRIAGED  # atomic: no half-applied assignment
        assert await n(Assignment, service_request_id=loser_req) == 0

    # Many racers on one slot: still exactly one winner.
    reqs = [await triaged_request(sched) for _ in range(8)]
    results = await asyncio.gather(
        *[assign(client, sched, r, start=local_dt(4, 9), end=local_dt(4, 10)) for r in reqs]
    )
    assert sorted(r.status_code for r in results) == [201] + [409] * 7


async def test_non_overlapping_concurrent_assignments_all_succeed(client, sched):
    reqs = [await triaged_request(sched) for _ in range(5)]
    results = await asyncio.gather(
        *[
            assign(client, sched, r, start=local_dt(1, 9 + i), end=local_dt(1, 10 + i))
            for i, r in enumerate(reqs)
        ]
    )
    assert [r.status_code for r in results] == [201] * 5


async def test_one_request_cannot_get_two_concurrent_assignments(client, sched):
    rid = await triaged_request(sched)
    a, b = await asyncio.gather(
        assign(
            client, sched, rid, tech=sched.tech_profile, start=local_dt(2, 9), end=local_dt(2, 10)
        ),
        assign(
            client, sched, rid, tech=sched.tech2_profile, start=local_dt(2, 9), end=local_dt(2, 10)
        ),
    )
    assert sorted([a.status_code, b.status_code]) == [201, 409]
    loser = a if a.status_code == 409 else b
    assert await code(loser) == "INVALID_TRANSITION"
    assert await n(Assignment, service_request_id=rid) == 1


# ------------------------------------------------------------------------------ rules -------
async def test_time_window_rules(client, sched):
    rid = await triaged_request(sched)
    start = local_dt(0, 10)
    past = datetime.now(UTC) - timedelta(hours=2)
    cases = [
        (start, start, "INVALID_TIME_WINDOW"),
        (start, start - timedelta(hours=1), "INVALID_TIME_WINDOW"),
        (start, start + timedelta(minutes=29), "VISIT_TOO_SHORT"),
        (past, past + timedelta(hours=1), "VISIT_IN_THE_PAST"),
    ]
    for s, e, expected in cases:
        r = await assign(client, sched, rid, start=s, end=e)
        assert r.status_code == 400 and await code(r) == expected, expected
    assert (
        await assign(client, sched, rid, start=start, end=start + timedelta(minutes=30))
    ).status_code == 201  # exactly 30 min
    # A naive timestamp is rejected outright (DATA-03).
    r = await client.post(
        "/api/v1/assignments",
        json={
            "service_request_id": str(await triaged_request(sched)),
            "technician_profile_id": str(sched.tech_profile),
            "start_at": "2031-01-05T10:00:00",
            "end_at": "2031-01-05T11:00:00",
        },
        headers=sched.dispatcher.h(sched.org),
    )
    assert r.status_code == 422


async def test_technician_must_have_all_required_skills(client, sched):
    from tests.factories import link_category_skill, make_skill

    electrical = await make_skill(sched.org, "Electrical")
    await link_category_skill(
        sched.org, sched.category_id, electrical
    )  # category now needs HVAC + Electrical
    rid = await triaged_request(sched)
    r = await assign(client, sched, rid)
    assert r.status_code == 400 and await code(r) == "MISSING_SKILLS"
    assert r.json()["error"]["details"]["missing_skills"] == ["Electrical"]
    await give_skill(sched.org, sched.tech_profile, electrical)
    assert (await assign(client, sched, rid)).status_code == 201
    assert await n(Assignment) == 1


async def test_visit_must_fit_inside_the_weekly_availability(client, sched):
    rid = await triaged_request(sched)
    outside = [
        (local_dt(0, 8, 30), local_dt(0, 9, 30)),  # starts before opening
        (local_dt(0, 17, 30), local_dt(0, 18, 30)),  # ends after closing
        (local_dt(5, 10), local_dt(5, 11)),  # Saturday: not a working day
        (local_dt(0, 18), local_dt(0, 19)),  # entirely after hours
        (local_dt(0, 17), local_dt(1, 10)),  # spans midnight
    ]
    for s, e in outside:
        r = await assign(client, sched, rid, start=s, end=e)
        assert r.status_code == 400 and await code(r) == "OUTSIDE_AVAILABILITY", (s, e)
    assert await request_status(rid) == S.TRIAGED
    for s, e in [
        (local_dt(0, 9), local_dt(0, 10)),
    ]:  # touches the opening exactly
        assert (await assign(client, sched, rid, start=s, end=e)).status_code == 201


async def test_split_day_availability_does_not_allow_visits_across_the_gap(client, sched):
    from app.core.database import AsyncSessionLocal as Db
    from app.models import TechnicianAvailability

    async with Db() as db:  # replace Monday with 09-12 and 14-18
        from sqlalchemy import delete

        await db.execute(
            delete(TechnicianAvailability).where(
                TechnicianAvailability.technician_profile_id == sched.tech_profile
            )
        )
        await db.commit()
    await set_weekly(sched.org, sched.tech_profile, days=[0], start=(9, 0), end=(12, 0))
    await set_weekly(sched.org, sched.tech_profile, days=[0], start=(14, 0), end=(18, 0))
    rid = await triaged_request(sched)
    r = await assign(client, sched, rid, start=local_dt(0, 11), end=local_dt(0, 15))
    assert await code(r) == "OUTSIDE_AVAILABILITY"
    assert (
        await assign(client, sched, rid, start=local_dt(0, 14), end=local_dt(0, 16))
    ).status_code == 201


async def test_time_off_blocks_overlapping_visits_only(client, sched):
    await add_time_off(sched.org, sched.tech_profile, local_dt(0, 12), local_dt(0, 14))
    rid = await triaged_request(sched)
    for s, e in [
        (local_dt(0, 11), local_dt(0, 12, 30)),
        (local_dt(0, 12, 30), local_dt(0, 13)),
        (local_dt(0, 13, 30), local_dt(0, 15)),
    ]:
        r = await assign(client, sched, rid, start=s, end=e)
        assert r.status_code == 400 and await code(r) == "TECHNICIAN_ON_TIME_OFF", (s, e)
    assert (
        await assign(client, sched, rid, start=local_dt(0, 10), end=local_dt(0, 12))
    ).status_code == 201  # ends when it starts
    rid2 = await triaged_request(sched)
    assert (
        await assign(client, sched, rid2, start=local_dt(0, 14), end=local_dt(0, 15))
    ).status_code == 201


async def test_inactive_foreign_and_unknown_technicians_are_refused(client, sched):

    from app.models import TechnicianProfile

    rid = await triaged_request(sched)
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(TechnicianProfile)
            .where(TechnicianProfile.id == sched.tech2_profile)
            .values(is_active=False)
        )
        await db.commit()
    r = await assign(client, sched, rid, tech=sched.tech2_profile)
    assert r.status_code == 400 and await code(r) == "TECHNICIAN_INACTIVE"  # ROLE-05

    other = await build_sched(client, "Other")
    r = await assign(
        client, sched, rid, tech=other.tech_profile
    )  # a technician of another organization
    assert await code(r) == "INVALID_TECHNICIAN"
    assert await code(await assign(client, sched, rid, tech=uuid.uuid4())) == "INVALID_TECHNICIAN"

    # A technician whose membership was deactivated cannot receive new work either.
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(OrganizationMembership)
            .where(
                OrganizationMembership.organization_id == sched.org,
                OrganizationMembership.user_id == sched.tech_user_id,
            )
            .values(is_active=False)
        )
        await db.commit()
    assert await code(await assign(client, sched, rid)) == "INVALID_TECHNICIAN"
    assert await request_status(rid) == S.TRIAGED and await n(Assignment) == 0


async def test_request_must_be_triaged_and_belong_to_the_organization(client, sched):
    for status in (S.SUBMITTED, S.SCHEDULED, S.ACCEPTED, S.CLOSED, S.CANCELED):
        rid = await triaged_request(sched)
        async with AsyncSessionLocal() as db:
            await db.execute(
                update(ServiceRequest).where(ServiceRequest.id == rid).values(status=status)
            )
            await db.commit()
        r = await assign(client, sched, rid)
        assert r.status_code == 409 and await code(r) == "INVALID_TRANSITION", status
    other = await build_sched(client, "Foreign")
    foreign = await triaged_request(other)
    assert (await assign(client, sched, foreign)).status_code == 404
    assert (await assign(client, sched, uuid.uuid4())).status_code == 404
    assert await n(Assignment) == 0


async def test_only_dispatchers_and_admins_can_assign(client, sched):
    rid = await triaged_request(sched)
    for session in (sched.customer, sched.tech):
        assert (await assign(client, sched, rid, session=session)).status_code == 403
    assert (await assign(client, sched, rid, session=sched.admin)).status_code == 201


# -------------------------------------------------------------------------- idempotency -----
async def test_assignment_is_idempotent_by_key_and_payload(client, sched):
    rid = await triaged_request(sched)
    first = await assign(client, sched, rid, key="assign-1")
    again = await assign(client, sched, rid, key="assign-1")
    assert first.status_code == again.status_code == 201
    assert first.json() == again.json() and again.headers["Idempotent-Replayed"] == "true"
    assert await n(Assignment) == 1 and await n(Notification) == 1  # the effect happened once

    different = await assign(client, sched, rid, key="assign-1", start=local_dt(1, 10))
    assert different.status_code == 409 and await code(different) == "IDEMPOTENCY_KEY_REUSED"
    assert await n(Assignment) == 1


async def test_a_failed_assignment_does_not_burn_the_idempotency_key(client, sched):
    r1, r2 = await triaged_request(sched), await triaged_request(sched)
    await assign(client, sched, r1, start=local_dt(0, 10), end=local_dt(0, 11))
    clash = await assign(
        client, sched, r2, start=local_dt(0, 10), end=local_dt(0, 11), key="retry-7"
    )
    assert clash.status_code == 409
    fixed = await assign(
        client, sched, r2, start=local_dt(0, 11), end=local_dt(0, 12), key="retry-7"
    )
    assert fixed.status_code == 201


async def test_concurrent_retries_with_one_key_create_one_assignment(client, sched):
    rid = await triaged_request(sched)
    results = await asyncio.gather(*[assign(client, sched, rid, key="same-key") for _ in range(6)])
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1
    assert await n(Assignment) == 1 and await n(Notification) == 1


# ------------------------------------------------------- decline / unassign / reassign ------
async def test_declining_keeps_history_frees_the_slot_notifies_staff_and_allows_reassignment(
    client, sched
):
    rid = await triaged_request(sched)
    start, end = local_dt(0, 10), local_dt(0, 11)
    first = (await assign(client, sched, rid, start=start, end=end)).json()
    r = await client.post(
        f"/api/v1/requests/{rid}/transitions",
        json={"to_status": "TRIAGED", "reason": "Van broke down"},
        headers=sched.tech.h(sched.org),
    )
    assert r.status_code == 200 and r.json()["request"] is None
    assert await request_status(rid) == S.TRIAGED

    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(select(Assignment).where(Assignment.id == uuid.UUID(first["id"])))
        ).scalar_one()
        assert (
            row.status == AssignmentStatus.DECLINED and row.reason == "Van broke down"
        )  # kept, not deleted
        staff_notes = (
            (
                await db.execute(
                    select(Notification).where(
                        Notification.type == NotificationType.TECHNICIAN_DECLINED
                    )
                )
            )
            .scalars()
            .all()
        )
    assert {x.recipient_id for x in staff_notes} and sched.tech_user_id not in {
        x.recipient_id for x in staff_notes
    }

    # The same time slot is free again: another request takes it, and this one is re-assigned.
    other = await triaged_request(sched)
    assert (await assign(client, sched, other, start=start, end=end)).status_code == 201
    second = await assign(client, sched, rid, tech=sched.tech2_profile, start=start, end=end)
    assert second.status_code == 201 and second.json()["id"] != first["id"]
    detail = (
        await client.get(f"/api/v1/requests/{rid}", headers=sched.dispatcher.h(sched.org))
    ).json()
    assert [a["status"] for a in detail["assignments"]] == [
        "DECLINED",
        "SCHEDULED",
    ]  # full history (SCHED-06)


async def test_dispatcher_unassign_then_reassign_preserves_history(client, sched):
    rid = await triaged_request(sched)
    await assign(client, sched, rid)
    r = await client.post(
        f"/api/v1/requests/{rid}/transitions",
        json={"to_status": "TRIAGED", "reason": "Customer asked for another day"},
        headers=sched.dispatcher.h(sched.org),
    )
    assert r.status_code == 200
    assert (await assign(client, sched, rid, start=local_dt(1, 10))).status_code == 201
    detail = (
        await client.get(f"/api/v1/requests/{rid}", headers=sched.dispatcher.h(sched.org))
    ).json()
    assert [a["status"] for a in detail["assignments"]] == ["CANCELED", "SCHEDULED"]
    assert detail["assignments"][0]["reason"] == "Customer asked for another day"


async def test_assignments_cannot_be_deleted(client, sched):
    rid = await triaged_request(sched)
    aid = (await assign(client, sched, rid)).json()["id"]
    for session in (sched.admin, sched.dispatcher):
        assert (
            await client.delete(f"/api/v1/assignments/{aid}", headers=session.h(sched.org))
        ).status_code in (404, 405)
    assert await n(Assignment) == 1


# ----------------------------------------------------------------------------- reschedule ---
async def test_reschedule_moves_the_visit_keeps_the_old_row_and_notifies(client, sched):
    rid = await triaged_request(sched)
    old = (await assign(client, sched, rid, start=local_dt(0, 10), end=local_dt(0, 11))).json()
    r = await client.post(
        f"/api/v1/assignments/{old['id']}/reschedule",
        json={
            "start_at": local_dt(0, 10, 30).isoformat(),
            "end_at": local_dt(0, 11, 30).isoformat(),
            "reason": "Shift by half an hour",
        },
        headers=sched.dispatcher.h(sched.org),
    )
    assert r.status_code == 201, (
        r.text
    )  # overlaps its own old slot, which is released in the same transaction
    new = r.json()
    assert new["id"] != old["id"] and new["status"] == "SCHEDULED"
    assert await request_status(rid) == S.SCHEDULED
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(Assignment.status, Assignment.reason)
                .where(Assignment.service_request_id == rid)
                .order_by(Assignment.created_at)
            )
        ).all()
        assert (
            await db.execute(
                select(AuditEvent.action).where(AuditEvent.action == "ASSIGNMENT_RESCHEDULED")
            )
        ).scalar_one()
    assert rows == [
        (AssignmentStatus.CANCELED, "Shift by half an hour"),
        (AssignmentStatus.SCHEDULED, None),
    ]
    assert await n(Notification, type=NotificationType.ASSIGNMENT) == 2


async def test_reschedule_to_another_technician_notifies_both(client, sched):
    rid = await triaged_request(sched)
    old = (await assign(client, sched, rid)).json()
    r = await client.post(
        f"/api/v1/assignments/{old['id']}/reschedule",
        json={
            "technician_profile_id": str(sched.tech2_profile),
            "start_at": local_dt(0, 10).isoformat(),
            "end_at": local_dt(0, 11).isoformat(),
        },
        headers=sched.dispatcher.h(sched.org),
    )
    assert r.status_code == 201 and r.json()["technician_profile_id"] == str(sched.tech2_profile)
    async with AsyncSessionLocal() as db:
        recipients = (
            (
                await db.execute(
                    select(Notification.recipient_id).where(
                        Notification.type == NotificationType.ASSIGNMENT
                    )
                )
            )
            .scalars()
            .all()
        )
    assert (
        recipients.count(sched.tech_user_id) == 2 and len(recipients) == 3
    )  # new, then new+removed


async def test_failed_reschedule_changes_nothing(client, sched):
    r1, r2 = await triaged_request(sched), await triaged_request(sched)
    mine = (await assign(client, sched, r1, start=local_dt(0, 10), end=local_dt(0, 11))).json()
    await assign(client, sched, r2, start=local_dt(0, 13), end=local_dt(0, 14))
    bad = {"start_at": local_dt(0, 13, 30).isoformat(), "end_at": local_dt(0, 14, 30).isoformat()}
    r = await client.post(
        f"/api/v1/assignments/{mine['id']}/reschedule",
        json=bad,
        headers=sched.dispatcher.h(sched.org),
    )
    assert r.status_code == 409 and await code(r) == "SCHEDULE_CONFLICT"
    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(select(Assignment).where(Assignment.id == uuid.UUID(mine["id"])))
        ).scalar_one()
    assert row.status == AssignmentStatus.SCHEDULED and row.start_at == datetime.fromisoformat(
        mine["start_at"]
    )  # still booked
    assert await n(Assignment, service_request_id=r1) == 1
    # Rule violations are reported as well and also leave the visit untouched.
    off = {"start_at": local_dt(5, 10).isoformat(), "end_at": local_dt(5, 11).isoformat()}
    assert (
        await code(
            await client.post(
                f"/api/v1/assignments/{mine['id']}/reschedule",
                json=off,
                headers=sched.dispatcher.h(sched.org),
            )
        )
        == "OUTSIDE_AVAILABILITY"
    )
    assert await n(Assignment, service_request_id=r1) == 1


async def test_reschedule_is_only_possible_before_the_technician_accepts(client, sched):
    rid = await triaged_request(sched)
    aid = (await assign(client, sched, rid)).json()["id"]
    await client.post(
        f"/api/v1/requests/{rid}/transitions",
        json={"to_status": "ACCEPTED"},
        headers=sched.tech.h(sched.org),
    )
    r = await client.post(
        f"/api/v1/assignments/{aid}/reschedule",
        json={"start_at": local_dt(1, 10).isoformat(), "end_at": local_dt(1, 11).isoformat()},
        headers=sched.dispatcher.h(sched.org),
    )
    assert r.status_code == 409 and await code(r) == "INVALID_REQUEST_STATE"
    foreign = await build_sched(client, "Elsewhere")
    assert (
        await client.post(
            f"/api/v1/assignments/{aid}/reschedule",
            json={"start_at": local_dt(1, 10).isoformat(), "end_at": local_dt(1, 11).isoformat()},
            headers=foreign.dispatcher.h(foreign.org),
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/assignments/{aid}/reschedule",
            json={"start_at": local_dt(1, 10).isoformat(), "end_at": local_dt(1, 11).isoformat()},
            headers=sched.customer.h(sched.org),
        )
    ).status_code == 403


async def test_reschedule_racing_with_acceptance_leaves_a_consistent_state(client, sched):
    for i in range(3):
        rid = await triaged_request(sched)
        aid = (
            await assign(client, sched, rid, start=local_dt(0, 9 + i), end=local_dt(0, 10 + i))
        ).json()["id"]
        move = client.post(
            f"/api/v1/assignments/{aid}/reschedule",
            json={
                "start_at": local_dt(3, 9 + i).isoformat(),
                "end_at": local_dt(3, 10 + i).isoformat(),
            },
            headers=sched.dispatcher.h(sched.org),
        )
        accept = client.post(
            f"/api/v1/requests/{rid}/transitions",
            json={"to_status": "ACCEPTED"},
            headers=sched.tech.h(sched.org),
        )
        a, b = await asyncio.gather(move, accept)
        async with AsyncSessionLocal() as db:
            req_status = (
                await db.execute(select(ServiceRequest.status).where(ServiceRequest.id == rid))
            ).scalar_one()
            active = (
                (
                    await db.execute(
                        select(Assignment.status).where(
                            Assignment.service_request_id == rid,
                            Assignment.status.in_(
                                [AssignmentStatus.SCHEDULED, AssignmentStatus.ACCEPTED]
                            ),
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert len(active) == 1  # never two live visits, never none
        assert active[0].value == req_status.value, (
            a.status_code,
            b.status_code,
            req_status,
            active,
        )


async def test_users_of_unrelated_organizations_and_roles_see_nothing_extra(client, sched):
    # An administrator of another organization cannot schedule on this organization's request.
    foreign = await build_sched(client, "Intruder")
    rid = await triaged_request(sched)
    r = await client.post(
        "/api/v1/assignments",
        json={
            "service_request_id": str(rid),
            "technician_profile_id": str(sched.tech_profile),
            "start_at": local_dt(0, 10).isoformat(),
            "end_at": local_dt(0, 11).isoformat(),
        },
        headers=foreign.admin.h(sched.org),
    )
    assert r.status_code == 403  # not a member of that organization at all
    # A user who is technician in one organization and dispatcher in another gets the right rights.
    uid = await make_user("hybrid@example.com")
    from tests.factories import make_member

    await make_member(sched.org, uid, Role.TECHNICIAN)
    await make_member(foreign.org, uid, Role.DISPATCHER)
    hybrid = await login(client, "hybrid@example.com")
    assert (await assign(client, sched, rid, session=hybrid)).status_code == 403
    assert (
        await client.get(
            f"/api/v1/requests/{await triaged_request(foreign)}", headers=hybrid.h(foreign.org)
        )
    ).status_code == 200
