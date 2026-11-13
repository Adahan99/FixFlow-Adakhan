import uuid

from sqlalchemy import update

from app.core.database import AsyncSessionLocal
from app.models import Organization, OrganizationMembership, Role
from tests.factories import audit_actions, login, make_member, make_org, make_staff, make_user


async def test_organization_header_is_mandatory_and_validated(client):
    org = await make_org()
    await make_staff(org, "adm@example.com", Role.ORG_ADMIN)
    s = await login(client, "adm@example.com")

    missing = await client.get("/api/v1/organization", headers=s.h())
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "ORGANIZATION_CONTEXT_REQUIRED"
    bad = await client.get("/api/v1/organization", headers=s.h("not-a-uuid"))
    assert bad.json()["error"]["code"] == "INVALID_ORGANIZATION_ID"
    ok = await client.get("/api/v1/organization", headers=s.h(org))
    assert ok.status_code == 200 and ok.json()["id"] == str(org)


async def test_user_in_two_organizations_switches_context_explicitly(client):
    org_a, org_b = await make_org("Org A"), await make_org("Org B")
    uid = await make_user("cross@example.com")
    await make_member(org_a, uid, Role.CUSTOMER)
    await make_member(org_b, uid, Role.DISPATCHER)
    s = await login(client, "cross@example.com")

    as_a = await client.get("/api/v1/organization", headers=s.h(org_a))
    as_b = await client.get("/api/v1/organization", headers=s.h(org_b))
    assert as_a.json()["name"] == "Org A" and as_b.json()["name"] == "Org B"

    # Rights of one organization do not apply in the other (ROLE-02).
    denied = await client.get("/api/v1/members", headers=s.h(org_a))
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "INSUFFICIENT_ROLE"
    allowed = await client.get("/api/v1/members", headers=s.h(org_b))
    assert allowed.status_code == 200 and allowed.json()["total"] == 1
    # The same endpoint answers per the explicitly selected organization only.
    assert (await client.get("/api/v1/categories", headers=s.h(org_a))).status_code == 200


async def test_non_member_and_inactive_membership_and_disabled_org_are_refused(client):
    org, other = await make_org("Mine"), await make_org("Other")
    await make_staff(org, "member@example.com", Role.DISPATCHER)
    s = await login(client, "member@example.com")

    r = await client.get("/api/v1/organization", headers=s.h(other))
    assert r.status_code == 403 and r.json()["error"]["code"] == "NOT_A_MEMBER"
    r = await client.get("/api/v1/organization", headers=s.h(uuid.uuid4()))
    assert r.json()["error"]["code"] == "NOT_A_MEMBER"

    async with AsyncSessionLocal() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(is_active=False))
        await db.commit()
    r = await client.get("/api/v1/organization", headers=s.h(org))
    assert r.json()["error"]["code"] == "ORGANIZATION_DISABLED"

    async with AsyncSessionLocal() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(is_active=True))
        await db.execute(update(OrganizationMembership).values(is_active=False))
        await db.commit()
    r = await client.get("/api/v1/organization", headers=s.h(org))
    assert r.json()["error"]["code"] == "NOT_A_MEMBER"


async def test_role_matrix_is_enforced_on_the_server(client):
    org = await make_org()
    await make_staff(org, "admin@example.com", Role.ORG_ADMIN)
    await make_staff(org, "disp@example.com", Role.DISPATCHER)
    await make_staff(org, "cust@example.com", Role.CUSTOMER)
    await make_staff(org, "tech@example.com", Role.TECHNICIAN)
    admin, disp, cust, tech = [
        await login(client, f"{n}@example.com") for n in ("admin", "disp", "cust", "tech")
    ]
    category = {"name": "HVAC", "standard_duration_minutes": 60}

    assert (
        await client.post("/api/v1/categories", json=category, headers=cust.h(org))
    ).status_code == 403
    assert (
        await client.post("/api/v1/categories", json=category, headers=disp.h(org))
    ).status_code == 403
    assert (
        await client.post("/api/v1/categories", json=category, headers=tech.h(org))
    ).status_code == 403
    assert (
        await client.post("/api/v1/categories", json=category, headers=admin.h(org))
    ).status_code == 201
    assert (await client.get("/api/v1/members", headers=cust.h(org))).status_code == 403
    assert (await client.get("/api/v1/members", headers=disp.h(org))).status_code == 200
    assert (await client.get("/api/v1/audit", headers=disp.h(org))).status_code == 403
    assert (await client.get("/api/v1/audit", headers=admin.h(org))).status_code == 200
    assert (await client.get("/api/v1/properties", headers=tech.h(org))).status_code == 403


