"""Audit trail (ORG-05, LIFE-08, AUTH-05)."""

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.database import AsyncSessionLocal
from app.models import AuditEvent, Organization, Role
from app.services.audit import record_audit
from tests.factories import audit_actions, login, make_org, make_staff


async def test_audit_event_is_committed_or_rolled_back_with_the_change(client):
    org = await make_org("Original")

    async with AsyncSessionLocal() as db:
        row = (await db.execute(select(Organization).where(Organization.id == org))).scalar_one()
        row.name = "Renamed"
        record_audit(
            db,
            action="ORGANIZATION_UPDATED",
            entity_type="Organization",
            entity_id=org,
            organization_id=org,
            before={"name": "Original"},
            after={"name": "Renamed"},
        )
        await db.rollback()  # the change fails -> neither the change nor its audit survive
    async with AsyncSessionLocal() as db:
        unchanged = await db.get(Organization, org)
        assert unchanged is not None and unchanged.name == "Original"
    assert await audit_actions(org) == []

    async with AsyncSessionLocal() as db:
        row = (await db.execute(select(Organization).where(Organization.id == org))).scalar_one()
        row.name = "Renamed"
        record_audit(
            db, action="ORGANIZATION_UPDATED", entity_type="Organization", organization_id=org
        )
        await db.commit()
    assert await audit_actions(org) == ["ORGANIZATION_UPDATED"]


async def test_api_change_writes_actor_time_action_entity_and_safe_before_after(client):
    org = await make_org("Before Name")
    admin_id = await make_staff(org, "admin@example.com", Role.ORG_ADMIN)
    s = await login(client, "admin@example.com")

    r = await client.patch(
        "/api/v1/organization",
        json={"name": "After Name"},
        headers=s.h(org) | {"X-Request-ID": "req-audit-0001"},
    )
    assert r.status_code == 200

    feed = (await client.get("/api/v1/audit?action=ORGANIZATION_UPDATED", headers=s.h(org))).json()
    assert feed["total"] == 1
    ev = feed["items"][0]
    assert ev["actor_id"] == str(admin_id)
    assert ev["entity_type"] == "Organization" and ev["entity_id"] == str(org)
    assert ev["before"] == {"name": "Before Name"} and ev["after"] == {"name": "After Name"}
    assert ev["request_id"] == "req-audit-0001" and ev["created_at"]


async def test_secrets_never_reach_the_audit_log(client):
    org = await make_org()
    async with AsyncSessionLocal() as db:
        record_audit(
            db,
            action="X",
            entity_type="Thing",
            organization_id=org,
            before={"password": "hunter2", "ok": 1},
            after={
                "nested": {"access_token": "tok", "refresh_token": "r"},
                "Authorization": "Bearer z",
            },
        )
        await db.commit()
        ev = (await db.execute(select(AuditEvent))).scalar_one()
    assert ev.before == {"password": "[REDACTED]", "ok": 1}
    assert ev.after == {
        "nested": {"access_token": "[REDACTED]", "refresh_token": "[REDACTED]"},
        "Authorization": "[REDACTED]",
    }


async def test_audit_events_are_append_only_in_the_database(client):
    org = await make_org()
    async with AsyncSessionLocal() as db:
        record_audit(db, action="A", entity_type="T", organization_id=org)
        await db.commit()

    for sql in ("UPDATE audit_events SET action = 'tampered'", "DELETE FROM audit_events"):
        async with AsyncSessionLocal() as db:
            with pytest.raises(DBAPIError, match="append-only"):
                await db.execute(text(sql))
                await db.commit()
    assert await audit_actions() == ["A"]


async def test_audit_api_is_read_only_and_org_scoped(client):
    org = await make_org()
    await make_staff(org, "admin@example.com", Role.ORG_ADMIN)
    s = await login(client, "admin@example.com")
    for method in ("put", "patch", "delete", "post"):
        r = await getattr(client, method)("/api/v1/audit", headers=s.h(org))
        assert r.status_code == 405
    assert (await client.get("/api/v1/audit?page_size=1000", headers=s.h(org))).status_code == 422


async def test_security_events_are_audited(client):
    org = await make_org()
    await make_staff(org, "admin@example.com", Role.ORG_ADMIN)
    await client.post(
        "/api/v1/auth/login", json={"email": "admin@example.com", "password": "wrong-wrong-1"}
    )
    s = await login(client, "admin@example.com")
    await client.post("/api/v1/auth/logout", headers=s.h())

    actions = await audit_actions()
    assert actions.count("LOGIN_FAILED") == 1
    assert {"LOGIN_SUCCEEDED", "SESSION_REVOKED"} <= set(actions)
