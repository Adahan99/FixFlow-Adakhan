# Product and technical decisions

Updated per phase. Sections marked **planned** are not implemented yet.

## 1. Original workflow improvement (WEB-09) — planned

Candidate-aware dispatch (skills, availability, workload and refusal reasons per technician in the
assignment form). **Not implemented yet**; it is built together with the scheduling phase and this
section will then describe behavior and verification.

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

## 3. Trade-offs recorded so far

1. **DB-backed sessions vs. stateless JWT** — one indexed lookup per request in exchange for instant
   revocation.
2. **Composite foreign keys everywhere** — more verbose models/migrations in exchange for
   database-enforced tenant isolation that application bugs cannot bypass.
3. **Throttling in PostgreSQL** — no Redis dependency and multi-worker correct, but it is a
   (cheap) write per login attempt and rows are not yet pruned (see `KNOWN_LIMITATIONS.md`).
