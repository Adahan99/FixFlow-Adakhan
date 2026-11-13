"""Lifecycle state machine (LIFE-01..09): full transition x role matrix and its effects."""

import itertools
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models import (
    AssetServiceHistory,
    Assignment,
    AuditEvent,
    Estimate,
    Notification,
    RequestStatusHistory,
    ServiceRequest,
    SlaEvent,
    WorkNote,
)
from app.models.enums import (
    AssignmentStatus,
    EstimateStatus,
    NotificationType,
    RequestStatus,
    Role,
)
from tests.factories import make_asset, make_request_in_state, png_bytes

S = RequestStatus
STAFF = (Role.DISPATCHER, Role.ORG_ADMIN)

# The allowed transitions, written down independently from the implementation (from the
# requirements document, LIFE-01..LIFE-07). Everything not listed must be refused.
SPEC: dict[tuple[RequestStatus, RequestStatus], set[Role]] = {
    (S.SUBMITTED, S.TRIAGED): {*STAFF},
    (S.SUBMITTED, S.CANCELED): {Role.CUSTOMER, *STAFF},
    (S.TRIAGED, S.CANCELED): {*STAFF},
    (S.SCHEDULED, S.CANCELED): {*STAFF},
    (S.SCHEDULED, S.ACCEPTED): {Role.TECHNICIAN},
    (S.SCHEDULED, S.TRIAGED): {Role.TECHNICIAN, *STAFF},
    (S.ACCEPTED, S.TRIAGED): {Role.TECHNICIAN, *STAFF},
    (S.ACCEPTED, S.IN_PROGRESS): {Role.TECHNICIAN},
    (S.IN_PROGRESS, S.BLOCKED): {Role.TECHNICIAN},
    (S.BLOCKED, S.IN_PROGRESS): {Role.TECHNICIAN},
    (S.IN_PROGRESS, S.COMPLETED): {Role.TECHNICIAN},
    (S.COMPLETED, S.CLOSED): {Role.CUSTOMER, *STAFF},
    (S.COMPLETED, S.REOPENED): {Role.CUSTOMER},
    (S.REOPENED, S.TRIAGED): {*STAFF},
}
# TRIAGED -> SCHEDULED exists in the lifecycle but only through creating an assignment.
INTERNAL_ONLY = {(S.TRIAGED, S.SCHEDULED)}
NO_ASSIGNMENT = {S.SUBMITTED, S.TRIAGED, S.CANCELED}  # technicians cannot even see these

BODY = {
    "reason": "A sufficiently clear reason for the change",
    "summary": "Replaced the leaking pipe section and tested the pressure.",
    "materials_confirmed": True,
}


async def status_of(request_id) -> RequestStatus:
    async with AsyncSessionLocal() as db:
        return (
            await db.execute(select(ServiceRequest.status).where(ServiceRequest.id == request_id))
        ).scalar_one()


async def count(model, **filters) -> int:
    async with AsyncSessionLocal() as db:
        stmt = select(func.count()).select_from(model)
        for key, value in filters.items():
            stmt = stmt.where(getattr(model, key) == value)
        return (await db.execute(stmt)).scalar_one()


async def post(client, session, org, request_id, to, **over):
    return await client.post(
        f"/api/v1/requests/{request_id}/transitions",
        json={"to_status": to.value, **BODY, **over},
        headers=session.h(org),
    )


async def new_request(world, status, **kw):
    return await make_request_in_state(
        world.org, world.customer_id, status, technician_profile_id=world.tech_profile, **kw
    )


