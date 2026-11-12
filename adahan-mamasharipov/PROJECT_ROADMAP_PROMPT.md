# FixFlow 2.0 — AI Master Prompt, Status Tracker & Execution Roadmap

> **INSTRUCTION FOR ANY AI ASSISTANT WORKING ON THIS REPO:**
> 1. You are continuing development of **FixFlow 2.0** (a Multi-Tenant Field Service Management platform) for the official competition.
> 2. **Strict Repository Boundary**: All source code, configs, tests, and documentation must reside exclusively inside the folder `adahan-mamasharipov/`. Never modify files outside this directory or in other participant folders.
> 3. **Non-Negotiable Architecture Invariants**:
>    - **Multi-Tenancy**: Every protected endpoint requires `X-Organization-ID` header and verifies server-side membership (`OrganizationMembership`). No cross-org queries or leaks.
>    - **Money**: All monetary amounts are integers in **tyiyn** (1 KGS = 100 tyiyn). Floating-point `float` is strictly forbidden for currency.
>    - **Timestamps**: All timestamps stored in UTC; displayed in org IANA timezone (default `Asia/Bishkek`).
>    - **Concurrency**: Scheduling overlap prevention must use PostgreSQL exclusion constraints (`btree_gist`), NOT in-memory locks. Inventory deductions must enforce `quantity >= 0` atomically and idempotently via `client_command_id`.
> 4. **Verification Rule for AI**: **Even if an item is marked as completed `[x]`, you MUST sanity-check and verify that the corresponding code, migration, or endpoint actually exists, has valid syntax, and passes tests before building dependent features.**

---

<!-- ================================================================= -->
<!-- DEADLINES FOR USER (Bishkek Time UTC+06:00):                     -->
<!-- Phase 0 & 1: Finish by Friday 13 Nov 12:00 (Noon)               -->
<!-- Phase 2 & 3: Finish by Friday 13 Nov 20:00 (Evening)            -->
<!-- Phase 4 & 5: Finish by Saturday 14 Nov 10:00 (Morning)          -->
<!-- Phase 6 & 7: Finish by Saturday 14 Nov 22:00 (Night)            -->
<!-- Phase 8 & 9: Finish by Sunday 15 Nov 12:00 (Noon)               -->
<!-- Video Demo: Record & upload by Sunday 15 Nov 16:00              -->
<!-- Repo PR Submission Window: Sunday 15 Nov 16:00 - 18:00 (HARD)   -->
<!-- ================================================================= -->

---

## Progress Checklist & Roadmap

### Phase 0: Project Scaffolding & Core Architecture
<!-- USER DEADLINE: Complete by Thursday 12 Nov 20:00 [DONE] -->
- [x] Monorepo directory structure established in `adahan-mamasharipov/` (DEL-02, DEL-04).
- [x] Single `compose.yaml` in root orchestrating `db` (Postgres 17), `backend` (FastAPI), and `web` (Next.js 16).
- [x] Initialized Git repository with clean commit history (SUBMIT-02).
- [x] Extracted and installed all 10 competition skills into `.agents/skills/`.
- [x] Declared all 22 domain models in SQLAlchemy 2.0 (DATA-01).
- [x] Created baseline Alembic migration `001_initial_schema.py` and deterministic `seed_data.py` (SEED-01..04).
- [x] Prepared verification scripts `verify-all.sh` and `smoke.sh`.
- [x] Created all mandatory documentation templates in `docs/` (DOC-01..07).

---

### Phase 1: Database Connection & Seed Validation
<!-- USER DEADLINE: Complete by Friday 13 Nov 02:00 (Night) -->
> *Current Active Task!*
- [ ] Connect backend to live PostgreSQL database (Supabase Connection Pooler or local instance).
- [ ] Run Alembic migrations: `uv run alembic upgrade head`.
- [ ] Execute deterministic seed: `uv run python -m app.seed.seed_data`.
- [ ] Verify readiness endpoint `GET /api/v1/health/ready` returns HTTP 200 with `database: connected`.

---

