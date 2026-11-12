---
name: testing-and-verification
description: Use when writing tests, running checks, creating scripts/smoke.sh or scripts/verify-all.sh, or documenting results in docs/VERIFICATION.md for FixFlow. Ensures tests make real assertions against real PostgreSQL and results are reported honestly.
---

# Testing and verification

## Backend (pytest)
- Use real PostgreSQL through `TEST_DATABASE_URL`; refuse to run if the URL looks like a non-test database. Apply Alembic migrations in test setup, roll back or truncate between tests.
- Must cover: transition permissions, org isolation, estimate versions + approval race, schedule overlap + concurrent assign, idempotency + mismatched payload (409), inventory race, SLA with holidays, maintenance dedup, file access protection.
- Race tests use separate connections and `asyncio.gather`; assert exactly one success.

## Web
Vitest tests with real assertions (a test that cannot fail is forbidden).

## Mobile
`flutter test` for task display, outbox persistence, idempotent retry, conflict.

## scripts/verify-all.sh
```bash
#!/usr/bin/env bash
set -euo pipefail
(cd backend && uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run ty check . && uv run pytest -q)
(cd web && bun install --frozen-lockfile && bun run lint && bun run typecheck && bun run test:ci && bun run build)
(cd mobile && flutter pub get && dart format --output=none --set-exit-if-changed lib test && flutter analyze && flutter test && flutter build apk --debug)
```

## scripts/smoke.sh
Use `curl` against the seeded running system: login -> create request -> triage -> assign -> (as technician) accept/start/complete -> close. Include one expected failure (e.g. cross-org read returns 404/403, or overlapping assign returns 409). `set -euo pipefail`; check HTTP codes explicitly and exit non-zero on any surprise.

## docs/VERIFICATION.md
Record the commands you actually ran, real output summary, and remaining failures. Never claim a check passed if you did not run it.
