import uuid
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select, update

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import AuditEvent, AuthSession, LoginAttempt, Role, User
from app.services.auth import disable_user
from tests.factories import PASSWORD, audit_actions, login, make_member, make_org, make_user

LOGIN = "/api/v1/auth/login"


async def test_login_returns_tokens_and_memberships_and_hashes_with_argon2id(client):
    org = await make_org("Apex")
    uid = await make_user("ann@example.com")
    await make_member(org, uid, Role.DISPATCHER)

    r = await client.post(LOGIN, json={"email": "Ann@Example.com", "password": PASSWORD})

    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 15 * 60
    assert body["memberships"] == [
        {
            "membership_id": body["memberships"][0]["membership_id"],
            "organization_id": str(org),
            "organization_name": "Apex",
            "timezone": "Asia/Bishkek",
            "role": "DISPATCHER",
        }
    ]
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User))).scalar_one()
        assert user.password_hash.startswith("$argon2id$")
        # Only a hash of the refresh token is stored.
        session = (await db.execute(select(AuthSession))).scalar_one()
        assert body["refresh_token"] not in (session.refresh_token_hash or "")
    assert "LOGIN_SUCCEEDED" in await audit_actions()


async def test_wrong_password_and_unknown_user_are_indistinguishable_and_audited(client):
    await make_user("bob@example.com")
    wrong = await client.post(LOGIN, json={"email": "bob@example.com", "password": "nope-nope-1"})
    ghost = await client.post(LOGIN, json={"email": "ghost@example.com", "password": "nope-nope-1"})

    assert wrong.status_code == ghost.status_code == 401
    assert wrong.json()["error"]["code"] == ghost.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert wrong.json()["error"]["message"] == ghost.json()["error"]["message"]
    async with AsyncSessionLocal() as db:
        events = (
            (await db.execute(select(AuditEvent).where(AuditEvent.action == "LOGIN_FAILED")))
            .scalars()
            .all()
        )
    assert len(events) == 2
    assert "nope-nope-1" not in str([e.after for e in events])


async def test_login_is_throttled_in_the_database_after_repeated_failures(client):
    await make_user("carl@example.com")
    await make_user("dora@example.com")
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL):
        r = await client.post(LOGIN, json={"email": "carl@example.com", "password": "bad-bad-bad"})
        assert r.status_code == 401

    blocked = await client.post(
        LOGIN, json={"email": "carl@example.com", "password": "bad-bad-bad"}
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert int(blocked.headers["Retry-After"]) > 0
    # Even the correct password is refused while locked out; other accounts are unaffected.
    assert (
        await client.post(LOGIN, json={"email": "carl@example.com", "password": PASSWORD})
    ).status_code == 429
    assert (
        await client.post(LOGIN, json={"email": "dora@example.com", "password": PASSWORD})
    ).status_code == 200
    # State lives in PostgreSQL (not process memory), so it is shared by all workers.
    async with AsyncSessionLocal() as db:
        rows = (
            (await db.execute(select(LoginAttempt).where(~LoginAttempt.succeeded))).scalars().all()
        )
    assert len(rows) == settings.LOGIN_MAX_FAILURES_PER_EMAIL
    assert "LOGIN_BLOCKED" in await audit_actions()


async def test_successful_login_resets_the_failure_counter(client):
    await make_user("emma@example.com")
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL - 1):
        await client.post(LOGIN, json={"email": "emma@example.com", "password": "bad-bad-bad"})
    assert (
        await client.post(LOGIN, json={"email": "emma@example.com", "password": PASSWORD})
    ).status_code == 200
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL - 1):
        r = await client.post(LOGIN, json={"email": "emma@example.com", "password": "bad-bad-bad"})
        assert r.status_code == 401


