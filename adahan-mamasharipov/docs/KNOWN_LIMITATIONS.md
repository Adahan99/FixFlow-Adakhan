# Known limitations

Honest status of unfinished or weak areas (DOC-04, SEC-09). This file is rewritten at the end of
every phase; anything not listed as done in `docs/VERIFICATION.md` should be treated as unfinished.

## Open requirements (as of phase 1)

Phase 1 delivered infrastructure only (compose, health, logging, error format, tooling).
The domain layer is still the legacy implementation and is known to violate many requirements;
see the requirement-by-requirement audit that is maintained during development. Highlights:

| Area | Status |
| --- | --- |
| Evidence file upload (COMM-05) | **Broken**: the migration creates `VARCHAR` where the model expects a PostgreSQL enum, so every upload returns an error. Fixed in the data-model phase. |
| Authorization matrix, ownership checks (ROLE-03/04) | **Incomplete**: any role can trigger some status transitions; technicians see every organization request. |
| Reports (REPORT-01..05) | **Placeholder data** in the dashboard endpoint; replaced in the reports phase. |
| SLA pause/escalation/CLI (SLA-03..07) | Not implemented. |
| Login rate limiting (SEC-03) | Not implemented. |
| Live updates (API-06) | SSE endpoint only sends heartbeats; no events are published. |
| Android app (MOB-*) | Skeleton only; no offline sync, photos or conflict handling. |
| `flutter build apk --debug` (MOB-10) | Not verified: the Android SDK/JDK are not installed on the development machine. |
| Seed data (SEED-01..03) | Far below the required volume. |

## Security / reliability risks (SEC-09)

1. **No login rate limiting.** Reproduce: send 20 wrong passwords to `POST /api/v1/auth/login`; all
   return 401, none 429. Status: open.
2. **Uploaded-file cleanup.** A failed upload can leave an orphan file in the uploads volume.
   Reproduce: upload any image (the DB insert fails, the file stays). Status: open until the file
   module is rewritten.
3. **Single-statement migration entrypoint.** `docker-entrypoint.sh` runs `alembic upgrade head`
   in every backend container start; two replicas starting simultaneously can race. Status: the
   compose setup runs a single backend service, so the risk is only relevant when scaling out.
