# FixFlow API

REST API under `/api/v1`. The machine-readable contract is served locally:

- OpenAPI JSON: <http://localhost:8000/api/v1/openapi.json>
- Swagger UI: <http://localhost:8000/api/v1/docs>

Every protected request carries `Authorization: Bearer <access_token>` and selects the active
organization explicitly with `X-Organization-Id: <organization uuid>` (ROLE-02). Times are UTC
ISO 8601; money is integer tyiyn (1 KGS = 100 tyiyn). Lists return
`{"items": [...], "total": n, "page": p, "page_size": s}` with `page_size` ≤ 100.

All examples below use the demo-only seed accounts (password `demo1234`). Organization and
entity IDs are deterministic UUIDv5 values produced by the seed.

## Error format

Every non-2xx response uses one envelope (API-01):

```json
{
  "error": {"code": "VALIDATION_ERROR", "message": "Input validation failed", "details": [...]},
  "request_id": "1674f712-2292-4159-933a-4cdd888192c4"
}
```

## 1. Login and memberships

```http
POST /api/v1/auth/login
Content-Type: application/json

{"email": "customer@apex.example.com", "password": "demo1234"}
```

Response `200 OK` (tokens shortened):

```json
{
  "user": {
    "id": "223133e5-226c-529b-93ef-7c6d703d5fa0",
    "email": "customer@apex.example.com",
    "full_name": "Carol Customer"
  },
  "memberships": [
    {
      "membership_id": "3550e622-3863-510a-9e39-13274546230c",
      "organization_id": "6eba1cd7-46a4-5c44-a7d8-f0de72eee3e4",
      "organization_name": "Apex Facility Services",
      "timezone": "Asia/Bishkek",
      "role": "CUSTOMER"
    }
  ],
  "access_token": "eyJhbGciOiJI...",
  "refresh_token": "x5gropYW...",
  "token_type": "bearer",
  "expires_in": 900
}
```

The client picks one membership and sends its `organization_id` as `X-Organization-Id`.
`GET /api/v1/me` returns the same `user` + `memberships`; `POST /api/v1/auth/refresh` and
`POST /api/v1/auth/logout` rotate and revoke sessions.

## 2. Create a service request (customer)

```http
POST /api/v1/requests
Authorization: Bearer <CUSTOMER_TOKEN>
X-Organization-Id: 6eba1cd7-46a4-5c44-a7d8-f0de72eee3e4
Content-Type: application/json

{
  "title": "Chiller on the roof stopped cooling",
  "description": "Temperature on the 3rd floor is above 28C and the compressor is making noise.",
  "category_id": "a6b0e11b-a9e5-54f0-9dd9-9f30572efbc2",
  "property_id": "1d6950a7-0dbf-5683-8ed0-df6396fbbaf6",
  "priority": "HIGH",
  "desired_window_start": "2026-11-16T03:00:00Z",
  "desired_window_end": "2026-11-16T07:00:00Z"
}
```

Response `201 Created` with the request detail. Images are attached afterwards, one per call
(maximum three, JPEG/PNG/WebP up to 10 MiB):

```http
POST /api/v1/requests/{request_id}/files
Content-Type: multipart/form-data

file=<binary>; kind=REQUEST_IMAGE
```

Validation failure — `422 Unprocessable Entity`:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Input validation failed",
    "details": [
      {"field": "body.title", "message": "String should have at least 5 characters", "type": "string_too_short"},
      {"field": "body.description", "message": "String should have at least 20 characters", "type": "string_too_short"}
    ]
  },
  "request_id": "1674f712-2292-4159-933a-4cdd888192c4"
}
```

## 3. Triage, candidates and assignment (dispatcher)

```http
PATCH /api/v1/requests/{request_id}/triage
{"priority": "NORMAL", "reason": "Customer confirmed backup cooling works", "note": "Needs a ladder"}

POST /api/v1/requests/{request_id}/transitions
{"to_status": "TRIAGED"}

GET /api/v1/requests/{request_id}/candidates?start_at=2026-11-16T03:00:00Z&end_at=2026-11-16T05:00:00Z
```

Each candidate reports `eligible`, `missing_skills`, `is_available`, `on_time_off`,
`has_conflict`, `load_minutes` and human-readable `reasons`.

```http
POST /api/v1/assignments
Idempotency-Key: 5b1f0d3e-0c56-4c1e-9a0c-1f4f5d0a8e21
Content-Type: application/json

{
  "service_request_id": "<request uuid>",
  "technician_profile_id": "<technician profile uuid>",
  "start_at": "2026-11-16T03:00:00Z",
  "end_at": "2026-11-16T05:00:00Z"
}
```

`201 Created` moves the request TRIAGED → SCHEDULED in the same transaction. Repeating the call
with the same `Idempotency-Key` and body returns the original assignment; the same key with a
different body is rejected with `409`.

### Overlap conflict

Two overlapping active assignments for one technician are rejected by the PostgreSQL exclusion
constraint (SCHED-03/04), even when the requests race:

```json
{
  "error": {
    "code": "SCHEDULE_CONFLICT",
    "message": "The requested time slot conflicts with an existing assignment",
    "details": null
  },
  "request_id": "..."
}
```

Status `409 Conflict`. Adjacent intervals (`[11:00, 12:00)` and `[12:00, 13:00)`) are accepted.

## 4. Replaying an offline command

Uploads accept a client-generated `client_command_id` (API-04). The Android outbox keeps that ID
for every retry:

```http
POST /api/v1/requests/{request_id}/files
Content-Type: multipart/form-data

