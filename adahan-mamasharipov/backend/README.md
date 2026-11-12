# FixFlow backend

FastAPI + SQLAlchemy 2 + PostgreSQL API. See the project-level `README.md` for how to run everything.

    uv sync                      # install (incl. dev tools)
    uv run alembic upgrade head  # apply migrations
    uv run uvicorn app.main:app  # serve on :8000
    uv run ruff check . && uv run ruff format --check . && uv run ty check .
    TEST_DATABASE_URL=postgresql+asyncpg://USER:PASS@localhost:5432/fixflow_test uv run pytest -q
