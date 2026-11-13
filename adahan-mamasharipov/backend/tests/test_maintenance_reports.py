"""Preventive maintenance generation (PM-01..05) and the reports/audit API (REPORT-01..06)."""

import asyncio
import os
import subprocess
import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update

from app.core.database import AsyncSessionLocal
from app.models import (
    Assignment,
    Estimate,
    InventoryItem,
    MaintenancePlan,
    MaterialUsage,
    RequestStatusHistory,
    ServiceRequest,
    TechnicianProfile,
    TechnicianTimeOff,
)
from app.models.enums import (
    AssetStatus,
    AssignmentStatus,
    EstimateStatus,
    Priority,
    Recurrence,
    RequestStatus,
)
from app.services import maintenance
from tests.factories import (
    build_world,
    make_asset,
    make_category,
    make_request_in_state,
    set_weekly,
)

S = RequestStatus
BISHKEK = ZoneInfo("Asia/Bishkek")


def local(y, m, d, hh=10, mm=0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=BISHKEK).astimezone(UTC)


async def make_plan(
    world,
    *,
    first: date,
    recurrence=Recurrence.WEEKLY,
    active=True,
    asset_status=AssetStatus.ACTIVE,
):
    asset = await make_asset(world.org, world.property_id, status=asset_status)
    async with AsyncSessionLocal() as db:
        plan = MaintenancePlan(
            id=uuid.uuid4(),
            organization_id=world.org,
            asset_id=asset,
            category_id=world.category_id,
            title="Quarterly chiller check",
            description="",
            priority=Priority.HIGH,
            first_date=first,
            recurrence=recurrence,
            is_active=active,
            created_by_id=uuid.UUID(world.admin.user_id),
        )
        db.add(plan)
        await db.commit()
        return plan.id


async def run_generate(as_of: date) -> int:
    async with AsyncSessionLocal() as db:
        return await maintenance.generate(db, as_of)


async def dates_of(plan_id) -> list[date]:
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(ServiceRequest.maintenance_event_date)
            .where(ServiceRequest.maintenance_plan_id == plan_id)
            .order_by(ServiceRequest.maintenance_event_date)
        )
        return [d for d in rows.scalars() if d is not None]


async def test_generation_is_idempotent_and_catches_up_all_due_dates(client, world):
    plan = await make_plan(world, first=date(2026, 11, 2))  # a Monday
    assert await run_generate(date(2026, 11, 16)) == 3  # 2, 9, 16 (as-of inclusive)
    assert await run_generate(date(2026, 11, 16)) == 0
    assert await dates_of(plan) == [date(2026, 11, 2), date(2026, 11, 9), date(2026, 11, 16)]
    assert await run_generate(date(2026, 11, 30)) == 2  # only the new dates
    assert await run_generate(date(2026, 11, 1)) == 0  # before the first date nothing is due


async def test_concurrent_generation_creates_no_duplicates(client, world):
    plan = await make_plan(world, first=date(2026, 10, 5))
    counts = await asyncio.gather(*(run_generate(date(2026, 11, 2)) for _ in range(4)))
    assert sum(counts) == 5  # Oct 5, 12, 19, 26, Nov 2
    assert len(await dates_of(plan)) == 5
    async with AsyncSessionLocal() as db:
        generated = (
            await db.execute(
                select(ServiceRequest).where(ServiceRequest.maintenance_plan_id == plan).limit(1)
            )
        ).scalar_one()
        started = (
            await db.execute(
                select(func.count())
                .select_from(ServiceRequest)
                .where(ServiceRequest.maintenance_plan_id == plan)
            )
        ).scalar_one()
    assert started == 5
    assert generated.status == S.SUBMITTED and generated.sla_budget_minutes == 480
    assert generated.customer_id == uuid.UUID(world.admin.user_id)


async def test_disabled_plan_and_retired_asset_generate_nothing(client, world):
    disabled = await make_plan(world, first=date(2026, 11, 2), active=False)
    retired = await make_plan(world, first=date(2026, 11, 2), asset_status=AssetStatus.RETIRED)
    out_of_service = await make_plan(
        world, first=date(2026, 11, 2), asset_status=AssetStatus.OUT_OF_SERVICE
    )
    assert await run_generate(date(2026, 12, 31)) == 0
    for plan in (disabled, retired, out_of_service):
        assert await dates_of(plan) == []

    # Re-enabling resumes from the due dates (PM-04); the API disables through PATCH.
    r = await client.patch(
        f"/api/v1/maintenance-plans/{disabled}",
        json={"is_active": True},
        headers=world.dispatcher.h(world.org),
    )
    assert r.status_code == 200 and r.json()["is_active"] is True
    assert await run_generate(date(2026, 11, 9)) == 2


