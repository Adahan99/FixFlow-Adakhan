"""SLA events, snapshots, overdue queue and escalation (SLA-01..07, E2E-07)."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update

from app.core.database import AsyncSessionLocal
from app.models import Notification, OrganizationHoliday, ServiceRequest, SlaEvent
from app.models.enums import NotificationType, RequestStatus, SlaEventKind
from app.services import sla_clock
from app.services.escalation import escalate_overdue
from app.services.sla_calendar import (
    WorkingCalendar,
    add_business_minutes,
    business_minutes_between,
    remaining_minutes,
    sla_status,
)
from tests.factories import make_request_in_state

BISHKEK = ZoneInfo("Asia/Bishkek")
S = RequestStatus


def local(y, m, d, hh, mm=0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=BISHKEK).astimezone(UTC)


def test_business_minutes_functions_are_inverse_and_skip_weekends():
    cal = WorkingCalendar()
    start = local(2026, 11, 13, 16)  # Friday 16:00
    due = add_business_minutes(start, 8 * 60, cal)
    assert due == local(2026, 11, 16, 15)  # 2 h Friday + 6 h Monday
    assert business_minutes_between(start, due, cal) == 8 * 60
    assert business_minutes_between(local(2026, 11, 14, 10), local(2026, 11, 15, 17), cal) == 0
    assert business_minutes_between(due, start, cal) == 0  # reversed range


def test_status_boundaries_at_due_and_at_risk_instants():
    cal = WorkingCalendar()
    created = local(2026, 11, 12, 9)  # Thursday 09:00, NORMAL = 24 h
    due = add_business_minutes(created, 24 * 60, cal)
    at_risk = add_business_minutes(created, 18 * 60, cal)  # 25% (6 h) left

    def status(now, paused_at=None):
        return sla_status(
            now=now,
            status=S.TRIAGED,
            due_at=due,
            at_risk_at=at_risk,
            final_status=None,
            paused_at=paused_at,
        )

    assert status(at_risk - timedelta(seconds=1)) == "ON_TRACK"
    assert status(at_risk) == "AT_RISK"
    assert status(due) == "AT_RISK"  # exactly zero left is not overdue yet
    assert status(due + timedelta(seconds=1)) == "OVERDUE"
    assert status(at_risk, paused_at=at_risk) == "PAUSED"
    assert remaining_minutes(cal, due, due) == 0
    assert remaining_minutes(cal, local(2026, 11, 16, 16), due) == -60  # due Monday 15:00
    assert remaining_minutes(cal, local(2026, 11, 12, 9), due) == 24 * 60


async def _create(client, world, priority="HIGH"):
    r = await client.post(
        "/api/v1/requests",
        json={
            "title": "Chiller not cooling",
            "description": "The rooftop chiller runs but the 3rd floor stays warm.",
            "category_id": str(world.category_id),
            "property_id": str(world.property_id),
            "priority": priority,
        },
        headers=world.customer.h(world.org),
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_friday_16_high_request_rolls_over_the_weekend(client, world, monkeypatch):
    monkeypatch.setattr("app.core.clock.utcnow", lambda: local(2026, 11, 13, 16))
    body = await _create(client, world)
    due = datetime.fromisoformat(body["sla"]["due_at"])
    assert due == local(2026, 11, 16, 15)
    assert body["sla"]["budget_minutes"] == 480 and body["sla"]["status"] is not None
    async with AsyncSessionLocal() as db:
        ev = (
            await db.execute(select(SlaEvent).where(SlaEvent.service_request_id == body["id"]))
        ).scalar_one()
    assert ev.kind == SlaEventKind.STARTED and ev.due_at == due and ev.sla_status
    assert ev.occurred_at == local(2026, 11, 13, 16)


async def test_holiday_shifts_the_due_time(client, world, monkeypatch):
    async with AsyncSessionLocal() as db:
        db.add(
            OrganizationHoliday(
                organization_id=world.org, holiday_date=date(2026, 11, 16), name="Day off"
            )
        )
        await db.commit()
    monkeypatch.setattr("app.core.clock.utcnow", lambda: local(2026, 11, 13, 16))
    body = await _create(client, world)
    assert datetime.fromisoformat(body["sla"]["due_at"]) == local(2026, 11, 17, 15)


async def test_priority_change_recomputes_remaining_and_records_snapshot(
    client, world, monkeypatch
):
    monkeypatch.setattr("app.core.clock.utcnow", lambda: local(2026, 11, 12, 9))
    body = await _create(client, world, "HIGH")  # Thu 09:00 + 8 h = Thu 17:00
    assert datetime.fromisoformat(body["sla"]["due_at"]) == local(2026, 11, 12, 17)
    rid = body["id"]

    r = await client.patch(
        f"/api/v1/requests/{rid}/triage",
        json={"priority": "LOW", "reason": "Customer relaxed the deadline"},
        headers=world.dispatcher.h(world.org),
    )
    assert r.status_code == 200, r.text
    # Used working time since creation is real-now based; remaining = 48 h - used, so the new
    # budget is applied and the due time moved forward by days.
    sla = r.json()["sla"]
    assert sla["budget_minutes"] == 48 * 60
    assert datetime.fromisoformat(sla["due_at"]) > local(2026, 11, 12, 17)
    async with AsyncSessionLocal() as db:
        ev = (
            await db.execute(
                select(SlaEvent).where(
                    SlaEvent.service_request_id == rid,
                    SlaEvent.kind == SlaEventKind.PRIORITY_CHANGED,
                )
            )
        ).scalar_one()
    assert ev.data["from"] == "HIGH" and ev.data["to"] == "LOW"
    assert ev.data["budget_minutes"] == 48 * 60 and ev.data["reason"]
    assert ev.due_at == datetime.fromisoformat(sla["due_at"])
    audit = await client.get(
        "/api/v1/audit?action=REQUEST_TRIAGE_UPDATED", headers=world.admin.h(world.org)
    )
    assert "sla_due_at" in str(audit.json()["items"][0]["after"])


async def test_pause_and_resume_write_events_with_snapshots(client, world):
    rid = await make_request_in_state(world.org, world.customer_id, S.TRIAGED)
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        req = (
            await db.execute(select(ServiceRequest).where(ServiceRequest.id == rid))
        ).scalar_one()
        assert sla_clock.pause(db, req, now, "estimate v1 awaiting approval")
        await db.commit()
    detail = await client.get(f"/api/v1/requests/{rid}", headers=world.dispatcher.h(world.org))
    assert detail.json()["sla"]["status"] == "PAUSED"
    assert detail.json()["sla"]["remaining_minutes"] is not None
    async with AsyncSessionLocal() as db:
        req = (
            await db.execute(select(ServiceRequest).where(ServiceRequest.id == rid))
        ).scalar_one()
        assert await sla_clock.resume(db, req, now + timedelta(hours=1), "approved")
        await db.commit()
        events = (
            (
                await db.execute(
                    select(SlaEvent)
                    .where(SlaEvent.service_request_id == rid)
                    .order_by(SlaEvent.occurred_at)
                )
            )
            .scalars()
            .all()
        )
    assert [e.kind for e in events] == [SlaEventKind.PAUSED, SlaEventKind.RESUMED]
    assert events[0].sla_status == "PAUSED" and events[1].sla_status != "PAUSED"
    assert events[1].due_at is not None


async def _overdue(rid, hours):
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ServiceRequest)
            .where(ServiceRequest.id == rid)
            .values(
                sla_due_at=datetime.now(UTC) - timedelta(hours=hours),
                sla_at_risk_at=datetime.now(UTC) - timedelta(hours=hours + 2),
            )
        )
        await db.commit()


async def test_overdue_queue_is_sorted_by_lateness_and_staff_only(client, world):
    a = await make_request_in_state(world.org, world.customer_id, S.TRIAGED, title="Late a-small")
    b = await make_request_in_state(world.org, world.customer_id, S.TRIAGED, title="Late b-large")
    ok = await make_request_in_state(world.org, world.customer_id, S.TRIAGED, title="On time one")
    paused = await make_request_in_state(
        world.org, world.customer_id, S.TRIAGED, title="Paused one"
    )
    await _overdue(a, 1)
    await _overdue(b, 30)
    await _overdue(paused, 5)
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ServiceRequest)
            .where(ServiceRequest.id == paused)
            .values(sla_paused_at=datetime.now(UTC))
        )
        await db.commit()
    r = await client.get("/api/v1/requests/overdue", headers=world.dispatcher.h(world.org))
    assert r.status_code == 200
    items = r.json()["items"]
    assert [i["id"] for i in items] == [str(b), str(a)]  # most late first; ok/paused excluded
    assert all(
        i["sla"]["status"] == "OVERDUE" and i["sla"]["remaining_minutes"] <= 0 for i in items
    )
    assert str(ok) not in [i["id"] for i in items]
    assert (
        await client.get("/api/v1/requests/overdue", headers=world.customer.h(world.org))
    ).status_code == 403


async def test_sla_escalate_as_of_is_idempotent_and_concurrent_safe(client, world):
    rid = await make_request_in_state(world.org, world.customer_id, S.TRIAGED)
    future = datetime.now(UTC) + timedelta(days=3)  # the as-of instant makes it overdue

    async def run(at):
        async with AsyncSessionLocal() as db:
            return await escalate_overdue(db, at)

    assert await run(datetime.now(UTC)) == 0  # not overdue yet
    counts = await asyncio.gather(*(run(future) for _ in range(4)))
    assert sum(counts) == 1
    assert await run(future) == 0
    async with AsyncSessionLocal() as db:
        recipients = (
            (
                await db.execute(
                    select(Notification.recipient_id).where(
                        Notification.service_request_id == rid,
                        Notification.type == NotificationType.SLA_OVERDUE,
                    )
                )
            )
            .scalars()
            .all()
        )
        ev = (
            await db.execute(
                select(SlaEvent).where(
                    SlaEvent.service_request_id == rid, SlaEvent.kind == SlaEventKind.ESCALATED
                )
            )
        ).scalar_one()
        total = (await db.execute(select(func.count()).select_from(Notification))).scalar_one()
    assert len(recipients) == len(set(recipients)) == 2 == total  # admin + dispatcher, once
    assert ev.sla_status == "OVERDUE" and ev.due_at is not None
    assert str(world.customer_id) not in {str(r) for r in recipients}
