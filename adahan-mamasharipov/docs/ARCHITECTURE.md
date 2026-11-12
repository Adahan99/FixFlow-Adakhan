# FixFlow Architecture & Engineering Decisions

## 1. System Overview & Component Boundaries

FixFlow is a multi-tenant Field Service Management (FSM) platform composed of three primary application tiers:
- **Backend API (`backend/`)**: Python 3.13+, FastAPI, SQLAlchemy 2.x async ORM, PostgreSQL 17, Alembic for versioned migrations.
- **Web Portal (`web/`)**: Next.js 16.x App Router, React 19, TypeScript in strict mode, Bun. Serves Customer, Dispatcher, and Administrator roles.
- **Mobile Android App (`mobile/`)**: Flutter & Dart, supporting offline task caching, offline note/photo drafting with a resilient sync queue.

All components communicate through a single authoritative REST API under `/api/v1` and operate on a shared PostgreSQL database.

## 2. Multi-Tenancy & Data Isolation

- Every tenant is represented by an `Organization`.
- Every domain record (`Property`, `Asset`, `ServiceRequest`, `Assignment`, `Estimate`, `InventoryItem`, `WorkNote`, etc.) contains an explicit foreign key `organization_id`.
- The API strictly enforces that the active organization is validated on **every protected request** via the `X-Organization-ID` HTTP header and server-side membership check (`OrganizationMembership`).
- Direct relationships or queries across different organizations are strictly prohibited. Attempting to access an entity belonging to another organization yields HTTP 403 Forbidden or HTTP 404 Not Found without leaking existence.

## 3. Concurrency Protection & Invariants

1. **Scheduling Conflicts**:
   - Assignments for a technician cannot overlap on half-open intervals `[start_at, end_at)`.
   - Guaranteed via database transactions using `SELECT ... FOR UPDATE` over active status records (`SCHEDULED`, `ACCEPTED`, `IN_PROGRESS`, `BLOCKED`). Conflicting requests receive `HTTP 409 Conflict`.

2. **Inventory Stock Protection**:
   - Stock balance cannot fall below zero (`CheckConstraint("quantity >= 0")`).
   - Material deductions are performed inside an atomic transaction with row-level locks on `InventoryItem`.
   - Deductions are idempotent using client-provided UUID `client_command_id`.

3. **Estimate Approval Race Conditions**:
   - State updates to `APPROVED` or `REJECTED` are executed atomically with row locks, preventing duplicate or conflicting approvals.

## 4. Currency and Units

- All currency amounts are stored as integers representing **tyiyn** (1 KGS = 100 tyiyn).
- Floating-point representations for monetary values are prohibited to eliminate rounding discrepancies.

