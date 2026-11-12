---
name: fastapi-backend-conventions
description: Use when writing FixFlow Python backend code (FastAPI, SQLAlchemy 2.x, Alembic, Pydantic, uv). Covers project layout, error format, money in tyiyn, UTC time, health endpoints, pagination, logging and tooling commands (ruff, ty, pytest).
---

# FastAPI backend conventions

## Layout
`backend/app/{api/v1,core,db,models,schemas,services,domain,cli}`, `backend/alembic/`, `backend/tests/`.
Thin routers -> services (business rules, transactions) -> models. Routers never contain business logic.

## Rules
- Python 3.13, FastAPI, SQLAlchemy 2.x (typed `Mapped[]`), Alembic migrations only (no `create_all` in prod), `uv` for deps, commit `uv.lock`.
- Prefix `/api/v1`. Health: `GET /api/v1/health/live`, `GET /api/v1/health/ready` (runs `SELECT 1`; return 503 if DB down).
- Errors: JSON `{ "error": { "code": "INVALID_TRANSITION", "message": "...", "details": {...}, "request_id": "..." } }`. Use 400/401/403/404/409/422 correctly. Never return 2xx on failure.
- Money: integer tyiyn (1 KGS = 100). Never float. Deterministic rounding via integer arithmetic.
- Time: `timestamptz` in UTC; org timezone for display and business-hour logic.
- Passwords: argon2 (or bcrypt). Tokens/sessions expire and can be revoked. Rate-limit login (DB- or Redis-free: store attempts in the DB so multiple workers share it).
- Pagination: `limit` (max 100) + `offset` or cursor; return `total`. Index org + filter columns.
- Logging: structured, request-id middleware, never log passwords/tokens.
- Uploads: JPEG/PNG/WebP only, 10 MiB max, validate magic bytes and decode with Pillow, cap dimensions, store on a Docker volume with UUID names.
- Live updates: SSE endpoint, authenticated, scoped to org; client refetches canonical state on reconnect.
- Must work with `--workers 2+`: no state in memory.

## Commands (must pass)
```
uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run ty check . && uv run pytest -q
```
Seed and reset commands go in `app/cli` with explicit `--yes` for destructive reset.
