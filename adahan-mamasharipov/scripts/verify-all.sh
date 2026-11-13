#!/usr/bin/env bash
# Runs the exact verification commands from QA-05 for backend, web and mobile.
# Stops at the first failure. Requires: uv, bun, flutter, and a PostgreSQL reachable through
# TEST_DATABASE_URL (the database named there is DROPPED and re-created; name must end in _test).
# Start one locally with:  docker compose up -d db
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export TEST_DATABASE_URL="${TEST_DATABASE_URL:-postgresql+asyncpg://${POSTGRES_USER:-fixflow}:${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD (see .env.example)}@localhost:${POSTGRES_PORT:-5432}/fixflow_test}"

echo "=== [1/3] backend ==="
(cd backend && uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run ty check . && uv run pytest -q)

echo "=== [2/3] web ==="
(cd web && bun install --frozen-lockfile && bun run lint && bun run typecheck && bun run test:ci && bun run build)

echo "=== [3/3] mobile ==="
(cd mobile && flutter pub get && dart format --output=none --set-exit-if-changed lib test && flutter analyze && flutter test && flutter build apk --debug)

echo "=== ALL CHECKS PASSED ==="
