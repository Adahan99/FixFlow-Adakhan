# Known limitations

Honest status of unfinished or weak areas (DOC-04, SEC-09). This file is rewritten at the end of
every phase; anything not listed as done in `docs/VERIFICATION.md` should be treated as unfinished.

## Open requirements (as of the phase C cleanup)

Done and tested: organization settings, working hours, holidays, skills, categories, properties,
equipment, request creation/list/detail/triage, the lifecycle state machine, image upload/download,
SLA deadlines, technician profiles, availability, assignments, candidates and the technician timeline. Still open:

| Area | Status |
| --- | --- |
| Scheduling edge cases | A visit cannot span midnight or the gap between two availability intervals of one day (by design). Reschedule after the technician accepted requires unassigning first. Organization holidays are not applied to technician availability (only to SLA time). |
| Technician self-service | Technicians cannot view or edit their own availability/time off through the API (staff manage it). |
| Estimates, approval, SLA pause (EST, SLA-03) | Tables only; the start-blocking rule (EST-04) is implemented and tested against hand-made rows. |
| Inventory and material usage (INV) | Tables only. The completion check does not verify materials beyond the explicit `materials_confirmed` flag (see PRODUCT_DECISIONS). |
| SLA escalation job/CLI and overdue queue (SLA-06/07) | Not implemented. |
| Maintenance plans (PM) | Table + uniqueness only; equipment page does not yet show the next planned service (ASSET-05). |
| Notes API, notification read/list API (COMM-01..04), timeline (COMM-07) | Notes/notifications are written by lifecycle actions, but there are no endpoints to post notes or list/read notifications; request details already include notes, history and files. |
| Reports, live updates (REPORT, API-06) | Not implemented. |
| Feedback / ratings (WEB-02) | Table only. |
| Changing working hours or holidays | Existing requests keep the deadline computed at creation. |
| Web screens (WEB-*) | After the cleanup every page calls existing endpoints only, but the web is still minimal: no protected layout or role navigation, no request detail page, no organization switcher after login, no notifications, dashboards or charts. Inventory and maintenance-plan tabs were removed until their API exists. |
| Android app (MOB-*) | Login and the assigned task list (with a cached copy for reading offline) work against the real API. No task detail, status actions, notes, photos, offline outbox delivery or conflict handling yet; `core/sync_queue.dart` is an unused outbox draft kept pending a decision. |
| Phase 5 scope | Estimates, inventory/material usage, notes, notification and SSE endpoints are **not implemented** in the code (only tables exist), although earlier planning listed them as done. |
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
