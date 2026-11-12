import uuid

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.database import engine
from app.core.errors import register_exception_handlers
from app.core.exceptions import ConflictError
from app.core.middleware import RequestContextMiddleware


def assert_error_shape(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error", "request_id"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code
    assert body["request_id"] == response.headers["X-Request-ID"]
    return body


async def test_unknown_route_uses_unified_404(client):
    assert_error_shape(await client.get("/api/v1/does-not-exist"), 404, "NOT_FOUND")


async def test_missing_token_is_401(client):
    r = await client.get("/api/v1/requests")
    assert_error_shape(r, 401, "UNAUTHENTICATED")


async def test_validation_error_is_422_with_field_details(client):
    r = await client.post("/api/v1/auth/login", json={"email": "not-an-email"})
    body = assert_error_shape(r, 422, "VALIDATION_ERROR")
    fields = {d["field"] for d in body["error"]["details"]}
    assert "body.email" in fields and "body.password" in fields


async def test_wrong_credentials_are_401(client):
    r = await client.post(
        "/api/v1/auth/login", json={"email": "ghost@example.com", "password": "Wrong-pass-1"}
    )
    assert_error_shape(r, 401, "UNAUTHENTICATED")


async def test_request_id_is_echoed_or_generated(client):
    r = await client.get("/api/v1/health/live", headers={"X-Request-ID": "trace-abc-12345"})
    assert r.headers["X-Request-ID"] == "trace-abc-12345"
    r = await client.get("/api/v1/health/live", headers={"X-Request-ID": "bad id with spaces!"})
    assert r.headers["X-Request-ID"] != "bad id with spaces!"
    uuid.UUID(r.headers["X-Request-ID"])


async def test_cors_allows_only_configured_origins(client):
    ok = await client.options(
        "/api/v1/health/live",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    bad = await client.options(
        "/api/v1/health/live",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad.headers


def _mini_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret internals password=hunter2")

    @app.get("/conflict")
    async def conflict():
        raise ConflictError("state changed", code="STATE_CONFLICT", details={"k": 1})

    @app.get("/fk")
    async def fk():
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO organization_memberships "
                    "(id, organization_id, user_id, role, is_active, created_at, updated_at) "
                    "VALUES (:i, :o, :u, 'ADMIN', true, now(), now())"
                ),
                {"i": uuid.uuid4(), "o": uuid.uuid4(), "u": uuid.uuid4()},
            )

    @app.get("/dup")
    async def dup():
        org_id = uuid.uuid4()
        async with engine.begin() as conn:
            for _ in range(2):
                await conn.execute(
                    text(
                        "INSERT INTO organizations (id, name, timezone, business_hours, holidays,"
                        " is_active, created_at, updated_at) VALUES (:i, 'x', 'Asia/Bishkek',"
                        " '{}', '[]', true, now(), now())"
                    ),
                    {"i": org_id},
                )

    return app


async def _get(path):
    transport = ASGITransport(app=_mini_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://t") as c:
        return await c.get(path)


async def test_unhandled_exception_is_500_without_leaking_details():
    r = await _get("/boom")
    body = assert_error_shape(r, 500, "INTERNAL_ERROR")
    assert "hunter2" not in r.text and "RuntimeError" not in r.text
    assert body["error"]["details"] == {}


async def test_domain_conflict_is_409_with_details():
    body = assert_error_shape(await _get("/conflict"), 409, "STATE_CONFLICT")
    assert body["error"]["details"] == {"k": 1}


async def test_postgres_integrity_errors_map_to_4xx():
    assert_error_shape(await _get("/fk"), 422, "INVALID_REFERENCE")
    assert_error_shape(await _get("/dup"), 409, "DUPLICATE_RESOURCE")