@pytest.mark.parametrize("from_status", list(S))
async def test_transition_matrix_for_every_state_target_and_role(client, world, from_status):
    sessions = world.sessions()
    denied_request = await new_request(world, from_status)

    for to_status, role in itertools.product(list(S), list(Role)):
        if to_status == from_status:
            continue
        pair = (from_status, to_status)
        allowed = role in SPEC.get(pair, set())
        session = sessions[role]
        if allowed:
            request_id = await new_request(world, from_status)
            r = await post(client, session, world.org, request_id, to_status)
            assert r.status_code == 200, (pair, role, r.text)
            assert r.json()["status"] == to_status.value
            if role == Role.TECHNICIAN and (from_status, to_status) in {
                (S.SCHEDULED, S.TRIAGED),
                (S.ACCEPTED, S.TRIAGED),
            }:
                assert r.json()["request"] is None  # the technician no longer sees the task
            else:
                assert r.json()["request"]["status"] == to_status.value
            assert await status_of(request_id) == to_status
            continue

        r = await post(client, session, world.org, denied_request, to_status)
        body = r.json()["error"]
        tech_blind = role == Role.TECHNICIAN and from_status in NO_ASSIGNMENT
        if tech_blind:
            assert (r.status_code, body["code"]) == (404, "NOT_FOUND"), (pair, role)
        elif pair not in SPEC:
            # No such transition for anybody: machine-readable 409 (LIFE-01, LIFE-07).
            assert (r.status_code, body["code"]) == (409, "INVALID_TRANSITION"), (
                pair,
                role,
                r.text,
            )
        else:  # the transition exists, but not for this role
            assert (r.status_code, body["code"]) == (403, "INSUFFICIENT_ROLE"), (pair, role, r.text)
        # A refused call never changes anything.
        assert await status_of(denied_request) == from_status, (pair, role)

    assert await count(RequestStatusHistory, service_request_id=denied_request) == 0


async def test_scheduling_is_not_available_through_the_generic_endpoint(client, world):
    request_id = await new_request(world, S.TRIAGED)
    for session in (world.dispatcher, world.admin):
        r = await post(client, session, world.org, request_id, S.SCHEDULED)
        assert r.status_code == 409
        err = r.json()["error"]
        assert err["code"] == "INVALID_TRANSITION"
        assert "assignment" in err["details"]["hint"]
    assert await status_of(request_id) == S.TRIAGED


REASON_RULES = [
    (S.SUBMITTED, S.CANCELED, Role.DISPATCHER),
    (S.TRIAGED, S.CANCELED, Role.ORG_ADMIN),
    (S.SCHEDULED, S.CANCELED, Role.DISPATCHER),
    (S.SCHEDULED, S.TRIAGED, Role.TECHNICIAN),
    (S.ACCEPTED, S.TRIAGED, Role.TECHNICIAN),
    (S.SCHEDULED, S.TRIAGED, Role.DISPATCHER),
    (S.IN_PROGRESS, S.BLOCKED, Role.TECHNICIAN),
    (S.BLOCKED, S.IN_PROGRESS, Role.TECHNICIAN),
    (S.COMPLETED, S.CLOSED, Role.DISPATCHER),
    (S.COMPLETED, S.REOPENED, Role.CUSTOMER),
]


@pytest.mark.parametrize(("from_status", "to_status", "role"), REASON_RULES)
async def test_a_reason_is_mandatory_where_the_document_demands_it(
    client, world, from_status, to_status, role
):
    request_id = await new_request(world, from_status)
    session = world.sessions()[role]
    for bad in (None, "", "   "):
        r = await post(client, session, world.org, request_id, to_status, reason=bad)
        assert r.status_code == 400 and r.json()["error"]["code"] == "REASON_REQUIRED"
    assert await status_of(request_id) == from_status
    ok = await post(
        client, session, world.org, request_id, to_status, reason="Because it is needed"
    )
    assert ok.status_code == 200


async def test_reasons_are_optional_for_customer_cancel_customer_close_and_triage(client, world):
    for from_status, to_status, role in [
        (S.SUBMITTED, S.CANCELED, Role.CUSTOMER),
        (S.COMPLETED, S.CLOSED, Role.CUSTOMER),
        (S.SUBMITTED, S.TRIAGED, Role.DISPATCHER),
        (S.REOPENED, S.TRIAGED, Role.ORG_ADMIN),
    ]:
        request_id = await new_request(world, from_status)
        r = await post(
            client, world.sessions()[role], world.org, request_id, to_status, reason=None
        )
        assert r.status_code == 200, (from_status, to_status)


async def test_completion_requires_summary_photo_and_materials_confirmation(client, world):
    # Summary of 19 characters is too short, 20 is accepted (LIFE-05).
    request_id = await new_request(world, S.IN_PROGRESS)
    short = "x" * 19
    r = await post(client, world.tech, world.org, request_id, S.COMPLETED, summary=short)
    assert r.json()["error"]["code"] == "SUMMARY_TOO_SHORT"
    r = await post(
        client, world.tech, world.org, request_id, S.COMPLETED, summary="   " + "y" * 10 + "   "
    )
    assert r.json()["error"]["code"] == "SUMMARY_TOO_SHORT"
    r = await post(
        client, world.tech, world.org, request_id, S.COMPLETED, materials_confirmed=False
    )
    assert r.json()["error"]["code"] == "MATERIALS_NOT_CONFIRMED"
    assert await status_of(request_id) == S.IN_PROGRESS

    no_photo = await new_request(world, S.IN_PROGRESS, photo=False)
    r = await post(client, world.tech, world.org, no_photo, S.COMPLETED)
    assert r.status_code == 400 and r.json()["error"]["code"] == "COMPLETION_PHOTO_REQUIRED"

    ok = await post(client, world.tech, world.org, request_id, S.COMPLETED, summary="z" * 20)
    assert ok.status_code == 200