### Phase 2: PostgreSQL Concurrency & Exclusion Constraints
<!-- USER DEADLINE: Complete by Friday 13 Nov 10:00 (Morning) [IN PROGRESS] -->
- [x] Enable `btree_gist` extension in PostgreSQL migration (`001_initial_schema.py`).
- [x] Add `EXCLUDE USING gist` constraint on `Assignment` table to prevent overlapping `[start_at, end_at)` for active statuses (`SCHEDULED`, `ACCEPTED`, `IN_PROGRESS`, `BLOCKED`) (SCHED-03, SCHED-04).
- [x] Add check constraint `end_at > start_at AND end_at - start_at >= interval '30 minutes'`.
- [x] Catch SQLSTATE `23P01` in FastAPI exception handler and return `HTTP 409 Conflict` (SCHEDULE_CONFLICT).
- [x] Implement standardized JSON error format `{ "error": { "code", "message", "details", "request_id" } }`.
- [x] Implement idempotency token payload hashing (`payload_hash`) with 409 `IDEMPOTENCY_PAYLOAD_MISMATCH` protection (API-03, INV-05).
- [x] Add authenticated Server-Sent Events (SSE) live updates stream at `/api/v1/events` (API-06).
- [x] Write domain test suite `test_domain_rules.py` covering working-hour SLA calculations, holidays, and idempotency hashes.

---

### Phase 3: Vertical Slice 1 — Request Intake & Dispatcher Triage
<!-- USER DEADLINE: Complete by Friday 13 Nov 16:00 (Afternoon) [COMPLETED] -->
- [x] Customer Web Form: Create request with validation (title 5–120 chars, desc 20–3000 chars, category, property, priority, image upload up to 3 files) (REQ-01, REQ-02).
- [x] Dispatcher Triage Screen: View pending requests, change priority/category with reason, mark duplicate linking to parent ticket, add triage notes (REQ-03).
- [x] Lifecycle State Machine enforcement: `SUBMITTED -> TRIAGED` with audit event logging (LIFE-01, LIFE-08).
- [x] Multi-tenancy check: Customer cannot view other customers' requests; users cannot access other orgs (ROLE-03, SEC-01).

---

### Phase 4: Scheduling Timeline & Technician Assignment
<!-- USER DEADLINE: Complete by Friday 13 Nov 22:00 (Night) [IN PROGRESS] -->
- [x] Candidate Recommendation: Filter technicians possessing all required category skills, check active status, and evaluate weekly availability intervals (SCHED-01, SCHED-05).
- [x] Dispatcher Calendar/Timeline UI: Day and week view displaying technician workload blocks and status colors (SCHED-07).
- [x] Atomic Assignment Creation: Atomically set request status to `SCHEDULED`, create assignment record, and fire assignment notification (SCHED-05, COMM-03).
- [ ] Technician Rejection Flow: Assigned technician can reject prior to start; system frees slot and reverts status to `TRIAGED` (LIFE-03).

---

### Phase 5: Warehouse & Material Deductions
<!-- USER DEADLINE: Complete by Saturday 14 Nov 06:00 (Early Morning) [IN PROGRESS] -->
- [x] Admin Inventory Management UI: Item code, name, unit, quantity, restock threshold, price in tyiyn (INV-01).
- [x] Low-stock view / alerts (`quantity <= reorder_threshold`) (INV-06).
- [x] Material Usage Deduction: Atomic decrement of stock with row-level lock (`SELECT ... FOR UPDATE`), snapshot price in tyiyn, reject if insufficient balance (`409 Conflict`) (INV-03, INV-04).
- [x] Idempotent Command Replay: Re-sending identical `client_command_id` returns existing deduction without double-decrementing (INV-05).

---

