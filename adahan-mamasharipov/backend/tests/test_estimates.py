"""Estimates: totals, versions, immutability, decision race, start blocking, SLA pause (EST, SLA-03)."""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import Notification, ServiceRequest, SlaEvent
from app.models.enums import NotificationType, RequestStatus, SlaEventKind
from app.services.estimates import labor_total
from app.services.sla_calendar import WorkingCalendar, paused_working_minutes
from app.services.sla_clock import _shift
from tests.factories import build_world, make_request_in_state
from tests.test_lifecycle import post

S = RequestStatus
BODY = {
    "labor_minutes": 90,
    "labor_rate_per_hour_tyiyn": 120_000,  # 1 200 KGS / hour
    "lines": [
        {"description": "Copper pipe", "quantity": 3, "unit_price_tyiyn": 45_050},
        {"description": "Sealant", "quantity": 1, "unit_price_tyiyn": 9_999},
    ],
}


async def _request(world, status=S.ACCEPTED):
    return await make_request_in_state(
        world.org, world.customer_id, status, technician_profile_id=world.tech_profile
    )


async def _draft(client, world, request_id, body=BODY):
    r = await client.post(
        f"/api/v1/requests/{request_id}/estimates", json=body, headers=world.dispatcher.h(world.org)
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _submit(client, world, estimate_id):
    r = await client.post(
        f"/api/v1/estimates/{estimate_id}/submit", headers=world.dispatcher.h(world.org)
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _decide(client, session, org, estimate_id, decision, reason=None):
    return await client.post(
        f"/api/v1/estimates/{estimate_id}/decision",
        json={"decision": decision, "reason": reason},
        headers=session.h(org),
    )


def test_labor_rounding_is_half_up_in_whole_tyiyn():
    assert labor_total(90, 120_000) == 180_000
    assert labor_total(1, 30) == 1  # 0.5 tyiyn rounds up
    assert labor_total(1, 29) == 0  # 0.48 rounds down
    assert labor_total(45, 15_001) == 11_251  # 11 250.75 -> 11 251


async def test_draft_totals_are_integer_tyiyn(client, world):
    est = await _draft(client, world, await _request(world))
    assert est["status"] == "DRAFT" and est["version"] == 1 and est["currency"] == "KGS"
    assert est["labor_total_tyiyn"] == 180_000
    assert [line["total_tyiyn"] for line in est["lines"]] == [135_150, 9_999]
    assert est["materials_total_tyiyn"] == 145_149
    assert est["total_tyiyn"] == 325_149


async def test_invalid_amounts_are_rejected(client, world):
    request_id = await _request(world)
    for bad in (
        {**BODY, "labor_minutes": -1},
        {**BODY, "labor_rate_per_hour_tyiyn": -5},
        {**BODY, "lines": [{"description": "x", "quantity": 0, "unit_price_tyiyn": 1}]},
        {**BODY, "lines": [{"description": "x", "quantity": 1, "unit_price_tyiyn": -1}]},
        {**BODY, "lines": [{"description": "x", "quantity": 1.5, "unit_price_tyiyn": 1}]},
    ):
        r = await client.post(
            f"/api/v1/requests/{request_id}/estimates",
            json=bad,
            headers=world.dispatcher.h(world.org),
        )
        assert r.status_code == 422, bad


async def test_only_staff_create_and_only_drafts_are_editable(client, world):
    request_id = await _request(world)
    for session in (world.customer, world.tech):
        r = await client.post(
            f"/api/v1/requests/{request_id}/estimates", json=BODY, headers=session.h(world.org)
        )
        assert r.status_code == 403
    est = await _draft(client, world, request_id)
    edited = await client.put(
        f"/api/v1/estimates/{est['id']}",
        json={**BODY, "lines": []},
        headers=world.dispatcher.h(world.org),
    )
    assert edited.status_code == 200 and edited.json()["total_tyiyn"] == 180_000
    second = await client.post(
        f"/api/v1/requests/{request_id}/estimates", json=BODY, headers=world.dispatcher.h(world.org)
    )
    assert second.status_code == 409 and second.json()["error"]["code"] == "DRAFT_ALREADY_EXISTS"

    await _submit(client, world, est["id"])
    frozen = await client.put(
        f"/api/v1/estimates/{est['id']}", json=BODY, headers=world.dispatcher.h(world.org)
    )
    assert frozen.status_code == 409 and frozen.json()["error"]["code"] == "ESTIMATE_NOT_EDITABLE"
    again = await client.post(
        f"/api/v1/estimates/{est['id']}/submit", headers=world.dispatcher.h(world.org)
    )
    assert again.status_code == 409


async def test_new_version_supersedes_previous_and_keeps_history(client, world):
    request_id = await _request(world)
    v1 = await _submit(client, world, (await _draft(client, world, request_id))["id"])
    rejected = await _decide(client, world.customer, world.org, v1["id"], "REJECT", "Too pricey")
    assert rejected.status_code == 200 and rejected.json()["decision_reason"] == "Too pricey"

    v2 = await _submit(
        client, world, (await _draft(client, world, request_id, {**BODY, "lines": []}))["id"]
    )
    assert v2["version"] == 2 and v2["supersedes_id"] == v1["id"]
    assert v2["status"] == "AWAITING_APPROVAL"

    versions = await client.get(
        f"/api/v1/requests/{request_id}/estimates", headers=world.customer.h(world.org)
    )
    by_version = {e["version"]: e for e in versions.json()}
    assert by_version[1]["status"] == "SUPERSEDED"
    assert by_version[1]["decided_by_id"] == world.customer.user_id  # who rejected is kept
    assert by_version[1]["total_tyiyn"] == 325_149  # amounts of old versions are kept

    # The superseded version cannot be approved any more (EST-06).
    late = await _decide(client, world.customer, world.org, v1["id"], "APPROVE")
    assert late.status_code == 409


async def test_drafts_are_hidden_from_customer_and_technician(client, world):
    request_id = await _request(world)
    est = await _draft(client, world, request_id)
    for session in (world.customer, world.tech):
        listed = await client.get(
            f"/api/v1/requests/{request_id}/estimates", headers=session.h(world.org)
        )
        assert listed.status_code == 200 and listed.json() == []
        single = await client.get(f"/api/v1/estimates/{est['id']}", headers=session.h(world.org))
        assert single.status_code == 404
        detail = await client.get(f"/api/v1/requests/{request_id}", headers=session.h(world.org))
        assert detail.json()["estimates"] == []


async def test_decision_rules(client, world):
    request_id = await _request(world)
    est = await _submit(client, world, (await _draft(client, world, request_id))["id"])

    no_reason = await _decide(client, world.customer, world.org, est["id"], "REJECT")
    assert no_reason.status_code == 422
    staff = await _decide(client, world.dispatcher, world.org, est["id"], "APPROVE")
    assert staff.status_code == 403
    other_customer = await _decide(client, world.customer2, world.org, est["id"], "APPROVE")
    assert other_customer.status_code == 404

    ok = await _decide(client, world.customer, world.org, est["id"], "APPROVE")
    assert ok.status_code == 200 and ok.json()["status"] == "APPROVED"
    assert ok.json()["decided_by_id"] == world.customer.user_id
    twice = await _decide(client, world.customer, world.org, est["id"], "REJECT", "changed mind")
    assert twice.status_code == 409
    assert twice.json()["error"]["code"] == "ESTIMATE_NOT_AWAITING_APPROVAL"


async def test_concurrent_decisions_exactly_one_wins(client, world):
    for _ in range(4):
        request_id = await _request(world)
        est = await _submit(client, world, (await _draft(client, world, request_id))["id"])
        approve, reject = await asyncio.gather(
            _decide(client, world.customer, world.org, est["id"], "APPROVE"),
            _decide(client, world.customer, world.org, est["id"], "REJECT", "no"),
        )
        assert sorted([approve.status_code, reject.status_code]) == [200, 409]
        final = await client.get(
            f"/api/v1/estimates/{est['id']}", headers=world.customer.h(world.org)
        )
        winner = "APPROVED" if approve.status_code == 200 else "REJECTED"
        assert final.json()["status"] == winner


async def test_decision_is_idempotent_with_key(client, world):
    request_id = await _request(world)
    est = await _submit(client, world, (await _draft(client, world, request_id))["id"])
    headers = {**world.customer.h(world.org), "Idempotency-Key": "decide-1"}
    url = f"/api/v1/estimates/{est['id']}/decision"
    first = await client.post(url, json={"decision": "APPROVE"}, headers=headers)
    replay = await client.post(url, json={"decision": "APPROVE"}, headers=headers)
    assert first.status_code == replay.status_code == 200
    assert replay.headers.get("Idempotent-Replayed") == "true"
    other = await client.post(url, json={"decision": "REJECT", "reason": "x"}, headers=headers)
    assert other.status_code == 409 and other.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


async def test_submitted_estimate_blocks_start_until_approved_e2e_03(client, world):
    request_id = await _request(world, S.ACCEPTED)
    v1 = await _submit(client, world, (await _draft(client, world, request_id))["id"])

    blocked = await post(client, world.tech, world.org, request_id, S.IN_PROGRESS)
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "ESTIMATE_NOT_APPROVED"

    await _decide(client, world.customer, world.org, v1["id"], "REJECT", "Use cheaper parts")
    still = await post(client, world.tech, world.org, request_id, S.IN_PROGRESS)
    assert still.status_code == 409  # a rejected estimate must be replaced or withdrawn

    v2 = await _submit(
        client, world, (await _draft(client, world, request_id, {**BODY, "lines": []}))["id"]
    )
    assert (await post(client, world.tech, world.org, request_id, S.IN_PROGRESS)).status_code == 409
    approved = await _decide(client, world.customer, world.org, v2["id"], "APPROVE")
    assert approved.status_code == 200

    started = await post(client, world.tech, world.org, request_id, S.IN_PROGRESS)
    assert started.status_code == 200, started.text


async def test_withdrawn_rejected_estimate_no_longer_blocks(client, world):
    request_id = await _request(world, S.ACCEPTED)
    est = await _submit(client, world, (await _draft(client, world, request_id))["id"])
    await _decide(client, world.customer, world.org, est["id"], "REJECT", "No thanks")
    r = await client.post(
        f"/api/v1/estimates/{est['id']}/withdraw",
        json={"reason": "Customer will supply parts"},
        headers=world.dispatcher.h(world.org),
    )
    assert r.status_code == 200 and r.json()["status"] == "SUPERSEDED"
    assert (await post(client, world.tech, world.org, request_id, S.IN_PROGRESS)).status_code == 200


async def test_estimates_require_an_active_request(client, world):
    for status in (S.SUBMITTED, S.COMPLETED, S.CLOSED, S.CANCELED):
        request_id = await _request(world, status)
        r = await client.post(
            f"/api/v1/requests/{request_id}/estimates",
            json=BODY,
            headers=world.dispatcher.h(world.org),
        )
        assert r.status_code == 409, status


async def test_other_organization_cannot_see_or_decide(client, world):
    other = await build_world(client, "Other")
    request_id = await _request(world)
    est = await _submit(client, world, (await _draft(client, world, request_id))["id"])
    for session in (other.dispatcher, other.customer):
        assert (
            await client.get(f"/api/v1/estimates/{est['id']}", headers=session.h(other.org))
        ).status_code == 404
    r = await _decide(client, other.customer, other.org, est["id"], "APPROVE")
    assert r.status_code == 404


async def test_inventory_lines_must_belong_to_the_organization(client, world):
    other = await build_world(client, "Foreign")
    item = await client.post(
        "/api/v1/inventory",
        json={"code": "F-1", "name": "Foreign part", "unit": "pcs", "unit_price_tyiyn": 100},
        headers=other.admin.h(other.org),
    )
    body = {
        **BODY,
        "lines": [
            {
                "description": "x",
                "quantity": 1,
                "unit_price_tyiyn": 1,
                "inventory_item_id": item.json()["id"],
            }
        ],
    }
    r = await client.post(
        f"/api/v1/requests/{await _request(world)}/estimates",
        json=body,
        headers=world.dispatcher.h(world.org),
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_INVENTORY_ITEM"


async def test_sla_pauses_while_awaiting_and_notifications_are_sent(client, world):
    request_id = await _request(world)
    est = await _submit(client, world, (await _draft(client, world, request_id))["id"])

    detail = await client.get(f"/api/v1/requests/{request_id}", headers=world.customer.h(world.org))
    assert detail.json()["sla"]["paused"] is True
    await _decide(client, world.customer, world.org, est["id"], "APPROVE")
    detail = await client.get(f"/api/v1/requests/{request_id}", headers=world.customer.h(world.org))
    assert detail.json()["sla"]["paused"] is False

    async with AsyncSessionLocal() as db:
        kinds = list(
            (
                await db.execute(
                    select(SlaEvent.kind)
                    .where(SlaEvent.service_request_id == request_id)
                    .order_by(SlaEvent.occurred_at)
                )
            ).scalars()
        )
        assert kinds == [SlaEventKind.PAUSED, SlaEventKind.RESUMED]
        req = (
            await db.execute(select(ServiceRequest).where(ServiceRequest.id == request_id))
        ).scalar_one()
        assert req.sla_paused_at is None
        notes = (
            await db.execute(
                select(Notification.type, Notification.recipient_id).where(
                    Notification.service_request_id == request_id
                )
            )
        ).all()
    assert (NotificationType.ESTIMATE_SUBMITTED, world.customer_id) in notes
    assert any(t == NotificationType.ESTIMATE_DECISION for t, _ in notes)


def test_resume_counts_remaining_working_time_from_the_resume_instant():
    cal = WorkingCalendar(timezone="UTC")  # Mon-Fri 09:00-18:00 UTC
    monday = datetime(2026, 11, 16, tzinfo=UTC)
    paused_at = monday + timedelta(hours=10)  # Mon 10:00
    due = monday + timedelta(hours=15)  # Mon 15:00 -> 5 working hours left
    resumed = monday + timedelta(days=1, hours=10)  # Tue 10:00
    assert _shift(cal, paused_at, due, resumed) == monday + timedelta(days=1, hours=15)
    # Already overdue at the pause: stays in the past.
    overdue = monday + timedelta(hours=9, minutes=30)
    assert _shift(cal, paused_at, overdue, resumed) == overdue
    # Friday 17:00 + 3 h remaining resumed on Friday 17:00 -> Monday 11:00 (weekend skipped).
    friday = monday + timedelta(days=4)
    assert _shift(
        cal,
        friday + timedelta(hours=17),
        friday + timedelta(days=3, hours=11),
        friday + timedelta(hours=17),
    ) == friday + timedelta(days=3, hours=11)


def test_paused_working_minutes_excludes_only_working_time():
    cal = WorkingCalendar(timezone="UTC")
    monday = datetime(2026, 11, 16, tzinfo=UTC)
    events = [
        ("PAUSED", monday + timedelta(hours=17)),  # Mon 17:00
        ("RESUMED", monday + timedelta(days=1, hours=10)),  # Tue 10:00
        ("PAUSED", monday + timedelta(days=1, hours=16)),  # Tue 16:00, still open
    ]
    # Mon 17-18 (60) + Tue 9-10 (60) + Tue 16-17 open until 17:00 (60).
    assert paused_working_minutes(cal, events, monday + timedelta(days=1, hours=17)) == 180