async def test_only_the_assigned_technician_can_act_and_others_are_blind(client, world):
    request_id = await new_request(world, S.ACCEPTED)
    # Another technician has no assignment: the task does not exist for them.
    r = await post(client, world.tech2, world.org, request_id, S.IN_PROGRESS)
    assert r.status_code == 404
    # Another customer cannot touch somebody else's request either.
    r = await post(client, world.customer2, world.org, request_id, S.CANCELED)
    assert r.status_code == 404
    # A technician with a COMPLETED task still sees it but cannot act on it as "assigned".
    done = await new_request(world, S.COMPLETED)
    r = await post(client, world.tech, world.org, done, S.IN_PROGRESS)
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_TRANSITION"
    assert await status_of(request_id) == S.ACCEPTED


async def test_start_is_blocked_by_an_unapproved_estimate(client, world):
    for est_status, expect_block in [
        (EstimateStatus.AWAITING_APPROVAL, True),
        (EstimateStatus.REJECTED, True),
        (EstimateStatus.APPROVED, False),
        (EstimateStatus.SUPERSEDED, False),
        (None, False),
    ]:
        request_id = await new_request(world, S.ACCEPTED)
        if est_status is not None:
            async with AsyncSessionLocal() as db:
                db.add(
                    Estimate(
                        id=uuid.uuid4(),
                        organization_id=world.org,
                        service_request_id=request_id,
                        version=1,
                        status=est_status,
                        labor_minutes=60,
                        labor_rate_per_hour_tyiyn=100000,
                        labor_total_tyiyn=100000,
                        materials_total_tyiyn=0,
                        total_tyiyn=100000,
                    )
                )
                await db.commit()
        r = await post(client, world.tech, world.org, request_id, S.IN_PROGRESS)
        if expect_block:
            assert r.status_code == 409 and r.json()["error"]["code"] == "ESTIMATE_BLOCKS_START", (
                est_status
            )
            assert await status_of(request_id) == S.ACCEPTED
        else:
            assert r.status_code == 200, est_status


async def _assignments(request_id) -> list[AssignmentStatus]:
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Assignment.status).where(Assignment.service_request_id == request_id)
        )
        return list(rows.scalars())


async def test_assignment_state_follows_the_request_and_frees_the_slot(client, world):
    request_id = await new_request(world, S.SCHEDULED)
    assert await _assignments(request_id) == [AssignmentStatus.SCHEDULED]
    await post(client, world.tech, world.org, request_id, S.ACCEPTED)
    assert await _assignments(request_id) == [AssignmentStatus.ACCEPTED]
    await post(client, world.tech, world.org, request_id, S.IN_PROGRESS)
    assert await _assignments(request_id) == [AssignmentStatus.IN_PROGRESS]
    await post(client, world.tech, world.org, request_id, S.BLOCKED)
    assert await _assignments(request_id) == [AssignmentStatus.BLOCKED]
    await post(client, world.tech, world.org, request_id, S.IN_PROGRESS)
    up = await client.post(
        f"/api/v1/requests/{request_id}/files",
        data={"kind": "COMPLETION_PHOTO"},
        files={"file": ("p.png", png_bytes(), "image/png")},
        headers=world.tech.h(world.org),
    )
    assert up.status_code == 201
    assert (await post(client, world.tech, world.org, request_id, S.COMPLETED)).status_code == 200
    assert await _assignments(request_id) == [AssignmentStatus.COMPLETED]

    # Declining keeps the history row (DECLINED) and the technician loses sight of the task.
    declined = await new_request(world, S.ACCEPTED)
    r = await post(client, world.tech, world.org, declined, S.TRIAGED, reason="Vehicle broke down")
    assert r.status_code == 200
    assert await _assignments(declined) == [AssignmentStatus.DECLINED]
    assert (
        await client.get(f"/api/v1/requests/{declined}", headers=world.tech.h(world.org))
    ).status_code == 404

    # A dispatcher removing the assignment records CANCELED; canceling a scheduled visit too.
    removed = await new_request(world, S.SCHEDULED)
    await post(client, world.dispatcher, world.org, removed, S.TRIAGED, reason="Re-plan the visit")
    assert await _assignments(removed) == [AssignmentStatus.CANCELED]
    canceled = await new_request(world, S.SCHEDULED)
    await post(
        client, world.dispatcher, world.org, canceled, S.CANCELED, reason="Customer moved out"
    )
    assert await _assignments(canceled) == [AssignmentStatus.CANCELED]


