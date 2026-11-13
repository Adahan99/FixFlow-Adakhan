"""Test harness: real PostgreSQL via TEST_DATABASE_URL (QA-07).

The test database is dropped and re-created from Alembic migrations once per session. For safety
the database name must end with ``_test``; the application engine is pointed at it *before* the
app is imported, so the main database can never be touched by the suite.
"""

import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
_raw_url = os.environ.get("TEST_DATABASE_URL")

if not _raw_url:
    pytest.exit(
        "TEST_DATABASE_URL is required, e.g. "
        "postgresql+asyncpg://fixflow:fixflow_dev_password@localhost:5432/fixflow_test",
        returncode=2,
    )

TEST_DATABASE_URL: str = _raw_url
_parsed = urlparse(TEST_DATABASE_URL)
TEST_DB_NAME = _parsed.path.lstrip("/")
if not TEST_DB_NAME.endswith("_test"):
    pytest.exit(
        f"Refusing to run: test database name must end with '_test', got {TEST_DB_NAME!r}", 2
    )

# Must happen before `app` is imported anywhere.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("LOG_LEVEL", "WARNING")


def _sync_dsn(path: str) -> str:
    scheme = _parsed.scheme.split("+")[0]
    return urlunparse(_parsed._replace(scheme=scheme, path=path))


@pytest.fixture(scope="session", autouse=True)
def test_database():
    import psycopg
    from psycopg import sql

    with psycopg.connect(_sync_dsn("/postgres"), autocommit=True) as admin:
        name = sql.Identifier(TEST_DB_NAME)
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.exit(f"alembic upgrade failed:\n{result.stdout}\n{result.stderr}", 2)
    yield TEST_DB_NAME


@pytest.fixture
async def client():
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as ac:
        yield ac


@pytest.fixture(autouse=True)
async def clean_tables(test_database):
    """Every test starts from empty tables (the schema itself comes from the migrations)."""
    from sqlalchemy import text

    import app.models  # noqa: F401
    from app.core.database import Base, engine

    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE TABLE {names} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
async def world(client):
    from tests.factories import build_world

    return await build_world(client)


@pytest.fixture
async def sched(client):
    from tests.factories import build_sched

    return await build_sched(client)