async def test_monthly_on_the_31st_uses_the_last_day_of_shorter_months(client, world):
    plan = await make_plan(world, first=date(2026, 1, 31), recurrence=Recurrence.MONTHLY)
    assert await run_generate(date(2026, 4, 30)) == 4
    assert await dates_of(plan) == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]
    assert await run_generate(date(2026, 4, 30)) == 0


async def test_plan_api_shows_next_occurrence_history_and_isolates_organizations(client, world):
    asset = await make_asset(world.org, world.property_id)
    h = world.dispatcher.h(world.org)
    body = {
        "asset_id": str(asset),
        "category_id": str(world.category_id),
        "title": "Weekly pump check",
        "first_date": "2026-11-02",
        "recurrence": "WEEKLY",
    }
    created = await client.post("/api/v1/maintenance-plans", json=body, headers=h)
    assert created.status_code == 201, created.text
    plan = created.json()
    assert plan["next_occurrence"] == "2026-11-02" and plan["last_generated"] is None

    assert await run_generate(date(2026, 11, 9)) == 2
    detail = (await client.get(f"/api/v1/maintenance-plans/{plan['id']}", headers=h)).json()
    assert detail["last_generated"] == "2026-11-09" and detail["next_occurrence"] == "2026-11-16"
    assert [x["occurrence_date"] for x in detail["history"]] == ["2026-11-09", "2026-11-02"]

    retired = await make_asset(world.org, world.property_id, status=AssetStatus.RETIRED)
    bad = await client.post(
        "/api/v1/maintenance-plans", json=body | {"asset_id": str(retired)}, headers=h
    )
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "ASSET_NOT_ACTIVE"
    assert (
        await client.delete(f"/api/v1/maintenance-plans/{plan['id']}", headers=h)
    ).status_code == 409

    other = await build_world(client, "Other")
    assert (
        await client.get(
            f"/api/v1/maintenance-plans/{plan['id']}", headers=other.admin.h(other.org)
        )
    ).status_code == 404
    listed = await client.get("/api/v1/maintenance-plans", headers=other.admin.h(other.org))
    assert listed.json()["total"] == 0


async def test_cli_generate_maintenance_runs_against_the_database(client, world):
    plan = await make_plan(world, first=date(2026, 11, 2))
    env = {**os.environ, "DATABASE_URL": os.environ["TEST_DATABASE_URL"]}
    cmd = [sys.executable, "-m", "app.cli", "generate-maintenance", "--as-of", "2026-11-09"]
    for expected in ("Generated 2", "Generated 0"):
        out = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
        assert out.returncode == 0 and expected in out.stdout, out.stdout + out.stderr
    assert len(await dates_of(plan)) == 2


# ------------------------------------------------------------------------------ reports ------
FROM, TO = "2026-11-02", "2026-11-08"  # Monday .. Sunday