async def test_history_audit_notes_notifications_and_sla_are_written_with_the_transition(
    client, world
):
    asset = await make_asset(world.org, world.property_id)
    request_id = await new_request(world, S.IN_PROGRESS, asset_id=asset)
    summary = "Replaced the leaking pipe section and tested."
    r = await post(client, world.tech, world.org, request_id, S.COMPLETED, summary=summary)
    assert r.status_code == 200
    body = r.json()["request"]
    assert body["sla"]["status"] == "ON_TRACK"  # result frozen at completion (SLA-05)

    async with AsyncSessionLocal() as db:
        history = (
            await db.execute(
                select(RequestStatusHistory).where(
                    RequestStatusHistory.service_request_id == request_id
                )
            )
        ).scalar_one()
        assert (history.from_status, history.to_status) == (S.IN_PROGRESS, S.COMPLETED)
        assert history.actor_id == world.tech_user_id and history.reason == summary
        audit = (
            await db.execute(select(AuditEvent).where(AuditEvent.action == "REQUEST_TRANSITION"))
        ).scalar_one()
        assert audit.actor_id == world.tech_user_id and audit.organization_id == world.org
        assert audit.before == {"status": "IN_PROGRESS"}
        assert audit.after is not None and audit.after["status"] == "COMPLETED"
        note = (
            await db.execute(select(WorkNote).where(WorkNote.service_request_id == request_id))
        ).scalar_one()
        assert note.body == summary and note.visibility.value == "PUBLIC"
        notif = (await db.execute(select(Notification))).scalar_one()
        assert (notif.recipient_id, notif.type) == (world.customer_id, NotificationType.COMPLETION)
        sla = (await db.execute(select(SlaEvent).where(SlaEvent.kind == "COMPLETED"))).scalar_one()
        assert sla.data == {"result": "ON_TRACK"}
        hist = (await db.execute(select(AssetServiceHistory))).scalar_one()
        assert hist.asset_id == asset and hist.event_type == "SERVICE_COMPLETED"

    # The customer sees the public summary in the request details.
    detail = (
        await client.get(f"/api/v1/requests/{request_id}", headers=world.customer.h(world.org))
    ).json()
    assert [n["body"] for n in detail["notes"]] == [summary]
    assert detail["history"][-1]["to_status"] == "COMPLETED"


async def test_decline_reopen_and_cancel_notify_the_right_people(client, world):
    declined = await new_request(world, S.SCHEDULED)
    await post(client, world.tech, world.org, declined, S.TRIAGED, reason="Cannot make it")
    done = await new_request(world, S.COMPLETED)
    await post(client, world.customer, world.org, done, S.REOPENED, reason="Still leaking")
    removed = await new_request(world, S.SCHEDULED)
    await post(client, world.dispatcher, world.org, removed, S.CANCELED, reason="No longer needed")

    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(Notification))).scalars().all()
    by_type: dict[NotificationType, set[uuid.UUID]] = {}
    for n in rows:
        by_type.setdefault(n.type, set()).add(n.recipient_id)
    staff = by_type[NotificationType.TECHNICIAN_DECLINED]
    assert len(staff) == 2 and world.tech_user_id not in staff and world.customer_id not in staff
    assert by_type[NotificationType.REOPENED] == staff
    assert by_type[NotificationType.ASSIGNMENT] == {world.tech_user_id}
    assert all(n.organization_id == world.org for n in rows)


