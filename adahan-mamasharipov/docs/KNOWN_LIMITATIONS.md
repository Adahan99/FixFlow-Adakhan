# Known limitations

Honest list of what is simplified, not done, or weak (DOC-04, SEC-09). What was verified, and how, is
in [VERIFICATION.md](VERIFICATION.md).

## Product and behaviour

| Area | Limitation |
| --- | --- |
| Android app | Android only (no iOS). Accept, decline, start, block/resume, complete, materials and **On my way** need a connection by design; only notes and photos are queued offline, and only for jobs that were already loaded. |
| Updates on the phone | Live updates (SSE with 30 s polling fallback) work while the app is open. There are no push notifications (no Firebase by requirement), so a closed app learns about new jobs when it is opened. |
| On my way | The ETA is what the technician selects; no GPS or automatic update, and the event is not part of the request timeline. |
| Scheduling | A visit cannot span midnight or the gap between two availability intervals of one day. Rescheduling after the technician accepted requires unassigning first. Organization holidays are applied to SLA time but not to technician availability. |
| Materials vs. completion (LIFE-05) | Usage is recorded atomically, but completion relies on the technician's explicit `materials_confirmed` flag; there is no automatic comparison with estimate lines. |
| Scheduled jobs | `sla-escalate` and `generate-maintenance` are CLI commands (`python -m app.cli ...`); nothing runs them periodically inside Docker Compose, an operator or OS scheduler must. |
| SLA | Existing requests keep the deadline computed at creation when working hours or holidays change. Rework time after REOPENED is not tracked as a separate SLA. |
| Reports | Utilization ignores travel time, and a visit spanning midnight is clipped to the period, not split per day. `/reports/daily` is limited to 90 days, other periods to 366. |
| Live stream (API-06) | Events carry ids only; a client that was disconnected re-reads the state (no replay). A slow client whose 256-event buffer fills misses events and must resync. Each worker holds one extra PostgreSQL connection for LISTEN. |

## Web

- The technician role has no web area (technicians use the app); signing in as a technician shows the 403 page.
- No date-range filter on the requests list (the API has no created-from/created-to parameters).
- The schedule's day view draws 06:00-21:00 in the organization time zone; visits outside that range appear in the week view.
- Notes show "You", the customer's name or "Team member": the API returns author ids only.
- Browser end-to-end checks were run manually and are not part of `bun run test:ci` (jsdom component and unit tests only).

## Demo data

The seed creates users, catalog, skills, availability and stock, and a month of demo history for
**Apex Facility Services** only (Prime Tech Maintenance has no demo requests). Demo requests are
created through the real API and then back-dated with SQL so reports are not empty; this is for
demonstration only and runs once (it is skipped when the organization already has requests).

## Build and tests

- `flutter run` (debug build) was verified on physical Android phones. The standalone
  `flutter build apk --debug` command was not run in the final environment. The NDK version is pinned in
  `mobile/android/app/build.gradle.kts`; change it to the version installed on your machine if Gradle
  reports a missing NDK.
- `tests/test_lifecycle_race.py::test_concurrent_completion_has_exactly_one_set_of_side_effects`
  (six simultaneous completions) is timing-sensitive: it failed once on a heavily loaded machine (one
  of the losing requests got 403 instead of 409) and passes when the machine is idle.

## Security and reliability (SEC-09)

1. **`login_attempts` and expired `auth_sessions` rows are never pruned.** Impact: slow table growth.
   Check: `SELECT count(*) FROM login_attempts;`. Status: open.
2. **Throttling counts per e-mail and per IP only.** A distributed attacker using many IPs against one
   e-mail is limited by the per-e-mail counter (which also locks the real user out for up to 15 minutes).
   Reproduce: 5 wrong passwords for one account, then the correct password also gets 429. Status: accepted
   trade-off.
3. **Migration at container start:** `docker-entrypoint.sh` runs `alembic upgrade head` in every backend
   container; two replicas starting simultaneously can race. Status: Compose runs a single backend service.
4. **Demo credentials** (`demo1234`) are deliberately simple and demo-only; never use them outside a local run.
