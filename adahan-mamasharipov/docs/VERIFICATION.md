# Verification report

What was actually run, and the result. Dates are 2026-11-14 and 2026-11-15; Windows 11, Docker Desktop,
Flutter 3.50 stable. Anything not listed here was **not** verified (see also
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)).

## 1. Clean start and seed

- `docker compose down -v`, then `docker compose up -d --build`: `db`, `backend` and `web` start;
  migrations (head `0005`) are applied by the backend on start.
- `docker compose exec backend python -m app.seed.seed_data` prints `Seed complete (demo-only data).`
  and `Demo history: 20 finished, 4 new, 2 overdue, 4 upcoming requests` (about 25 seconds). Running it
  again prints `skipped (30 requests already exist)` and changes nothing.
- Logins with the demo password succeed for the dispatcher, technician and administrator accounts
  (checked through `POST /api/v1/auth/login`).
- Reports after the seed (dispatcher): 30 requests in the period, 20 completions, 2 overdue, 4 upcoming
  visits, 5 approved estimates (19,500 KGS), 20 material usages (11,090 KGS), per-day series filled,
  utilization for both technicians.

## 2. Automated tests

| Part | Command | Result |
| --- | --- | --- |
| Backend | `cd backend && pytest -q` (real PostgreSQL via `TEST_DATABASE_URL`) | 252 tests; 251 passed. One timing-sensitive concurrency test failed once under heavy machine load and passed when run alone (see limitations). The 4 new `test_en_route.py` tests and the notification and constraint suites pass. |
| Web | `cd web && bun run test:ci`; `tsc --noEmit` | 65 tests passed; type check clean |
| Mobile | `dart format --set-exit-if-changed lib test`; `flutter analyze`; `flutter test --timeout=60s` | format clean; no analyzer issues; 32 tests passed |

Mobile tests cover: list and detail rendering from API responses, the server-driven primary action,
offline queue survival after a database re-open, retries reusing `client_command_id` without duplicates,
403/404/409 becoming CONFLICT with the draft kept, online-only actions disabled offline, the Complete
rules (summary of at least 20 characters, a photo, confirmed materials) and the On my way card.

## 3. Manual checks

- **On my way, against the real API:** the customer gets 403, an ETA of 2 minutes gets 422, the assigned
  technician gets 200, and the customer then sees `en_route_at` and `eta_minutes` on the request and an
  `EN_ROUTE` notification.
- **Android app:** `flutter run` on physical phones (Samsung Galaxy A15 over USB with `adb reverse`);
  login as the seeded technician, job list and job detail worked against the real backend.
- **Web:** login, customer request creation and the dispatcher flow were used in the browser during
  development.

## 4. Not verified

- `flutter build apk --debug` as a standalone command, and the `scripts/verify-all.sh` and
  `scripts/smoke.sh` helper scripts, were not run for this report.
- The airplane-mode offline scenario on a phone was not run end to end here; the offline behaviour is
  covered by the mobile tests described above.
- iOS is out of scope.