async def build_report_fixture(client, world):
    cat_a, cat_b = world.category_id, await make_category(world.org, "Electrical")
    mk = make_request_in_state
    a1 = await mk(
        world.org,
        world.customer_id,
        S.TRIAGED,
        category_id=cat_a,
        priority=Priority.HIGH,
        created_at=local(2026, 11, 3),
    )
    a2 = await mk(
        world.org,
        world.customer_id,
        S.COMPLETED,
        category_id=cat_a,
        priority=Priority.HIGH,
        created_at=local(2026, 11, 3, 11),
    )
    await mk(
        world.org,
        world.customer_id,
        S.CANCELED,
        category_id=cat_a,
        priority=Priority.LOW,
        created_at=local(2026, 11, 3, 12),
    )
    b1 = await mk(
        world.org,
        world.customer_id,
        S.TRIAGED,
        category_id=cat_b,
        priority=Priority.NORMAL,
        created_at=local(2026, 11, 5),
    )
    outside = await mk(
        world.org, world.customer_id, S.SUBMITTED, category_id=cat_a, created_at=local(2026, 10, 20)
    )
    async with AsyncSessionLocal() as db:
        await db.execute(  # the request outside the period is overdue
            update(ServiceRequest)
            .where(ServiceRequest.id == outside)
            .values(sla_due_at=datetime.now(UTC) - timedelta(hours=5))
        )
        db.add(  # completion on Nov 5 local
            RequestStatusHistory(
                organization_id=world.org,
                service_request_id=a2,
                from_status=S.IN_PROGRESS,
                to_status=S.COMPLETED,
                created_at=local(2026, 11, 5, 15),
            )
        )
        db.add(
            Estimate(
                organization_id=world.org,
                service_request_id=a2,
                version=1,
                status=EstimateStatus.APPROVED,
                labor_minutes=60,
                labor_rate_per_hour_tyiyn=100_000,
                labor_total_tyiyn=100_000,
                materials_total_tyiyn=50_000,
                total_tyiyn=150_000,
                decided_at=local(2026, 11, 4),
            )
        )
        item = InventoryItem(
            id=uuid.uuid4(),
            organization_id=world.org,
            code="PIPE",
            name="Pipe",
            quantity=10,
            unit_price_tyiyn=2_500,
        )
        db.add(item)
        await db.flush()
        db.add(
            MaterialUsage(
                organization_id=world.org,
                client_command_id=uuid.uuid4(),
                service_request_id=a2,
                inventory_item_id=item.id,
                technician_profile_id=world.tech_profile,
                quantity=2,
                unit_price_snapshot_tyiyn=2_500,
                total_tyiyn=5_000,
                used_at=local(2026, 11, 4, 12),
            )
        )
        # tech1: visit Tue Nov 3 10:00-12:00 local; time off all of Wed Nov 4.
        db.add(
            Assignment(
                id=uuid.uuid4(),
                organization_id=world.org,
                service_request_id=a1,
                technician_profile_id=world.tech_profile,
                start_at=local(2026, 11, 3),
                end_at=local(2026, 11, 3, 12),
                timezone="Asia/Bishkek",
                status=AssignmentStatus.SCHEDULED,
            )
        )
        db.add(
            TechnicianTimeOff(
                organization_id=world.org,
                technician_profile_id=world.tech_profile,
                start_at=local(2026, 11, 4, 0),
                end_at=local(2026, 11, 5, 0),
                reason="Leave",
            )
        )
        # tech2 is inactive and must be excluded even though it has availability and a visit.
        await db.execute(
            update(TechnicianProfile)
            .where(TechnicianProfile.id == world.tech2_profile)
            .values(is_active=False)
        )
        db.add(
            Assignment(
                id=uuid.uuid4(),
                organization_id=world.org,
                service_request_id=b1,
                technician_profile_id=world.tech2_profile,
                start_at=local(2026, 11, 3, 14),
                end_at=local(2026, 11, 3, 16),
                timezone="Asia/Bishkek",
                status=AssignmentStatus.SCHEDULED,
            )
        )
        await db.commit()
    await set_weekly(world.org, world.tech_profile)
    await set_weekly(world.org, world.tech2_profile)
    return cat_a, cat_b


