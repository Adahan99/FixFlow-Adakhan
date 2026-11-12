from sqlalchemy.ext.asyncio import create_async_engine

from app.api.v1 import health


async def test_live_is_always_200(client):
    r = await client.get("/api/v1/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "alive"}


async def test_ready_runs_select_1_against_postgres(client):
    r = await client.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready", "database": "connected"}


async def test_ready_returns_503_when_database_is_down(client, monkeypatch):
    dead = create_async_engine(
        "postgresql+asyncpg://nobody:nopass@127.0.0.1:1/none", connect_args={"timeout": 1}
    )
    monkeypatch.setattr(health, "engine", dead)
    try:
        r = await client.get("/api/v1/health/ready")
    finally:
        await dead.dispose()
    assert r.status_code == 503
    body = r.json()
    assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
    # No driver text / credentials / host leaks into the response (SEC-06).
    assert "nopass" not in r.text and "127.0.0.1" not in r.text
    # Liveness must stay green while the database is down.
    assert (await client.get("/api/v1/health/live")).status_code == 200