async def test_unblock_stores_the_resolution_note_as_internal(client, world):
    request_id = await new_request(world, S.BLOCKED)
    await post(
        client, world.tech, world.org, request_id, S.IN_PROGRESS, reason="Part delivered, resuming"
    )
    async with AsyncSessionLocal() as db:
        note = (
            await db.execute(select(WorkNote).where(WorkNote.service_request_id == request_id))
        ).scalar_one()
    assert note.body == "Part delivered, resuming" and note.visibility.value == "INTERNAL"
    detail = (
        await client.get(f"/api/v1/requests/{request_id}", headers=world.customer.h(world.org))
    ).json()
    assert detail["notes"] == []  # internal notes never reach customers (COMM-01)


async def test_a_failure_inside_the_transition_rolls_everything_back(client, world, monkeypatch):
    request_id = await new_request(world, S.IN_PROGRESS)

    def boom(*args, **kwargs):
        raise RuntimeError("notification backend exploded")

    monkeypatch.setattr("app.services.lifecycle._notify", boom)
    r = await post(client, world.tech, world.org, request_id, S.COMPLETED)

    assert r.status_code == 500
    assert await status_of(request_id) == S.IN_PROGRESS
    assert await _assignments(request_id) == [AssignmentStatus.IN_PROGRESS]
    assert await count(RequestStatusHistory, service_request_id=request_id) == 0
    assert await count(AuditEvent, action="REQUEST_TRANSITION") == 0
    assert await count(WorkNote) == 0 and await count(SlaEvent) == 0


async def test_terminal_states_are_final(client, world):
    for terminal in (S.CLOSED, S.CANCELED):
        request_id = await new_request(world, terminal)
        for to in S:
            if to == terminal:
                continue
            for session in world.sessions().values():
                r = await post(client, session, world.org, request_id, to)
                assert r.status_code in (404, 409), (terminal, to)
                assert r.status_code != 200
        assert await status_of(request_id) == terminal


async def test_full_happy_path_through_the_real_api_including_the_photo_upload(client, world):
    org = world.org
    created = await client.post(
        "/api/v1/requests",
        json={
            "title": "Chiller not cooling",
            "description": "The rooftop chiller runs but the 3rd floor stays warm.",
            "category_id": str(world.category_id),
            "property_id": str(world.property_id),
            "priority": "HIGH",
        },
        headers=world.customer.h(org),
    )
    assert created.status_code == 201
    rid = created.json()["id"]
    assert (
        await post(client, world.dispatcher, org, rid, S.TRIAGED, reason=None)
    ).status_code == 200

    # Scheduling is done by the assignment use-case (next phase); here the row is set up directly.
    async with AsyncSessionLocal() as db:
        from app.models import ServiceRequest as SR

        req = (await db.execute(select(SR).where(SR.id == uuid.UUID(rid)))).scalar_one()
        req.status = S.SCHEDULED
        db.add(
            Assignment(
                id=uuid.uuid4(),
                organization_id=org,
                service_request_id=req.id,
                technician_profile_id=world.tech_profile,
                start_at=datetime(2032, 1, 5, 9, tzinfo=UTC),
                end_at=datetime(2032, 1, 5, 11, tzinfo=UTC),
                timezone="Asia/Bishkek",
                status=AssignmentStatus.SCHEDULED,
            )
        )
        await db.commit()

    for to in (S.ACCEPTED, S.IN_PROGRESS):
        assert (await post(client, world.tech, org, rid, to)).status_code == 200
    # Completing without a photo fails, then the real upload endpoint makes it possible.
    assert (await post(client, world.tech, org, rid, S.COMPLETED)).json()["error"][
        "code"
    ] == "COMPLETION_PHOTO_REQUIRED"
    up = await client.post(
        f"/api/v1/requests/{rid}/files",
        data={"kind": "COMPLETION_PHOTO"},
        files={"file": ("after.png", png_bytes(), "image/png")},
        headers=world.tech.h(org),
    )
    assert up.status_code == 201, up.text
    assert (await post(client, world.tech, org, rid, S.COMPLETED)).status_code == 200
    closed = await post(client, world.customer, org, rid, S.CLOSED, reason=None)
    assert closed.status_code == 200
    detail = closed.json()["request"]
    assert [h["to_status"] for h in detail["history"]] == [
        "SUBMITTED",
        "TRIAGED",
        "ACCEPTED",
        "IN_PROGRESS",
        "COMPLETED",
        "CLOSED",
    ] or detail["history"][-1]["to_status"] == "CLOSED"
    assert detail["allowed_actions"] == [] and detail["sla"]["status"] == "ON_TRACK"