async def test_missing_malformed_and_expired_tokens_are_rejected(client):
    await make_user("fay@example.com")
    s = await login(client, "fay@example.com")

    assert (await client.get("/api/v1/me")).status_code == 401
    bad = await client.get("/api/v1/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert bad.json()["error"]["code"] == "INVALID_TOKEN"

    claims = jwt.decode(s.access, settings.SECRET_KEY, algorithms=["HS256"])
    claims["exp"] = datetime.now(UTC) - timedelta(minutes=1)
    expired = jwt.encode(claims, settings.SECRET_KEY, algorithm="HS256")
    r = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "TOKEN_EXPIRED"

    forged = jwt.encode(
        claims | {"exp": datetime.now(UTC) + timedelta(hours=1)}, "other-secret-" * 4
    )
    r = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.json()["error"]["code"] == "INVALID_TOKEN"


async def test_expired_server_session_is_rejected(client):
    await make_user("gus@example.com")
    s = await login(client, "gus@example.com")
    assert (await client.get("/api/v1/me", headers=s.h())).status_code == 200

    async with AsyncSessionLocal() as db:
        await db.execute(
            update(AuthSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await db.commit()
    r = await client.get("/api/v1/me", headers=s.h())
    assert r.status_code == 401 and r.json()["error"]["code"] == "SESSION_INVALID"


async def test_logout_revokes_the_session_for_real(client):
    await make_user("hal@example.com")
    s = await login(client, "hal@example.com")
    other = await login(client, "hal@example.com")  # a second device keeps working

    assert (await client.post("/api/v1/auth/logout", headers=s.h())).status_code == 204

    r = await client.get("/api/v1/me", headers=s.h())
    assert r.status_code == 401 and r.json()["error"]["code"] == "SESSION_INVALID"
    refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": s.refresh})
    assert refresh.status_code == 401
    assert (await client.get("/api/v1/me", headers=other.h())).status_code == 200
    assert "SESSION_REVOKED" in await audit_actions()


async def test_refresh_rotates_tokens_and_detects_reuse(client):
    await make_user("ivy@example.com")
    s = await login(client, "ivy@example.com")

    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": s.refresh})
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != s.refresh
    assert (
        await client.get("/api/v1/me", headers={"Authorization": f"Bearer {new['access_token']}"})
    ).status_code == 200

    # Replaying the old refresh token is treated as theft: the whole session dies.
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": s.refresh})
    assert replay.status_code == 401
    after = await client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {new['access_token']}"}
    )
    assert after.status_code == 401
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": new["refresh_token"]})
    ).status_code == 401


async def test_disabled_user_cannot_login_and_existing_tokens_die(client):
    uid = await make_user("jon@example.com")
    s = await login(client, "jon@example.com")
    assert (await client.get("/api/v1/me", headers=s.h())).status_code == 200

    async with AsyncSessionLocal() as db:
        await disable_user(db, user_id=uid, actor_id=None)
        await db.commit()

    r = await client.get("/api/v1/me", headers=s.h())
    assert r.status_code == 401
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": s.refresh})
    ).status_code == 401
    denied = await client.post(LOGIN, json={"email": "jon@example.com", "password": PASSWORD})
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "ACCOUNT_DISABLED"
    wrong = await client.post(LOGIN, json={"email": "jon@example.com", "password": "bad-bad-bad"})
    assert wrong.status_code == 401  # does not reveal that the account exists/is disabled
    actions = await audit_actions()
    assert "USER_DISABLED" in actions and "SESSIONS_REVOKED" in actions
    assert "LOGIN_DENIED_DISABLED" in actions


async def test_me_lists_memberships_of_every_organization(client):
    a, b = await make_org("A org"), await make_org("B org")
    uid = await make_user("kim@example.com")
    await make_member(a, uid, Role.CUSTOMER)
    await make_member(b, uid, Role.DISPATCHER)
    s = await login(client, "kim@example.com")

    r = await client.get("/api/v1/me", headers=s.h())

    assert r.status_code == 200
    roles = {m["organization_name"]: m["role"] for m in r.json()["memberships"]}
    assert roles == {"A org": "CUSTOMER", "B org": "DISPATCHER"}
    assert r.json()["user"]["email"] == "kim@example.com"
    assert uuid.UUID(r.json()["user"]["id"]) == uid
