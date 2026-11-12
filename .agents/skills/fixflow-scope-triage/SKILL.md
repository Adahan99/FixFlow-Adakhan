---
name: fixflow-scope-triage
description: Use at the start of any FixFlow work session and whenever deciding what to build next. Prioritizes the huge FixFlow requirements for a 72-hour deadline into vertical slices and tracks honest status. Use when the user asks "what next", "plan", "priorities", or when scope feels too big.
---

# FixFlow scope triage

## Goal
Ship a working, honest subset instead of a half-built everything.

## Instructions
1. Always build **vertical slices** (DB migration -> API -> web/Android UI -> test), never a whole layer first.
2. Priority order (stop only when time is out):
   1. Skeleton: `compose.yaml` (db, backend, web), health live/ready, Alembic, seed, auth + org membership.
   2. Multi-tenant isolation (see `multitenant-isolation`).
   3. Ticket lifecycle + audit (E2E-01).
   4. Scheduling with DB exclusion constraint, 409 on conflict (E2E-02).
   5. Inventory atomic decrement + idempotency (E2E-06).
   6. Estimates with versions, blocking start (E2E-03).
   7. Android: login, task list, detail, status, notes/photo, offline outbox (E2E-04/05).
   8. SLA + escalation command, preventive maintenance command.
   9. Dashboards/charts, live updates (SSE), original feature.
   10. Docs, smoke script, video, PR.
3. Keep a file `docs/KNOWN_LIMITATIONS.md` updated **as you go**. Never mark unfinished work as done.
4. Before starting a task, write one line: slice name, files to touch, how it will be verified.
5. After finishing, run the relevant check (test or curl) and state the actual result.
6. If a requirement is too costly, implement the simplest correct version and document the trade-off.

## Do not
- Do not generate large amounts of UI before the API works.
- Do not add libraries that need paid services or secrets.
