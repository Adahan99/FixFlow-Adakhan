---
name: postgres-concurrency
description: Use when implementing FixFlow technician scheduling conflicts, inventory deduction, idempotent commands, estimate approval, status transitions, SLA escalation dedup, or preventive-maintenance dedup. Gives exact PostgreSQL patterns (exclusion constraints, conditional UPDATE, unique keys) instead of in-memory locks.
---

# PostgreSQL concurrency patterns

Never rely on Python locks or client checks. Multiple API workers must be safe.

## Scheduling overlap (SCHED-03/04)
```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE assignment ADD CONSTRAINT assignment_no_overlap
  EXCLUDE USING gist (
    technician_id WITH =,
    tstzrange(start_at, end_at, '[)') WITH &&
  ) WHERE (status IN ('SCHEDULED','ACCEPTED','IN_PROGRESS','BLOCKED'));
ALTER TABLE assignment ADD CHECK (end_at > start_at AND end_at - start_at >= interval '30 minutes');
```
Catch SQLSTATE `23P01` (exclusion violation) and return **409 Conflict**. Half-open ranges mean 11-12 and 12-13 are allowed. Do this in Alembic with `op.execute`.

## Inventory (INV-03/04)
```sql
ALTER TABLE inventory_item ADD CHECK (quantity >= 0);
UPDATE inventory_item SET quantity = quantity - :q
 WHERE id = :id AND organization_id = :org AND quantity >= :q;
```
If rowcount = 0 -> 409, and insert nothing. Decrement and `material_usage` insert in the same transaction. Store unit price snapshot in the usage row.

## Idempotency (API-03/04, INV-05, MOB-06)
- Table column `client_command_id UUID NOT NULL` with `UNIQUE (organization_id, client_command_id)` on notes, material usage, evidence files.
- Store a `payload_hash`. Flow: `INSERT ... ON CONFLICT DO NOTHING`; if conflict, load existing row; same hash -> return the original result (200/201 same body); different hash -> **409**.
- Must survive restart: it lives in the DB.

## Compare-and-set transitions (LIFE-08, EST-03)
```sql
UPDATE service_request SET status = :new, updated_at = now()
 WHERE id = :id AND organization_id = :org AND status = :expected;
```
rowcount 0 -> re-read and return 409 (state changed) or 404. Write the audit event in the same transaction. Same pattern for `estimate` approve/reject (`status = 'AWAITING_APPROVAL'`).

## Dedup keys
- Preventive maintenance: `UNIQUE (plan_id, occurrence_date)` on service_request; use `INSERT ... ON CONFLICT DO NOTHING`.
- SLA escalation: `UNIQUE (request_id)` on escalation record; insert-on-conflict-nothing so reruns do not duplicate notifications.

## Testing races
Use `asyncio.gather` or threads with **separate sessions/connections**, against real PostgreSQL via `TEST_DATABASE_URL`. Assert exactly one success and the rest 409.
