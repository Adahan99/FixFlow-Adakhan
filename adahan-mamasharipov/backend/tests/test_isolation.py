"""Organization isolation (PROD-03, ROLE-03, SEC-01): org B can never reach org A's data."""

import uuid

from app.models import Role
from tests.factories import login, make_member, make_org, make_property, make_staff, make_user


async def _two_orgs(client):
    org_a, org_b = await make_org("Org A"), await make_org("Org B")
    admin_a = await make_staff(org_a, "admin-a@example.com", Role.ORG_ADMIN)
    cust_a = await make_staff(org_a, "cust-a@example.com", Role.CUSTOMER)
    await make_staff(org_b, "admin-b@example.com", Role.ORG_ADMIN)
    return (
        org_a,
        org_b,
        admin_a,
        cust_a,
        await login(client, "admin-a@example.com"),
        await login(client, "admin-b@example.com"),
    )


async def test_org_b_user_cannot_read_org_a_resources(client):
    org_a, org_b, _, cust_a, admin_a, admin_b = await _two_orgs(client)
    created = await client.post(
        "/api/v1/properties",
        json={"name": "Secret Plant", "address": "Hidden Road 1", "customer_ids": [str(cust_a)]},
        headers=admin_a.h(org_a),
    )
    assert created.status_code == 201
    prop_id = created.json()["id"]
    await client.post("/api/v1/categories", json={"name": "A-only"}, headers=admin_a.h(org_a))

    # Using org B's own context: the id is simply unknown -> 404, nothing leaks.
    r = await client.get(f"/api/v1/properties/{prop_id}", headers=admin_b.h(org_b))
    assert r.status_code == 404 and "Secret" not in r.text
    assert (await client.get("/api/v1/properties", headers=admin_b.h(org_b))).json()["total"] == 0
    assert (await client.get("/api/v1/categories", headers=admin_b.h(org_b))).json()["total"] == 0
    # Claiming org A's context without membership is refused outright.
    r = await client.get(f"/api/v1/properties/{prop_id}", headers=admin_b.h(org_a))
    assert r.status_code == 403
    assert (await client.get("/api/v1/audit", headers=admin_b.h(org_a))).status_code == 403
    assert (await client.get("/api/v1/members", headers=admin_b.h(org_a))).status_code == 403
    # Org B's audit feed contains none of org A's events.
    audit_b = (await client.get("/api/v1/audit", headers=admin_b.h(org_b))).json()
    assert audit_b["total"] == 0


async def test_org_a_ids_cannot_be_smuggled_into_org_b_commands(client):
    org_a, org_b, _, cust_a, _, admin_b = await _two_orgs(client)
    r = await client.post(
        "/api/v1/properties",
        json={"name": "Bees Knees", "address": "Some Street 2", "customer_ids": [str(cust_a)]},
        headers=admin_b.h(org_b),
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_CUSTOMER"
    # Unknown member id from another org behaves like a missing one.
    other = (
        await client.get(
            "/api/v1/members", headers=(await login(client, "admin-a@example.com")).h(org_a)
        )
    ).json()
    foreign_member = other["items"][0]["id"]
    r = await client.patch(
        f"/api/v1/members/{foreign_member}", json={"is_active": False}, headers=admin_b.h(org_b)
    )
    assert r.status_code == 404


async def test_customer_sees_only_properties_linked_to_them(client):
    org = await make_org()
    await make_staff(org, "boss@example.com", Role.ORG_ADMIN)
    me = await make_staff(org, "me@example.com", Role.CUSTOMER)
    someone = await make_staff(org, "someone@example.com", Role.CUSTOMER)
    mine = await make_property(org, "Mine", (me,))
    theirs = await make_property(org, "Theirs", (someone,))
    await make_property(org, "Nobody's")
    s = await login(client, "me@example.com")

    listing = (await client.get("/api/v1/properties", headers=s.h(org))).json()
    assert [p["id"] for p in listing["items"]] == [str(mine)]
    assert (await client.get(f"/api/v1/properties/{mine}", headers=s.h(org))).status_code == 200
    r = await client.get(f"/api/v1/properties/{theirs}", headers=s.h(org))
    assert r.status_code == 404  # same answer as for a non-existent id
    assert (
        await client.get(f"/api/v1/properties/{uuid.uuid4()}", headers=s.h(org))
    ).status_code == 404

    boss = await login(client, "boss@example.com")
    assert (await client.get("/api/v1/properties", headers=boss.h(org))).json()["total"] == 3


async def test_same_user_gets_different_data_per_selected_organization(client):
    org_a, org_b = await make_org("A"), await make_org("B")
    uid = await make_user("both@example.com")
    await make_member(org_a, uid, Role.CUSTOMER)
    await make_member(org_b, uid, Role.CUSTOMER)
    in_a = await make_property(org_a, "In A", (uid,))
    in_b = await make_property(org_b, "In B", (uid,))
    s = await login(client, "both@example.com")

    list_a = (await client.get("/api/v1/properties", headers=s.h(org_a))).json()["items"]
    list_b = (await client.get("/api/v1/properties", headers=s.h(org_b))).json()["items"]
    assert [p["id"] for p in list_a] == [str(in_a)]
    assert [p["id"] for p in list_b] == [str(in_b)]
    assert (await client.get(f"/api/v1/properties/{in_a}", headers=s.h(org_b))).status_code == 404


async def test_pagination_is_server_side_and_bounded(client):
    org = await make_org()
    await make_staff(org, "boss@example.com", Role.ORG_ADMIN)
    for i in range(5):
        await make_property(org, f"P{i}")
    s = await login(client, "boss@example.com")

    page = (await client.get("/api/v1/properties?page=2&page_size=2", headers=s.h(org))).json()
    assert page["total"] == 5 and len(page["items"]) == 2 and page["page"] == 2
    assert (
        await client.get("/api/v1/properties?page_size=101", headers=s.h(org))
    ).status_code == 422
    assert (await client.get("/api/v1/properties?page=0", headers=s.h(org))).status_code == 422