### Phase 6: SLA Engine, Pause & Estimates Approval
<!-- USER DEADLINE: Complete by Saturday 14 Nov 14:00 (Afternoon) -->
- [ ] SLA Calendar Calculator: HIGH (8h), NORMAL (24h), LOW (48h) calculated strictly within working hours (Mon–Fri 09:00–18:00) excluding weekends and holidays (SLA-01, SLA-02).
- [ ] Estimates Module: Labor minutes, hourly rate, material lines, total in tyiyn (EST-01).
- [ ] Estimate Pause: Setting estimate to `AWAITING_APPROVAL` pauses SLA countdown; resuming on customer decision (SLA-03).
- [ ] Customer Approval / Rejection: Rejection requires mandatory reason. Starting work (`IN_PROGRESS`) is blocked until estimate is `APPROVED` (EST-03, EST-04).
- [ ] SLA Overdue Scanner & Escalation: Identify overdue tickets and fire single escalation notification without duplicate spam (SLA-06, SLA-07).

---

### Phase 7: Flutter Mobile Android App & Offline Queue
<!-- USER DEADLINE: Complete by Saturday 14 Nov 22:00 (Night) -->
- [ ] Technician Authentication & Assignment List: Displays assigned tasks with full customer/property context (MOB-01, MOB-02).
- [ ] Offline Storage: Cache assigned tasks locally so technician can read them without network (MOB-04).
- [ ] Offline Outbox Queue: Allow technician to write notes and take completion photos offline (`Pending sync` badge, queue timestamp, retry/delete) (MOB-05).
- [ ] Online Sync Replay: On reconnect, dispatch queued actions with stable `client_command_id` tokens (MOB-06).
- [ ] Online-Only Enforcements: Status transitions (`IN_PROGRESS`, `COMPLETED`), estimate approval checks, and warehouse deductions disabled offline with clear warning (MOB-08).
- [ ] Android APK Build: Verify `flutter build apk --debug` generates installable APK (MOB-10).

---

### Phase 8: Original Feature (WEB-09) & Reports Dashboard
<!-- USER DEADLINE: Complete by Sunday 15 Nov 06:00 (Morning) -->
- [ ] Original Feature Implementation: Smart Technician Dispatch Scoring Assistant (balances technician workload %, skill matches, and travel proximity). Documented in `docs/PRODUCT_DECISIONS.md`.
- [ ] Management Reports Dashboard: Ticket status breakdown, 14-day creation vs completion chart, technician utilization % formula, total approved estimates in tyiyn, and material costs (REPORT-01..05).
- [ ] Audit Trail Viewer: Immutable audit log displaying author, timestamp, action, target, and before/after diffs (ORG-05).

---

### Phase 9: Automated Verification & Documentation Freeze
<!-- USER DEADLINE: Complete by Sunday 15 Nov 12:00 (Noon) -->
- [ ] Run Backend tests: `cd backend && uv run pytest -q`.
- [ ] Run Web checks: `cd web && bun run lint && bun run typecheck && bun run test:ci && bun run build`.
- [ ] Run Mobile checks: `cd mobile && flutter analyze && flutter test`.
- [ ] Run `./scripts/verify-all.sh` and `./scripts/smoke.sh` — must exit with 0 errors.
- [ ] Finalize all markdown documents in `docs/` (`ARCHITECTURE.md`, `API.md`, `PRODUCT_DECISIONS.md`, `KNOWN_LIMITATIONS.md`, `VERIFICATION.md`, `AI_USAGE.md`).
- [ ] Update `README.md` with final tested versions, ports, demo accounts, and APK path.

---

### Phase 10: Demo Video & Final Submission
<!-- USER DEADLINE: Complete by Sunday 15 Nov 18:00 (SHARP) -->
<!-- 14:00 - 16:00: Record ~5-min video showing web request, dispatch, mobile actions, offline sync, conflict handling, original feature, test suite run. Upload to YouTube as Unlisted. -->
<!-- 16:00: Repository opens. Accept GitHub invite. -->
<!-- 16:00 - 17:30: Create branch `submission/adahan-mamasharipov`, push directory, open PR to `main` titled `FixFlow: Adahan Mamasharipov`. -->
- [ ] YouTube video URL placed at the very top of `adahan-mamasharipov/README.md` (DEL-05, README-03).
- [ ] Branch `submission/adahan-mamasharipov` created and pushed.
- [ ] Non-draft Pull Request opened to `main` before 18:00 Asia/Bishkek (DEL-06, DEL-07).