async def get(client, world, path, **params):
    r = await client.get(
        f"/api/v1/reports/{path}",
        params={"date_from": FROM, "date_to": TO, **params},
        headers=world.dispatcher.h(world.org),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def test_report_numbers_match_the_fixture(client, world):
    cat_a, cat_b = await build_report_fixture(client, world)

    s = await get(client, world, "summary")
    assert s["created"] == 4
    assert s["by_status"]["TRIAGED"] == 2 and s["by_status"]["COMPLETED"] == 1
    assert s["by_status"]["CANCELED"] == 1 and s["by_status"]["SUBMITTED"] == 0
    assert s["open_now"] == 3  # 2 TRIAGED + the SUBMITTED one outside the period
    assert s["overdue_now"] == 1 and s["completions"] == 1 and s["upcoming_visits"] == 0
    only_b = await get(client, world, "summary", category_id=str(cat_b))
    assert only_b["created"] == 1 and only_b["completions"] == 0

    d = await get(client, world, "daily", date_to=TO, days=7)
    assert [p["date"] for p in d["days"]][0] == "2026-11-02" and len(d["days"]) == 7
    by_day = {p["date"]: (p["created"], p["completed"]) for p in d["days"]}
    assert by_day["2026-11-03"] == (3, 0) and by_day["2026-11-05"] == (1, 1)
    assert sum(c + k for c, k in by_day.values()) == 5  # everything else zero-filled
    default14 = await client.get("/api/v1/reports/daily", headers=world.dispatcher.h(world.org))
    assert len(default14.json()["days"]) == 14

    pr = {b["key"]: b["count"] for b in (await get(client, world, "distribution"))["buckets"]}
    assert pr == {"HIGH": 2, "NORMAL": 1, "LOW": 1}
    cat = await get(client, world, "distribution", by="category")
    assert {b["label"]: b["count"] for b in cat["buckets"]} == {
        "Electrical": 1,
        next(b["label"] for b in cat["buckets"] if b["key"] == str(cat_a)): 3,
    }

    u = await get(client, world, "utilization")
    assert [t["full_name"] for t in u["technicians"]] and len(u["technicians"]) == 1  # tech2 off
    row = u["technicians"][0]
    assert row["technician_id"] == str(world.tech_profile)
    assert (row["scheduled_minutes"], row["available_minutes"]) == (120, 4 * 540)  # Wed off
    assert row["utilization_percent"] == 5.6
    assert (u["scheduled_minutes"], u["available_minutes"], u["utilization_percent"]) == (
        120,
        2160,
        5.6,
    )
    assert u["method"]

    f = await get(client, world, "financials")
    assert f["currency"] == "KGS" and f["approved_estimates_count"] == 1
    assert f["approved_estimates_total_tyiyn"] == 150_000
    assert f["approved_labor_total_tyiyn"] == 100_000
    assert f["approved_materials_total_tyiyn"] == 50_000
    assert f["materials_used_count"] == 1 and f["materials_used_cost_tyiyn"] == 5_000
    assert "revenue" not in " ".join(f)


async def test_empty_period_gives_zero_utilization_without_division_error(client, world):
    await set_weekly(world.org, world.tech_profile)
    u = await get(client, world, "utilization", date_from="2026-11-08", date_to="2026-11-08")
    assert u["available_minutes"] == 0 and u["utilization_percent"] == 0.0  # Sunday
    assert u["technicians"][0]["utilization_percent"] == 0.0
    s = await get(client, world, "summary", date_from="2020-01-01", date_to="2020-01-02")
    assert s["created"] == 0 and s["completions"] == 0
    bad = await client.get(
        "/api/v1/reports/summary",
        params={"date_from": TO, "date_to": FROM},
        headers=world.dispatcher.h(world.org),
    )
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "INVALID_PERIOD"


async def test_reports_and_audit_are_denied_to_other_orgs_and_wrong_roles(client, world):
    await build_report_fixture(client, world)
    other = await build_world(client, "Other")
    paths = ["summary", "daily", "distribution", "utilization", "financials"]
    for p in paths:  # a member of another organization cannot name this organization
        r = await client.get(f"/api/v1/reports/{p}", headers=other.admin.h(world.org))
        assert r.status_code in (403, 404), (p, r.status_code)
        for role in (world.customer, world.tech):
            denied = await client.get(f"/api/v1/reports/{p}", headers=role.h(world.org))
            assert denied.status_code == 403, (p, denied.status_code)
    assert (await client.get("/api/v1/audit", headers=other.admin.h(world.org))).status_code in (
        403,
        404,
    )
    assert (
        await client.get("/api/v1/audit", headers=world.dispatcher.h(world.org))
    ).status_code == 403

    own = (await client.get("/api/v1/reports/summary", headers=other.admin.h(other.org))).json()
    assert own["created"] == 0 and own["open_now"] == 0  # the other org sees none of our data

    feed = await client.get(
        "/api/v1/audit",
        params={"actor_id": world.admin.user_id, "date_from": "2020-01-01", "page_size": 5},
        headers=world.admin.h(world.org),
    )
    assert feed.status_code == 200 and feed.json()["page_size"] == 5
    future = await client.get(
        "/api/v1/audit", params={"date_from": "2999-01-01"}, headers=world.admin.h(world.org)
    )
    assert future.json()["total"] == 0
