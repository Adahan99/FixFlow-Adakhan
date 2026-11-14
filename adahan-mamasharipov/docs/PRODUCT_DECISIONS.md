# Product and technical decisions

Updated per phase.

## 1. Original workflow improvements (WEB-09)

Two features go beyond the specification.

**Smart assign (web, dispatcher).** In the assignment form the dispatcher sees every technician with
skills, availability, workload and the reason a technician cannot take the visit. **Assign best match**
picks the best eligible candidate and explains why (details in the decision table below). The server
still validates the assignment, so a stale suggestion yields a clear 409.

**On my way (Android + web, technician to customer).** Before a visit the assigned technician taps
**On my way** and chooses an ETA (10, 20, 30 or 45 minutes). The customer and dispatcher see a banner
with the ETA on the request page right away (existing live updates) and the customer gets an
`EN_ROUTE` notification. Why: the most frequent customer question before a visit is "when will the
technician arrive"; this answers it without a phone call and without GPS tracking (no location data
is collected). Rules: only the assigned technician, only while the request is SCHEDULED or ACCEPTED
(`POST /requests/{id}/en-route`, ETA 5-180 minutes); the request status machine is unchanged; the
same ETA sent again does nothing, a new ETA updates it and notifies again. Verification: backend
tests (`tests/test_en_route.py`), mobile widget tests (confirmed-by-server and offline cases) and a
manual run against the real API.

## 2. Identity, sessions and organizations (phase 2)

| Decision | Choice | Why |
| --- | --- | --- |
| Roles | `CUSTOMER`, `DISPATCHER`, `ORG_ADMIN`, `TECHNICIAN`, stored on `organization_memberships` (one per user per organization). No global administrator exists (ORG-04). | Roles are meaningful only inside an organization (ROLE-01/02). |
| Organization context | Every protected request must carry `X-Organization-Id`; the single dependency `get_org_context` validates token → live session → active user → active membership → active organization. There is no implicit "default organization". | Explicit switching (AUTH-03); no cache of a previous organization can leak. |
| Foreign resources | Inside a valid organization context, an id that belongs to another organization (or to another customer) answers **404**, identical to a non-existent id. Claiming an organization you are not a member of answers **403** `NOT_A_MEMBER`. | 404 hides existence of foreign data (SEC-01); 403 for the header is safe because the caller already knows the id they sent. |
| Sessions | Short-lived JWT access token (15 min) bound to a row in `auth_sessions`; validity is re-checked in the database on every request. Opaque refresh token (14 days) stored as SHA-256 hash and rotated on each use; reuse of a rotated token revokes the session. | Logout, user disabling and theft detection take effect immediately (AUTH-02, ROLE-05). |
| Passwords | argon2id (`argon2-cffi` defaults), transparent rehash on login. Unknown e-mails are verified against a dummy hash. | Modern password hashing, no account enumeration by timing/message. |
| Login throttling | Failures are rows in `login_attempts` (per e-mail and per IP, 15-minute window, reset by a successful login). 5 failures per e-mail / 30 per IP → `429` with `Retry-After`. | State in PostgreSQL works with any number of API workers (SEC-03, SEC-07). Trade-off: one extra query per login. |
| Disabling an account | `disable_user` sets `users.is_active=false`, revokes all sessions and writes audit events; available as `python -m app.cli disable-user <email>`. Org administrators deactivate **memberships** through the API (an account may belong to other organizations). | There is no global admin who could disable accounts via HTTP. |
| Last administrator | The API refuses to demote/deactivate the last active `ORG_ADMIN` (409 `LAST_ADMIN`). | Prevents locking an organization out. |
| Audit | `record_audit` only adds the event to the caller's session, so it commits or rolls back with the change. A trigger rejects `UPDATE`/`DELETE` on `audit_events`. Values under keys such as `password`/`token`/`secret`/`authorization` are redacted. `organization_id` has no FK so soft-deleting an organization never destroys its trail. | ORG-05, LIFE-08, AUTH-05. |
| Idempotency | `idempotency_keys(organization_id, actor_id, scope, key)` is unique; the key row, the command's effects and the stored response are written in **one transaction**. Same key + payload → stored response (header `Idempotent-Replayed: true`); same key + different payload → 409 `IDEMPOTENCY_KEY_REUSED`; concurrent duplicates serialize on the unique index; a failed command rolls the key back. | API-03/04; survives restarts and multiple workers. Currently exposed on `POST /properties`; reused by later phases. |
| Data model integrity | Every tenant table has `organization_id NOT NULL` + index and `UNIQUE(organization_id, id)`; relations between tenant tables are composite foreign keys `(organization_id, x_id) → parent(organization_id, id)`; memberships back customer/technician/recipient references. | Cross-organization links are impossible at the database level (DATA-05). |
| Soft deletion | `is_active` / `deleted_at` flags; all foreign keys are `RESTRICT`; nothing cascades. | DATA-06. |
| Money / time | `BIGINT` tyiyn and `currency='KGS'` (checked); all instants `timestamptz`; assignments additionally store the IANA timezone. | DATA-03/04. |
| Enums | Stored as `VARCHAR` + `CHECK` (not PostgreSQL enum types). | Adding a value is a plain constraint migration; avoids the enum/ORM drift that broke the legacy schema. |
| E-mail validation | Pydantic `EmailStr`; reserved TLDs such as `.test` are rejected, so demo accounts use `example.com`. | Found while verifying the seed. |

