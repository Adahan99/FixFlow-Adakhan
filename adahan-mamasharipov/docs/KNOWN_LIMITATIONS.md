# Known limitations

Honest status of unfinished or weak areas (DOC-04, SEC-09). This file is rewritten at the end of
every phase; anything not listed as done in `docs/VERIFICATION.md` should be treated as unfinished.

## Open requirements (as of the phase C cleanup)

Done and tested: organization settings, working hours, holidays, skills, categories, properties,
equipment, request creation/list/detail/triage, the lifecycle state machine, image upload/download,
SLA deadlines, technician profiles, availability, assignments, candidates, the technician timeline,
estimates with versions/approval and SLA pause, inventory and material usage, notes, note
attachments, notifications, SLA escalation command, feedback, the request timeline and the SSE
live stream. Still open:

| Area | Status |
| --- | --- |
| Scheduling edge cases | A visit cannot span midnight or the gap between two availability intervals of one day (by design). Reschedule after the technician accepted requires unassigning first. Organization holidays are not applied to technician availability (only to SLA time). |
| Technician self-service | Technicians cannot view or edit their own availability/time off through the API (staff manage it). |
| Materials vs. completion (LIFE-05) | Usage is recorded atomically, but completion still relies on the technician's explicit `materials_confirmed` flag; there is no automatic comparison with estimate lines. |
| Maintenance plans (PM) | Table + uniqueness only; equipment page does not yet show the next planned service (ASSET-05). |
| Reports (REPORT-*) | Not implemented. |
| Live stream (API-06) | Events carry ids only; a client that was disconnected must re-read state (no replay of missed events). A slow client whose 256-event buffer fills silently misses events and must resync. Each worker holds one extra PostgreSQL connection for LISTEN. Not yet consumed by the web or Android clients. |
| SLA escalation scheduling (SLA-06/07) | `python -m app.cli escalate-overdue` must be run by an operator or an OS scheduler; nothing runs it periodically inside compose. |
| Changing working hours or holidays | Existing requests keep the deadline computed at creation. |
| Web screens (WEB-*) | After the cleanup every page calls existing endpoints only, but the web is still minimal: no protected layout or role navigation, no request detail page, no organization switcher after login, no notifications, dashboards or charts. Inventory and maintenance-plan tabs were removed until their API exists. |
| Android app (MOB-*) | Login and the assigned task list (with a cached copy for reading offline) work against the real API. No task detail, status actions, notes, photos, offline outbox delivery or conflict handling yet; `core/sync_queue.dart` is an unused outbox draft kept pending a decision. |
| `flutter build apk --debug` (MOB-10) | Not verified: Android SDK/JDK not installed on the development machine. |
| Seed data (SEED-01..03) | Minimal demo set only; required volumes come later. |

## Security / reliability risks (SEC-09)

1. **`login_attempts` and expired `auth_sessions` rows are never pruned.** Impact: slow table
   growth. Check: `SELECT count(*) FROM login_attempts;`. Status: open (maintenance job planned).
2. **Throttling counts per e-mail and per IP only.** A distributed attacker using many IPs against
   one e-mail is limited by the per-e-mail counter (which also locks the real user out for up to
   15 minutes). Reproduce: 5 wrong passwords for one account → 429 for the correct password too.
   Status: accepted trade-off.
3. **File uploads** are not part of the rebuilt API yet; no orphan-file risk exists until the file
   module is implemented (it must store bytes before inserting metadata and clean up on failure).
4. **Migration at container start**: `docker-entrypoint.sh` runs `alembic upgrade head` in every
   backend container start; two replicas starting simultaneously can race. Status: compose runs a
   single backend service.

## Phase 6

- **Scheduled jobs are CLI-only.** `sla-escalate` and `generate-maintenance` must be run by an
  external scheduler (cron / compose job); the API process does not run them itself.
- **Rework SLA is not tracked** after a request is REOPENED (see PRODUCT_DECISIONS.md).
- **Utilization** ignores travel time; a visit spanning midnight is clipped to the period but
  not split per day.
- `/reports/daily` is limited to 90 days; other report periods to 366 days.

## Phase 7 (web)

- **No date range filter on the requests list**: the API has no created-from/created-to parameters yet, so the table filters by status, priority, category, property, technician and SLA only.
- **Browser E2E is not part of `bun run test:ci`**: component and unit tests run in jsdom; the browser checks (login, 403, estimate approval, Smart assign, org switch, session expiry) were run manually with Playwright against a running stack.
- **Technician role has no web area**: technicians use the mobile app; signing in as a technician shows the 403 page.
- **Schedule** shows 06:00-21:00 in the organization timezone; visits outside that range are not drawn in the Day view (they appear in the Week view).
- **Members have no names on notes**: notes show "You", the customer's name or "Team member" because the API returns author ids only.
- **Visual QA** was done at 1440 and 375 px; 768 and 1024 px were checked through the responsive breakpoints but not screenshot one by one.