async def test_admin_manages_roles_without_global_powers_and_changes_are_audited(client):
    org_a, org_b = await make_org("A"), await make_org("B")
    await make_staff(org_a, "admin-a@example.com", Role.ORG_ADMIN)
    await make_staff(org_b, "admin-b@example.com", Role.ORG_ADMIN)
    uid = await make_staff(org_a, "worker@example.com", Role.DISPATCHER)
    admin_a = await login(client, "admin-a@example.com")
    admin_b = await login(client, "admin-b@example.com")

    members = (await client.get("/api/v1/members", headers=admin_a.h(org_a))).json()["items"]
    worker = next(m for m in members if m["user_id"] == str(uid))

    # An administrator of org B cannot touch org A's staff: it does not even exist for them.
    r = await client.patch(
        f"/api/v1/members/{worker['id']}", json={"role": "ORG_ADMIN"}, headers=admin_b.h(org_b)
    )
    assert r.status_code == 404

    r = await client.patch(
        f"/api/v1/members/{worker['id']}", json={"role": "TECHNICIAN"}, headers=admin_a.h(org_a)
    )
    assert r.status_code == 200 and r.json()["role"] == "TECHNICIAN"
    r = await client.patch(
        f"/api/v1/members/{worker['id']}", json={"is_active": False}, headers=admin_a.h(org_a)
    )
    assert r.json()["is_active"] is False
    actions = await audit_actions(org_a)
    assert "ROLE_CHANGED" in actions and "MEMBERSHIP_DEACTIVATED" in actions

    # The deactivated member immediately loses access to the organization.
    worker_s = await login(client, "worker@example.com")
    assert (await client.get("/api/v1/organization", headers=worker_s.h(org_a))).status_code == 403


async def test_organization_keeps_at_least_one_admin(client):
    org = await make_org()
    await make_staff(org, "only@example.com", Role.ORG_ADMIN)
    s = await login(client, "only@example.com")
    me = (await client.get("/api/v1/members", headers=s.h(org))).json()["items"][0]

    for patch in ({"role": "DISPATCHER"}, {"is_active": False}):
        r = await client.patch(f"/api/v1/members/{me['id']}", json=patch, headers=s.h(org))
        assert r.status_code == 409 and r.json()["error"]["code"] == "LAST_ADMIN"


async def test_adding_members_creates_or_attaches_accounts(client):
    org = await make_org()
    await make_staff(org, "boss@example.com", Role.ORG_ADMIN)
    s = await login(client, "boss@example.com")

    new = await client.post(
        "/api/v1/members",
        json={
            "email": "fresh@example.com",
            "role": "TECHNICIAN",
            "full_name": "Fresh Hire",
            "password": "A-long-passphrase-1",
        },
        headers=s.h(org),
    )
    assert new.status_code == 201 and new.json()["role"] == "TECHNICIAN"
    assert (await login(client, "fresh@example.com", "A-long-passphrase-1")).email
    dup = await client.post(
        "/api/v1/members", json={"email": "fresh@example.com", "role": "CUSTOMER"}, headers=s.h(org)
    )
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "ALREADY_MEMBER"
    incomplete = await client.post(
        "/api/v1/members", json={"email": "who@example.com", "role": "CUSTOMER"}, headers=s.h(org)
    )
    assert incomplete.json()["error"]["code"] == "ACCOUNT_DETAILS_REQUIRED"
    short = await client.post(
        "/api/v1/members",
        json={"email": "x@example.com", "role": "CUSTOMER", "full_name": "Xx", "password": "short"},
        headers=s.h(org),
    )
    assert short.status_code == 422