## 3. Requests and lifecycle (phase 3)

| Decision | Choice | Why |
| --- | --- | --- |
| Single transition table | `app/services/lifecycle.py::TRANSITIONS` is the only definition of allowed transitions, roles, ownership rule and reason requirement. `POST /requests/{id}/transitions` and (later) assignment creation both call `apply_transition`. | LIFE-01..07, one place to audit. |
| Atomicity | `UPDATE ... WHERE id AND organization_id AND status = :expected RETURNING`; zero rows → 409 `INVALID_TRANSITION`. History row, audit event, assignment update, notes, notifications and SLA event are in the same transaction. | LIFE-08, API-05; two racing transitions → exactly one wins. |
| Error semantics | Not visible to the caller (other customer's/organization's request, technician without a visit) → 404. Visible but the pair does not exist → 409 `INVALID_TRANSITION`. Pair exists but not for this role → 403 `INSUFFICIENT_ROLE`. Missing reason → 400 `REASON_REQUIRED`. | Hide existence, stay machine-readable. |
| `TRIAGED → SCHEDULED` | Exists in the table but is `internal`: the generic endpoint answers 409 with a hint; it is performed by creating an assignment (next phase). | LIFE-02: needs a valid slot and a suitable technician. |
| "Materials correctly accounted" (LIFE-05) | The technician must send `materials_confirmed=true` (an explicit statement that all used materials are recorded, "none used" is valid), together with a summary of at least 20 characters and at least one completion photo. | The document does not define a stricter check; this is the strictest one that does not invent data. |
| Completion summary / unblock note | Stored as a work note (`PUBLIC` for the summary so the customer sees it, `INTERNAL` for the unblock resolution) and in the status history. | COMM-01/02, LIFE-04/05. |
| Estimates and start (EST-04) | Start is refused while an estimate is `AWAITING_APPROVAL` **or** `REJECTED` (a rejected estimate must be replaced or withdrawn first). | Strictest reading of EST-04. |
| Declining technician | The assignment becomes `DECLINED` (history kept, slot freed by the exclusion constraint) and the technician no longer sees the task. The transition response therefore carries `request: null` for them. | LIFE-03, SCHED-06, ROLE-03. |
| Who creates requests | Only customers, for properties linked to them. Images (max 3, serialized with a row lock) are uploaded right after creation via `POST /requests/{id}/files`. | REQ-01/03, ASSET-03. |
| Reasons optional | Customer cancel (`SUBMITTED`), customer close, `triage`, `retriage`. Required everywhere else the document names a reason. | LIFE-06/07. |
| Notifications written now | decline → staff, complete → customer, reopen → staff, unassign/cancel of a visit → technician. | COMM-03. |
| SLA arithmetic | `due_at` and `at_risk_at` are computed at creation from the organization calendar (default Mon-Fri 09:00-18:00, holidays excluded) and stored; status is derived on read (`ON_TRACK`/`AT_RISK` at ≤25% of the budget/`OVERDUE`) and frozen at completion. Priority change recomputes remaining time = new budget − working time already used. Changing working hours later does not rewrite existing requests. Pausing during estimate approval arrives with the estimates phase. | SLA-01/02/04/05. |
| List search | `q` matches request id (exact or prefix), title and property address; `%` and `_` are literal. Page size is capped at 100. Technician filter = technician profile with an active visit. | REQ-04. |
| Files | Content is decoded with Pillow (JPEG/PNG/WebP only, ≤10 MiB, ≤8000 px per side); the declared type and client file name are ignored; keys are server generated; bytes are written atomically before the DB row and removed on failure; download only through the authenticated endpoint and only for requests the caller can see. | COMM-05/06, SEC-04. |

