# Known limitations

Honest status of unfinished or weak areas (DOC-04, SEC-09). This file is rewritten at the end of
every phase; anything not listed as done in `docs/VERIFICATION.md` should be treated as unfinished.

## Open requirements (as of phase 2)

Phases 1-2 delivered infrastructure, the data model, authentication, organization isolation,
audit and idempotency. The legacy business endpoints were **deleted** (their implementation was
incorrect) and are rebuilt phase by phase; until then they do not exist:

| Area | Status |
| --- | --- |
| Service requests, lifecycle, triage (REQ, LIFE) | API not rebuilt yet; tables and constraints exist. |
| Assignments, availability, candidates (SCHED) | Database guarantees exist and are tested (no overlap, 30 min, one active visit); no endpoints yet. |
| Estimates, inventory, materials (EST, INV) | Tables only. |
| SLA, escalation, CLI (SLA) | Tables (`sla_events`) only; no calculation. |
| Maintenance plans (PM) | Table + uniqueness (plan, event date) only. |
| Notes, files, notifications (COMM) | Tables only; no upload/download endpoints. |
| Reports, live updates (REPORT, API-06) | Not implemented (legacy placeholder endpoint removed). |
| Org working hours/holidays, technician profiles/skills APIs (ORG-01/02, SCHED-01) | Tables only. |
| Web screens | Legacy pages still call removed endpoints and will not work until the web phase. |
| Android app (MOB-*) | Skeleton only; no offline sync, photos or conflict handling. |
| `flutter build apk --debug` (MOB-10) | Not verified: Android SDK/JDK not installed on the development machine. |
| Seed data (SEED-01..03) | Minimal demo set only (2 organizations, 6 users); required volumes come later. |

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