file=<binary>; kind=COMPLETION_PHOTO; client_command_id=0f8c2b8e-6c0a-4b8e-9d4b-2b1f3c4d5e6f
```

The first delivery returns `201 Created`; a repeated delivery with the same ID returns `200 OK`
with the same file instead of storing a second copy.

Notes use the same rule with a mandatory id: `POST /api/v1/requests/{id}/notes`
`{"client_command_id": "...", "visibility": "PUBLIC", "body": "..."}` returns `201` once and `200`
with the same note on every repeat; the same id with another body answers `409
IDEMPOTENCY_KEY_REUSED`. Material usage behaves identically.

## 5. Estimates, inventory, notes, notifications, live

| Endpoint | Who | Notes |
| --- | --- | --- |
| `GET/POST /requests/{id}/estimates`, `GET/PUT /estimates/{id}` | staff (customers/technicians read non-drafts) | `{"labor_minutes", "labor_rate_per_hour_tyiyn", "lines": [{"description", "quantity", "unit_price_tyiyn", "inventory_item_id?"}]}` |
| `POST /estimates/{id}/submit` / `withdraw` | staff | submit supersedes the current version; withdraw needs `reason` |
| `POST /estimates/{id}/decision` | request's customer | `{"decision": "APPROVE"\|"REJECT", "reason"}`; concurrent second decision → 409 |
| `GET/POST /inventory`, `PATCH /inventory/{id}`, `POST /inventory/{id}/restock`, `GET /inventory/{id}/adjustments`, `GET /inventory/low-stock` | admin writes; staff and technicians read | restock `{"quantity", "reason"}` |
| `POST/GET /requests/{id}/materials` | assigned technician on IN_PROGRESS | `{"client_command_id", "inventory_item_id", "quantity"}`; 409 `INSUFFICIENT_STOCK` changes nothing |
| `POST/GET /requests/{id}/notes` | customer (public), staff, assigned technician | see above |
| `POST /requests/{id}/files` with `kind=NOTE_ATTACHMENT` and `note_id` | note author | |
| `GET /notifications`, `GET /notifications/unread-count`, `POST /notifications/{id}/read`, `POST /notifications/read-all` | own notifications only | |
| `POST /requests/{id}/feedback` | customer of a CLOSED request, once | `{"rating": 1..5, "comment"}` |
| `GET /requests/{id}/timeline` | anyone who can see the request | merged, role-filtered history |
| `POST /requests/{id}/en-route` | assigned technician | `{"eta_minutes": 5..180}`; allowed while the request is SCHEDULED or ACCEPTED (400 `NOT_EN_ROUTE_STATE` otherwise, 403 for anyone else). Sets `en_route_at` / `eta_minutes` on the assignment (in `assignments[]` of the request detail), notifies the customer (`EN_ROUTE`); the same ETA again changes nothing |
| `GET /stream` | any member | SSE: `event: change` with `{"entity", "op", "id", "request_id"}`; re-read state after reconnect |

SLA escalation (SLA-06/07): `docker compose exec backend python -m app.cli sla-escalate`
(optionally `--as-of 2026-11-20T09:00:00+06:00`; `escalate-overdue` is an alias); re-running or
running concurrently never duplicates an escalation (unique `dedupe_key`, `ON CONFLICT DO NOTHING`).

## 6. SLA, maintenance, reports (staff = DISPATCHER / ORG_ADMIN)

| Endpoint | Who | Notes |
| --- | --- | --- |
| request `sla` object | by visibility | `status` ON_TRACK / AT_RISK / OVERDUE / PAUSED / MET / BREACHED, `due_at`, `at_risk_at`, `remaining_minutes` (working minutes, negative = late), `budget_minutes`, `paused`, `escalated_at`; `GET /requests?sla=<status>` filters in SQL |
| `GET /requests/overdue` | staff | running, unpaused requests past due, latest (oldest `due_at`) first, paginated |
| `GET/POST /maintenance-plans`, `GET/PATCH/DELETE /maintenance-plans/{id}` | staff | ACTIVE equipment only; WEEKLY/MONTHLY; detail has `next_occurrence`, `last_generated`, `history`; DELETE only without generated requests (else 409 `PLAN_HAS_HISTORY`, disable instead) |
| `POST /maintenance-plans/generate?as_of=YYYY-MM-DD` | staff | same generator as the CLI, this organization only |
| `GET /reports/summary` | staff | counts by status (created in period), `open_now`, `overdue_now`, `upcoming_visits` (next 7 days), `completions` |
| `GET /reports/daily?days=14` | staff | new vs completed per local day, zero-filled; optional `date_to` |
| `GET /reports/distribution?by=priority\|category` | staff | |
| `GET /reports/utilization` | staff | per active technician + total: `scheduled_minutes`, `available_minutes`, `utilization_percent`; `method` describes the formula |
| `GET /reports/financials` | staff | approved estimates and used-materials cost in tyiyn (not revenue) |
| `GET /audit` | ORG_ADMIN | `action`, `entity_type`, `actor_id`, `date_from`, `date_to`, pagination |

Report filters: `date_from`, `date_to` (local dates in the organization timezone, inclusive,
default last 30 days, max 366), `category_id`, `technician_id` (technician profile id).

Maintenance generation: `docker compose exec backend python -m app.cli generate-maintenance
--as-of 2026-11-30` creates every due occurrence up to the date; safe to re-run.