## 4. Scheduling and assignments (phase 4)

| Decision | Choice | Why |
| --- | --- | --- |
| Who decides overlaps | Only PostgreSQL: `EXCLUDE USING gist (technician_profile_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&) WHERE status IN (SCHEDULED, ACCEPTED, IN_PROGRESS, BLOCKED)`. SQLSTATE 23P01 → 409 `SCHEDULE_CONFLICT`. The application never reads-then-writes to detect conflicts; `has_conflict` in the candidate list is informational only. | SCHED-03/04, SEC-07. Verified with concurrent requests through two uvicorn worker processes. |
| One transaction | `POST /assignments` runs the `TRIAGED → SCHEDULED` compare-and-set, the suitability checks, the assignment insert (where the EXCLUDE is evaluated), the technician notification, the status history and audit events, then commits once (inside the idempotency wrapper). A refused call leaves nothing behind. | SCHED-05, API-05. |
| Suitability rules (application-level) | Technician profile active, member of the organization with role TECHNICIAN and an active account, **all** required category skills, visit inside availability, not overlapping time off, window rules (end > start, ≥ 30 min, not in the past). Distinct error codes: `TECHNICIAN_INACTIVE`, `INVALID_TECHNICIAN`, `MISSING_SKILLS`, `OUTSIDE_AVAILABILITY`, `TECHNICIAN_ON_TIME_OFF`, `INVALID_TIME_WINDOW`, `VISIT_TOO_SHORT`, `VISIT_IN_THE_PAST`. | SCHED-01/02, ROLE-05. |
| Availability semantics | Weekly intervals in organization-local time; a visit must fit inside **one** interval of **one** local day (a visit across the lunch gap or over midnight is refused). | Strictest reading of "must fall into availability". |
| Timezone context | The organization timezone at planning time is stored on the assignment. | DATA-03. |
| Idempotency | `Idempotency-Key` on create (scope `assignments.create`) and on reschedule (scope per assignment). Same key + payload → original response (`Idempotent-Replayed: true`); different payload → 409; a failed attempt does not consume the key. | API-03. |
| Decline / unassign | Existing lifecycle transitions: the assignment row becomes `DECLINED` (technician) or `CANCELED` (dispatcher) with the reason and is never deleted; the request returns to `TRIAGED`; the slot is free for others; a new assignment is a new row. There is no assignment delete endpoint. | LIFE-03, SCHED-06. |
| Reschedule | Allowed only while the request is `SCHEDULED` (technician has not accepted). Old row → `CANCELED` (kept), new row `SCHEDULED`, same transaction; the old slot may overlap the new one. After acceptance the dispatcher must unassign first (`ACCEPTED → SCHEDULED` does not exist in the lifecycle). Both technicians are notified if the technician changes. | SCHED-05/06 vs. LIFE-01 table. |
| Roles | Technician profile + skills: `ORG_ADMIN`. Availability, time off, assignments, candidates, timeline: `ORG_ADMIN` and `DISPATCHER`. | ORG-01, SCHED-05. |
| Candidate list | Every active technician of the organization with `eligible`, `has_skills`, `missing_skills`, `is_available`, `on_time_off`, `has_conflict`, `load_minutes` (active visit minutes on the visit's local day) and human-readable `reasons`; ordered eligible first, then lower load, then name; filters `eligible`, `q`, `include_inactive`, pagination. The request's own current visit is not a conflict. | SCHED-05. |
| Timeline | `GET /schedule?from_date&days=1..7` (organization-local days): per technician availability windows, time off, visits with statuses, assigned/available minutes and utilization; a visit that no longer fits availability or overlaps time off (because those were edited later) is flagged `OUTSIDE_AVAILABILITY` / `DURING_TIME_OFF`. Declined and canceled visits are not drawn. | SCHED-07. |
| Deactivated technician | Keeps history and existing visits, but cannot be assigned; their time-off and availability stay editable. | ROLE-05, DATA-06. |

## 5. Project cleanup (phase C)

| Decision | Choice | Why |
| --- | --- | --- |
| Client screens with fake data | Web pages that rendered hardcoded technicians/UUIDs or called endpoints that do not exist (`/inventory`, `/maintenance`, `GET /assignments`, `/organizations/members`, `/files/upload/...`) were rewired to the real API; tabs with no backend at all (admin inventory and maintenance plans) were removed instead of being kept as non-working UI. | PROD-02: no static stand-ins for required scenarios; the tabs return together with their API. |
| Organization choice | Web and Android never guess the organization: one membership is used directly, several require an explicit choice. Android only accepts `TECHNICIAN` memberships; the web refuses technicians and points to the Android app. | ROLE-01/02, AUTH-03. |
| Time zone in the browser | The web shows and reads date-times in the active organization's IANA zone (stored at login from `MembershipOut.timezone`), not the browser zone; `datetime-local` input is converted to UTC with that zone. | DATA-03. Strictest reading: a dispatcher in another zone still schedules in organization time. |
| Offline fallback on Android | Only a network failure switches the task list to cached data; any HTTP error from the server (401/403/5xx) is shown as an error. | MOB-03: offline mode must not hide a server refusal. |
| Android API URL | Chosen at build time with `--dart-define=API_BASE_URL` (default `http://10.0.2.2:8000`; the app adds `/api/v1` itself). The address can also be changed on the login screen under **Advanced** and is remembered. | MOB-09; no hidden runtime setting without UI. |
| Unused configuration | `DEFAULT_TIMEZONE`, `API_V1_PREFIX` and `ALLOWED_IMAGE_TYPES` settings were read by nothing and were removed (the organization timezone is stored per organization; image types are enforced by decoding in `services/files.py`). `psycopg` is a test-only dependency (database reset in `tests/conftest.py`). | No configuration that silently has no effect. |

## 6. Estimates, inventory, notes, notifications, live (phase 5)

| Decision | Choice | Why |
| --- | --- | --- |
| Estimate versions | At most one DRAFT and one *current* version (AWAITING_APPROVAL / APPROVED / REJECTED) per request, enforced by partial unique indexes. Drafts are editable; submit makes a version immutable and supersedes the previous current one (`supersedes_id`). | EST-02, EST-06: an approval never carries over to another version. |
| Who sees drafts | Staff only; customers and technicians never see DRAFT estimates (list, detail, timeline, live events). | A draft is not an offer. |
| Rounding | Labor = minutes x hourly rate / 60, rounded half up in whole tyiyn: `(minutes * rate + 30) // 60`. Lines are exact integer products. | DATA-04, deterministic. |
| Decision race | Request row locked `FOR UPDATE`, then `UPDATE estimates ... WHERE status = 'AWAITING_APPROVAL'`; the loser gets 409 `ESTIMATE_NOT_AWAITING_APPROVAL`. Optional `Idempotency-Key`. | EST-03, API-03. |
| Start block | `ACCEPTED -> IN_PROGRESS` answers 409 `ESTIMATE_NOT_APPROVED` while the current version is AWAITING_APPROVAL or REJECTED. A rejected version must be replaced (new version) or withdrawn (`POST /estimates/{id}/withdraw`, becomes SUPERSEDED). Without any submitted estimate work may start. | EST-04, strictest reading. |
| SLA pause | Submitting pauses the SLA clock (`sla_paused_at` + PAUSED event); a decision or withdrawal resumes it with the remaining working time measured at the pause instant. A priority change during or after a pause excludes paused working time. A paused request is never escalated. | SLA-03, SLA-05. |
| Estimates allowed when | Request TRIAGED, SCHEDULED, ACCEPTED, IN_PROGRESS, BLOCKED or REOPENED; never on SUBMITTED, COMPLETED, CLOSED, CANCELED. | Estimates belong to triaged, unfinished work. |
| Stock usage | Only the technician of the request's IN_PROGRESS assignment; request and assignment rows locked `FOR SHARE`, then `UPDATE ... WHERE quantity >= :q RETURNING price`, then insert with `ON CONFLICT (organization_id, client_command_id) DO NOTHING`; a lost insert race rolls the decrement back. | INV-03..05, E2E-06. |
| Stock editing | Quantity is never edited directly: opening balance and restocks go through the adjustment ledger; usage through material usage rows. Inventory is managed by ORG_ADMIN; dispatchers and technicians can read it. | INV-01/02. |
| Notes | `client_command_id` is mandatory for API notes (system notes from lifecycle actions have none). Repeat → original (200), different payload or another author → 409. Customers write/read PUBLIC only; notes on CLOSED/CANCELED requests are refused (409 `REQUEST_CLOSED`); a technician who lost the task gets 404, so a stale offline note is never published. | COMM-01/02, API-04, MOB-06/07. |
| Note attachments | `kind=NOTE_ATTACHMENT` + `note_id`, only by the note author; attachments of INTERNAL notes are hidden from customers everywhere. | COMM-02. |
| Image storage | Bytes are validated (verify + full decode, ≤ 8000 px side, ≤ 40 MP), re-encoded without EXIF/metadata, written to a temp file and atomically renamed **before** the row is inserted; on any DB failure the file is deleted. The prompt suggested inserting before the rename; writing first was kept because a crash can then only leave an unreferenced file, never a row without a file. `sha256` is the digest of the uploaded bytes and identifies retries. | COMM-05/06, SEC-04. |
| Notifications | Created in the transaction of the event; read/list/mark endpoints only ever touch the caller's own rows in the active organization. Escalation notifications use a unique `dedupe_key`. | COMM-03/04, SLA-06. |
| Live updates | PostgreSQL triggers emit `pg_notify` for every insert/update on request-related tables, delivered only after COMMIT to every worker. Each worker has one LISTEN connection and filters each event per viewer against the database. Payloads contain ids only; clients re-read via REST. SSE needs the auth headers, so browsers must read it with `fetch`, not `EventSource`. | API-06, SEC-07. |
| Feedback | One rating (1-5) + optional comment from the request's customer, only on CLOSED requests, unique per request. | WEB-02. |

## 7. Trade-offs recorded so far

1. **DB-backed sessions vs. stateless JWT** — one indexed lookup per request in exchange for instant
   revocation.
2. **Composite foreign keys everywhere** — more verbose models/migrations in exchange for
   database-enforced tenant isolation that application bugs cannot bypass.
3. **Throttling in PostgreSQL** — no Redis dependency and multi-worker correct, but it is a
   (cheap) write per login attempt and rows are not yet pruned (see `KNOWN_LIMITATIONS.md`).
4. **Triggers for live events** — every write on request tables pays a `pg_notify`, but no
   code path can forget to publish, and delivery is tied to COMMIT across workers.
5. **SSE instead of WebSocket** — one-way and plain HTTP (works through the same auth headers and
   proxies), at the cost of `fetch`-based reading in the browser.

## Phase 6: SLA events, escalation, maintenance, reports

| Topic | Decision | Source |
| --- | --- | --- |
| SLA events | `sla_events` rows (STARTED, PAUSED, RESUMED, PRIORITY_CHANGED, COMPLETED, ESCALATED) are written in the transaction of their trigger and store a snapshot `due_at` / `sla_status` after the change. | SLA-02, SLA-04 |
| REOPENED rule | Reopening a COMPLETED request keeps the frozen result (MET/BREACHED): the SLA clock is not restarted, the request is not escalated again, and rework is tracked through the normal lifecycle only. Rationale: the SLA measures time to first completion; a customer's rework request must not retroactively turn a met SLA into a breach. | SLA-05 |
| Overdue / escalation | Overdue = running (no final result), not paused, not COMPLETED/CLOSED/CANCELED, `now > due_at`. One SLA_OVERDUE notification per staff member per request, enforced by a unique `dedupe_key`. | SLA-06/07 |
| Maintenance dates | WEEKLY = first date + 7k days. MONTHLY keeps the first date's day of month; on shorter months it falls on the last day (31 Jan -> 28/29 Feb -> 31 Mar). Generated requests start SUBMITTED, owned by the plan creator, with the plan's priority; their SLA starts at generation. | PM-01..05 |
| Reports | Periods are local dates in the organization timezone. Utilization = scheduled minutes (non-declined, non-canceled visits clipped to the period) / available minutes (weekly availability minus time off) of active technicians; 0% when nothing is available. Financials are approved estimates (by decision date) and cost of materials used, never "revenue". | REPORT-01..06 |

## Phase 7: web panel

| Topic | Decision | Source |
| --- | --- | --- |
| Session and API access | Tokens live only in httpOnly cookies set by the Next server. The browser calls one same-origin proxy (`/api/bff/*`) that attaches the bearer token, refreshes it once on 401 and forwards the active organization header. Page scripts never see a token. A 401 that cannot be refreshed shows "Session expired" and returns to `/login?next=...`. | AUTH-03, WEB-07 |
| Route protection | `proxy.ts` (Next 16) redirects anonymous visitors and obviously wrong areas; the real check is in the area layouts, which read the role from the API (`/me`), so a forged cookie opens nothing. Wrong role -> 403 page. | ROLE-02 |
| Types | One API client (`lib/api.ts`) and types generated from the backend OpenAPI schema (`bun run gen:api` from `web/openapi.json`). | API-01 |
| Organization switch | The organization id is the first element of every query key; switching clears the whole query cache, rebuilds the session and returns to the role's home. | WEB-07 |
| Live updates | One `EventSource` on `/stream`; every `change` event invalidates the active organization's queries (debounced) and a reconnect refetches everything. | API-06, WEB-08 |
| Smart assign (original feature) | Ranks candidates for the chosen visit window: only eligible technicians (skills, free slot, no time off, no conflict) can win; among them a free slot adds points and booked load subtracts, doubled for HIGH priority or AT_RISK/OVERDUE requests. "Assign best match" shows the reasons next to the button; the server still validates the assignment (overlap constraint), so a stale suggestion yields a clear 409. | WEB-09 |
| Assign sheet default | 09:00-11:00 of the next working morning (weekends skipped), editable. | SCHED-02 |
| Customer view | SLA deadlines are an internal measure: customers see status, not SLA columns or cards. | SLA-04 |
| CSRF (SEC-03) | Session cookies are httpOnly, `SameSite=Lax` and `Secure` when `COOKIE_SECURE=true` (HTTPS). In addition every state-changing request to the web server (`/api/bff/*`, login, logout, organization switch) must carry an `Origin` (or `Referer`) equal to the site's own origin (reverse-proxy headers honoured; extra origins via `WEB_ALLOWED_ORIGINS`); anything else, including a missing header, gets 403 `CSRF_REJECTED` before a cookie is read or the API is called. | SEC-03 |
