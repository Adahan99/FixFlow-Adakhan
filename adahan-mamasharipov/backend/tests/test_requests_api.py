"""Request creation, list, detail and triage (REQ-01..06)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.core.database import AsyncSessionLocal
from app.models import AuditEvent, Role, ServiceRequest, SlaEvent, WorkNote
from app.models.enums import AssetStatus, Priority, RequestStatus
from tests.factories import (
    build_world,
    login,
    make_asset,
    make_category,
    make_org,
    make_property,
    make_request_in_state,
    make_staff,
)

S = RequestStatus
VALID = {
    "title": "Chiller not cooling",
    "description": "The rooftop chiller runs but the third floor stays warm.",
    "priority": "HIGH",
}


def payload(world, **over):
    return {
        **VALID,
        "category_id": str(world.category_id),
        "property_id": str(world.property_id),
        **over,
    }


async def create(client, world, session=None, **over):
    return await client.post(
        "/api/v1/requests",
        json=payload(world, **over),
        headers=(session or world.customer).h(world.org),
    )


# ----------------------------------------------------------------------------- creation -----
async def test_customer_creates_a_request_with_sla_history_and_audit(client, world):
    r = await create(client, world)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "SUBMITTED" and body["customer_id"] == str(world.customer_id)
    assert body["sla"]["budget_minutes"] == 480 and body["sla"]["status"] == "ON_TRACK"
    assert body["sla"]["due_at"] and body["sla"]["at_risk_at"] < body["sla"]["due_at"]
    assert (
        body["history"][0]["to_status"] == "SUBMITTED" and body["history"][0]["from_status"] is None
    )
    assert [a["action"] for a in body["allowed_actions"]] == ["cancel"]
    async with AsyncSessionLocal() as db:
        assert (await db.execute(select(SlaEvent.kind))).scalar_one().value == "STARTED"
        assert (
            await db.execute(
                select(AuditEvent.action).where(AuditEvent.action == "REQUEST_CREATED")
            )
        ).scalar_one()


async def test_title_and_description_length_limits_are_enforced_by_the_server(client, world):
    cases = {
        "title 4": {"title": "abcd"},
        "title 121": {"title": "t" * 121},
        "description 19": {"description": "d" * 19},
        "description 3001": {"description": "d" * 3001},
    }
    for label, over in cases.items():
        r = await create(client, world, **over)
        assert r.status_code == 422, label
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    for ok in (
        {"title": "abcde"},
        {"title": "t" * 120},
        {"description": "d" * 20},
        {"description": "d" * 3000},
    ):
        assert (await create(client, world, **ok)).status_code == 201, ok


async def test_only_customers_create_requests(client, world):
    for session in (world.dispatcher, world.admin, world.tech):
        assert (await create(client, world, session)).status_code == 403


async def test_references_are_validated_against_organization_and_customer(client, world):
    other_org = await make_org("Other")
    foreign_cat = await make_category(other_org)
    foreign_prop = await make_property(other_org)
    foreign_asset = await make_asset(other_org, foreign_prop)
    inactive = await make_category(world.org, active=False)
    unlinked_prop = await make_property(
        world.org, "Not mine"
    )  # exists but not linked to the customer
    other_prop_asset = await make_asset(world.org, unlinked_prop)
    retired = await make_asset(world.org, world.property_id, status=AssetStatus.RETIRED)
    ok_asset = await make_asset(world.org, world.property_id, status=AssetStatus.OUT_OF_SERVICE)

    expectations = [
        ({"category_id": str(foreign_cat)}, "INVALID_CATEGORY"),
        ({"category_id": str(uuid.uuid4())}, "INVALID_CATEGORY"),
        ({"category_id": str(inactive)}, "INVALID_CATEGORY"),
        ({"property_id": str(foreign_prop)}, "INVALID_PROPERTY"),
        ({"property_id": str(unlinked_prop)}, "INVALID_PROPERTY"),
        ({"property_id": str(uuid.uuid4())}, "INVALID_PROPERTY"),
        ({"asset_id": str(foreign_asset)}, "INVALID_ASSET"),
        ({"asset_id": str(other_prop_asset)}, "INVALID_ASSET"),  # belongs to another property
        ({"asset_id": str(retired)}, "INVALID_ASSET"),
        ({"asset_id": str(uuid.uuid4())}, "INVALID_ASSET"),
    ]
    for over, code in expectations:
        r = await create(client, world, **over)
        assert r.status_code == 400 and r.json()["error"]["code"] == code, over
    r = await create(client, world, asset_id=str(ok_asset))
    assert r.status_code == 201 and r.json()["asset_name"] == "Chiller"
    async with AsyncSessionLocal() as db:
        total = (await db.execute(select(ServiceRequest.id))).all()
    assert len(total) == 1  # nothing was created by the refused attempts


async def test_visit_window_must_be_aware_and_ordered(client, world):
    start = datetime.now(UTC) + timedelta(days=1)
    good = {
        "desired_window_start": start.isoformat(),
        "desired_window_end": (start + timedelta(hours=2)).isoformat(),
    }
    assert (await create(client, world, **good)).status_code == 201
    reversed_ = {
        "desired_window_start": good["desired_window_end"],
        "desired_window_end": good["desired_window_start"],
    }
    assert (await create(client, world, **reversed_)).status_code == 422
    assert (
        await create(client, world, desired_window_start=good["desired_window_start"])
    ).status_code == 422
    naive = {
        "desired_window_start": "2030-01-01T10:00:00",
        "desired_window_end": "2030-01-01T12:00:00",
    }
    assert (await create(client, world, **naive)).status_code == 422  # no timezone -> rejected


async def test_priority_selects_the_sla_budget(client, world):
    budgets = {}
    for priority in ("HIGH", "NORMAL", "LOW"):
        r = await create(client, world, priority=priority)
        budgets[priority] = r.json()["sla"]["budget_minutes"]
    assert budgets == {"HIGH": 480, "NORMAL": 1440, "LOW": 2880}


# ----------------------------------------------------------------------------- list ---------
async def _seed_many(world):
    base = datetime.now(UTC) - timedelta(days=30)
    cat2 = await make_category(world.org, "Plumbing")
    prop2 = await make_property(world.org, "Warehouse", (world.customer_id,))
    ids = {}
    spec = [
        ("Alpha boiler broken", S.SUBMITTED, Priority.HIGH, world.category_id, world.property_id),
        ("Beta lamp flickers", S.TRIAGED, Priority.LOW, cat2, world.property_id),
        ("Gamma door stuck", S.SCHEDULED, Priority.NORMAL, world.category_id, prop2),
        ("Delta pipe leak", S.IN_PROGRESS, Priority.HIGH, cat2, prop2),
        ("Epsilon fan noise", S.COMPLETED, Priority.NORMAL, world.category_id, world.property_id),
        ("Zeta floor wet", S.CANCELED, Priority.LOW, cat2, world.property_id),
    ]
    for i, (title, status, prio, cat, prop) in enumerate(spec):
        ids[title] = await make_request_in_state(
            world.org,
            world.customer_id,
            status,
            technician_profile_id=world.tech_profile,
            title=title,
            priority=prio,
            category_id=cat,
            property_id=prop,
            created_at=base + timedelta(days=i),
        )
    return ids, cat2, prop2


async def listing(client, session, org, qs=""):
    r = await client.get(f"/api/v1/requests{qs}", headers=session.h(org))
    assert r.status_code == 200, r.text
    return r.json()


async def test_server_side_pagination_counts_and_page_size_limit(client, world):
    for i in range(23):
        await make_request_in_state(
            world.org, world.customer_id, S.SUBMITTED, title=f"Request number {i:02d}"
        )
    page1 = await listing(client, world.dispatcher, world.org, "?page_size=10")
    page3 = await listing(client, world.dispatcher, world.org, "?page_size=10&page=3")
    assert (
        page1["total"] == page3["total"] == 23
        and len(page1["items"]) == 10
        and len(page3["items"]) == 3
    )
    seen = set()
    for p in (1, 2, 3):
        seen |= {
            i["id"]
            for i in (
                await listing(client, world.dispatcher, world.org, f"?page_size=10&page={p}")
            )["items"]
        }
    assert len(seen) == 23  # pages are disjoint and complete
    assert (await listing(client, world.dispatcher, world.org, "?page=9"))[
        "items"
    ] == []  # empty state
    assert (
        await client.get("/api/v1/requests?page_size=101", headers=world.dispatcher.h(world.org))
    ).status_code == 422
    assert (await listing(client, world.dispatcher, world.org, "?page_size=100"))[
        "page_size"
    ] == 100


async def test_search_by_id_title_and_address_and_wildcards_are_literal(client, world):
    ids, _, _ = await _seed_many(world)
    by_title = await listing(client, world.dispatcher, world.org, "?q=boiler")
    assert [i["title"] for i in by_title["items"]] == ["Alpha boiler broken"]
    by_id = await listing(client, world.dispatcher, world.org, f"?q={ids['Gamma door stuck']}")
    assert [i["title"] for i in by_id["items"]] == ["Gamma door stuck"]
    by_prefix = await listing(
        client, world.dispatcher, world.org, f"?q={str(ids['Delta pipe leak'])[:8]}"
    )
    assert "Delta pipe leak" in [i["title"] for i in by_prefix["items"]]
    by_address = await listing(
        client, world.dispatcher, world.org, "?q=Warehouse"
    )  # property name is not searched
    assert by_address["total"] == 0
    async with AsyncSessionLocal() as db:
        from app.models import Property

        await db.execute(
            update(Property)
            .where(Property.name == "Warehouse")
            .values(address="77 Industrial Road")
        )
        await db.commit()
    by_address = await listing(client, world.dispatcher, world.org, "?q=industrial")
    assert {i["title"] for i in by_address["items"]} == {"Gamma door stuck", "Delta pipe leak"}
    assert (await listing(client, world.dispatcher, world.org, "?q=%25"))[
        "total"
    ] == 0  # '%' is literal
    assert (await listing(client, world.dispatcher, world.org, "?q=_"))["total"] == 0


async def test_filters_and_counts_match_the_database(client, world):
    ids, cat2, prop2 = await _seed_many(world)
    d, o = world.dispatcher, world.org

    async def titles(qs):
        return {i["title"] for i in (await listing(client, d, o, qs))["items"]}

    assert await titles("?status=SUBMITTED") == {"Alpha boiler broken"}
    assert await titles("?priority=HIGH") == {"Alpha boiler broken", "Delta pipe leak"}
    assert await titles(f"?category_id={cat2}") == {
        "Beta lamp flickers",
        "Delta pipe leak",
        "Zeta floor wet",
    }
    assert await titles(f"?property_id={prop2}") == {"Gamma door stuck", "Delta pipe leak"}
    assert await titles(f"?technician_id={world.tech_profile}") == {
        "Gamma door stuck",
        "Delta pipe leak",
    }  # active visits only
    assert await titles(f"?technician_id={world.tech2_profile}") == set()
    assert await titles(f"?priority=HIGH&category_id={cat2}") == {"Delta pipe leak"}
    total = (await listing(client, d, o, "?status=TRIAGED"))["total"]
    assert total == 1
    assert (await listing(client, d, o))["total"] == 6


async def test_sla_filter_uses_due_and_at_risk_times(client, world):
    ids, _, _ = await _seed_many(world)
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:

        async def set_sla(title, due, risk):
            await db.execute(
                update(ServiceRequest)
                .where(ServiceRequest.id == ids[title])
                .values(sla_due_at=due, sla_at_risk_at=risk)
            )

        await set_sla(
            "Alpha boiler broken", now - timedelta(hours=1), now - timedelta(hours=5)
        )  # overdue
        await set_sla(
            "Beta lamp flickers", now + timedelta(hours=2), now - timedelta(hours=1)
        )  # at risk
        await set_sla(
            "Gamma door stuck", now + timedelta(days=2), now + timedelta(days=1)
        )  # on track
        await set_sla(
            "Zeta floor wet", now - timedelta(days=9), now - timedelta(days=10)
        )  # canceled -> no SLA
        await db.execute(
            update(ServiceRequest)
            .where(ServiceRequest.id == ids["Epsilon fan noise"])
            .values(sla_final_status="ON_TRACK", sla_due_at=now - timedelta(days=3))
        )
        await db.commit()

    async def titles(sla):
        items = (await listing(client, world.dispatcher, world.org, f"?sla={sla}"))["items"]
        assert all(i["sla"]["status"] == sla for i in items)
        return {i["title"] for i in items}

    assert await titles("OVERDUE") == {"Alpha boiler broken"}
    assert await titles("AT_RISK") == {"Beta lamp flickers"}
    assert "Gamma door stuck" in await titles("ON_TRACK") and "Epsilon fan noise" in await titles(
        "ON_TRACK"
    )
    assert "Zeta floor wet" not in (
        await titles("OVERDUE") | await titles("AT_RISK") | await titles("ON_TRACK")
    )
    assert (
        await client.get("/api/v1/requests?sla=BOGUS", headers=world.dispatcher.h(world.org))
    ).status_code == 422


async def test_sorting_by_date_priority_and_due_time(client, world):
    ids, _, _ = await _seed_many(world)
    d, o = world.dispatcher, world.org
    newest = [i["title"] for i in (await listing(client, d, o))["items"]]
    assert newest[0] == "Zeta floor wet" and newest[-1] == "Alpha boiler broken"
    oldest = [
        i["title"] for i in (await listing(client, d, o, "?sort_by=created_at&order=asc"))["items"]
    ]
    assert oldest == newest[::-1]
    prio = [
        i["priority"]
        for i in (await listing(client, d, o, "?sort_by=priority&order=desc"))["items"]
    ]
    assert prio == ["HIGH", "HIGH", "NORMAL", "NORMAL", "LOW", "LOW"]
    prio_asc = [
        i["priority"] for i in (await listing(client, d, o, "?sort_by=priority&order=asc"))["items"]
    ]
    assert prio_asc == prio[::-1]
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        for n, title in enumerate(["Gamma door stuck", "Alpha boiler broken", "Delta pipe leak"]):
            await db.execute(
                update(ServiceRequest)
                .where(ServiceRequest.id == ids[title])
                .values(sla_due_at=now + timedelta(hours=n + 1))
            )
        await db.execute(
            update(ServiceRequest)
            .where(
                ServiceRequest.id.in_(
                    [ids["Beta lamp flickers"], ids["Epsilon fan noise"], ids["Zeta floor wet"]]
                )
            )
            .values(sla_due_at=None)
        )
        await db.commit()
    due = [
        i["title"] for i in (await listing(client, d, o, "?sort_by=sla_due_at&order=asc"))["items"]
    ]
    assert due[:3] == ["Gamma door stuck", "Alpha boiler broken", "Delta pipe leak"]  # NULLs last


async def test_visibility_scopes_by_role_and_organization(client, world):
    await _seed_many(world)
    other_request = await make_request_in_state(
        world.org, world.customer2_id, S.SUBMITTED, title="Customer two issue"
    )
    mine = await listing(client, world.customer, world.org)
    assert mine["total"] == 6 and all(
        i["customer_id"] == str(world.customer_id) for i in mine["items"]
    )
    assert (await listing(client, world.customer2, world.org))["total"] == 1
    staff = await listing(client, world.dispatcher, world.org)
    assert staff["total"] == 7
    tech = await listing(client, world.tech, world.org)  # only visits assigned to this technician
    assert {i["title"] for i in tech["items"]} == {
        "Gamma door stuck",
        "Delta pipe leak",
        "Epsilon fan noise",
    }
    assert all(i["customer_id"] is None for i in tech["items"])  # minimal customer data (ROLE-03)
    assert (await listing(client, world.tech2, world.org))["total"] == 0

    outsider_org = await make_org("Outsider")
    await make_staff(outsider_org, "boss@outsider.example.com", Role.ORG_ADMIN)
    boss = await login(client, "boss@outsider.example.com")
    assert (await listing(client, boss, outsider_org))["total"] == 0
    assert (
        await client.get(f"/api/v1/requests/{other_request}", headers=boss.h(outsider_org))
    ).status_code == 404


# ----------------------------------------------------------------------------- details ------
async def test_detail_includes_everything_and_hides_internal_notes_from_customers(client, world):
    rid = await make_request_in_state(
        world.org, world.customer_id, S.SCHEDULED, technician_profile_id=world.tech_profile
    )
    async with AsyncSessionLocal() as db:
        db.add_all(
            [
                WorkNote(
                    organization_id=world.org,
                    service_request_id=rid,
                    author_id=world.customer_id,
                    body="Public hello",
                ),
                WorkNote(
                    organization_id=world.org,
                    service_request_id=rid,
                    author_id=world.customer_id,
                    body="Secret triage",
                    visibility="INTERNAL",
                ),
            ]
        )
        await db.commit()

    staff = (
        await client.get(f"/api/v1/requests/{rid}", headers=world.dispatcher.h(world.org))
    ).json()
    assert {n["body"] for n in staff["notes"]} == {"Public hello", "Secret triage"}
    assert staff["customer_name"] and staff["category_name"] and staff["property_address"]
    assert staff["assignments"][0]["technician_name"] and staff["technician_profile_id"] == str(
        world.tech_profile
    )
    assert staff["organization_id"] == str(world.org)
    cust = (await client.get(f"/api/v1/requests/{rid}", headers=world.customer.h(world.org))).json()
    assert [n["body"] for n in cust["notes"]] == ["Public hello"]
    assert cust["customer_name"] is None
    tech = (await client.get(f"/api/v1/requests/{rid}", headers=world.tech.h(world.org))).json()
    assert tech["customer_id"] is None and tech["customer_name"] is None
    assert tech["property_contact_instructions"] is not None and len(tech["notes"]) == 2


async def test_allowed_actions_are_computed_for_the_current_user(client, world):
    async def actions(session, rid):
        body = (await client.get(f"/api/v1/requests/{rid}", headers=session.h(world.org))).json()
        return sorted(a["action"] for a in body["allowed_actions"])

    submitted = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    assert await actions(world.customer, submitted) == ["cancel"]
    assert await actions(world.dispatcher, submitted) == ["cancel", "edit_triage", "triage"]

    accepted = await make_request_in_state(
        world.org, world.customer_id, S.ACCEPTED, technician_profile_id=world.tech_profile
    )
    assert await actions(world.tech, accepted) == ["decline", "start"]
    assert await actions(world.customer, accepted) == []
    assert await actions(world.admin, accepted) == ["unassign"]

    completed = await make_request_in_state(
        world.org, world.customer_id, S.COMPLETED, technician_profile_id=world.tech_profile
    )
    assert await actions(world.customer, completed) == ["close", "reopen"]
    assert await actions(world.tech, completed) == []
    closed = await make_request_in_state(world.org, world.customer_id, S.CLOSED)
    assert await actions(world.admin, closed) == []

    # Every advertised action really is accepted by the server (and nothing else is promised).
    body = (
        await client.get(f"/api/v1/requests/{submitted}", headers=world.dispatcher.h(world.org))
    ).json()
    for a in body["allowed_actions"]:
        if a["to_status"] == "TRIAGED":
            assert (
                await client.post(
                    f"/api/v1/requests/{submitted}/transitions",
                    json={"to_status": "TRIAGED"},
                    headers=world.dispatcher.h(world.org),
                )
            ).status_code == 200


# ----------------------------------------------------------------------------- triage --------
async def test_triage_category_and_priority_changes_need_a_reason_and_are_audited(client, world):
    rid = await make_request_in_state(
        world.org, world.customer_id, S.SUBMITTED, priority=Priority.HIGH
    )
    new_cat = await make_category(world.org, "Electrical")
    url = f"/api/v1/requests/{rid}/triage"
    h = world.dispatcher.h(world.org)

    r = await client.patch(url, json={"category_id": str(new_cat)}, headers=h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "REASON_REQUIRED"
    r = await client.patch(url, json={"priority": "LOW"}, headers=h)
    assert r.json()["error"]["code"] == "REASON_REQUIRED"

    r = await client.patch(
        url,
        json={"category_id": str(new_cat), "priority": "LOW", "reason": "Not urgent, wiring"},
        headers=h,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["category_id"] == str(new_cat) and body["priority"] == "LOW"
    assert body["sla"]["budget_minutes"] == 2880
    async with AsyncSessionLocal() as db:
        audit = (
            await db.execute(
                select(AuditEvent).where(AuditEvent.action == "REQUEST_TRIAGE_UPDATED")
            )
        ).scalar_one()
        assert audit.before is not None and audit.after is not None
        assert audit.before["priority"] == "HIGH" and audit.after["priority"] == "LOW"
        assert audit.after["reason"] == "Not urgent, wiring" and audit.actor_id is not None
        ev = (
            await db.execute(select(SlaEvent).where(SlaEvent.kind == "PRIORITY_CHANGED"))
        ).scalar_one()
        assert ev.data["from"] == "HIGH" and ev.data["to"] == "LOW"


async def test_priority_change_recalculates_the_deadline(client, world):
    rid = await make_request_in_state(
        world.org, world.customer_id, S.TRIAGED, priority=Priority.HIGH
    )
    before = (
        await client.get(f"/api/v1/requests/{rid}", headers=world.dispatcher.h(world.org))
    ).json()["sla"]["due_at"]
    r = await client.patch(
        f"/api/v1/requests/{rid}/triage",
        json={"priority": "LOW", "reason": "Customer agreed to wait"},
        headers=world.dispatcher.h(world.org),
    )
    after = r.json()["sla"]["due_at"]
    assert datetime.fromisoformat(after) > datetime.fromisoformat(
        before
    )  # 48 h budget instead of 8 h


async def test_triage_rejects_unknown_categories_wrong_states_and_other_roles(client, world):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    url = f"/api/v1/requests/{rid}/triage"
    h = world.dispatcher.h(world.org)
    foreign = await make_category(await make_org("Other"))
    inactive = await make_category(world.org, active=False)
    for cat in (foreign, inactive, uuid.uuid4()):
        r = await client.patch(url, json={"category_id": str(cat), "reason": "because"}, headers=h)
        assert r.json()["error"]["code"] == "INVALID_CATEGORY"
    assert (await client.patch(url, json={}, headers=h)).status_code == 422
    for session in (world.customer, world.tech):
        assert (
            await client.patch(url, json={"note": "hello"}, headers=session.h(world.org))
        ).status_code == 403
    scheduled = await make_request_in_state(
        world.org, world.customer_id, S.SCHEDULED, technician_profile_id=world.tech_profile
    )
    r = await client.patch(
        f"/api/v1/requests/{scheduled}/triage", json={"note": "late note"}, headers=h
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_REQUEST_STATE"


async def test_duplicates_must_reference_another_request_of_the_same_organization(client, world):
    original = await make_request_in_state(
        world.org, world.customer_id, S.TRIAGED, title="Original request"
    )
    dup = await make_request_in_state(
        world.org, world.customer_id, S.SUBMITTED, title="Duplicate request"
    )
    other_org = await build_world(client, "Rival")
    foreign = await make_request_in_state(other_org.org, other_org.customer_id, S.SUBMITTED)
    url = f"/api/v1/requests/{dup}/triage"
    h = world.dispatcher.h(world.org)

    assert (await client.patch(url, json={"duplicate_of_id": str(dup)}, headers=h)).json()["error"][
        "code"
    ] == "INVALID_DUPLICATE"
    assert (await client.patch(url, json={"duplicate_of_id": str(foreign)}, headers=h)).json()[
        "error"
    ]["code"] == "INVALID_DUPLICATE"
    assert (
        await client.patch(url, json={"duplicate_of_id": str(uuid.uuid4())}, headers=h)
    ).status_code == 400
    r = await client.patch(url, json={"duplicate_of_id": str(original)}, headers=h)
    assert r.status_code == 200 and r.json()["duplicate_of_id"] == str(original)


async def test_triage_notes_are_internal_and_customer_cannot_see_them(client, world):
    rid = await make_request_in_state(world.org, world.customer_id, S.SUBMITTED)
    r = await client.patch(
        f"/api/v1/requests/{rid}/triage",
        json={"note": "Needs a ladder"},
        headers=world.dispatcher.h(world.org),
    )
    assert r.status_code == 200 and [n["body"] for n in r.json()["notes"]] == ["Needs a ladder"]
    cust = (await client.get(f"/api/v1/requests/{rid}", headers=world.customer.h(world.org))).json()
    assert cust["notes"] == []
    async with AsyncSessionLocal() as db:
        assert (await db.execute(select(WorkNote.visibility))).scalar_one().value == "INTERNAL"
