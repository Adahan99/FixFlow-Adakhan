# FixFlow API Documentation & HTTP Examples

The FixFlow REST API is exposed under `/api/v1` with OpenAPI documentation available locally at `/api/v1/docs`.

## 1. Authentication & Organization Switch

### Login
```http
POST /api/v1/auth/login
Content-Type: application/json

{
  "email": "dispatcher@fixflow.com",
  "password": "Password123!"
}
```
**Response (200 OK):**
```json
{
  "access_token": "eyJhbGciOi...",
  "token_type": "bearer",
  "active_organization_id": "11111111-1111-1111-1111-111111111111",
  "role": "DISPATCHER"
}
```

---

## 2. Service Request Creation (Customer)

```http
POST /api/v1/requests
Authorization: Bearer <TOKEN>
X-Organization-ID: 11111111-1111-1111-1111-111111111111
Content-Type: application/json

{
  "title": "HVAC Chiller Cooling Failure",
  "description": "Temperature on 3rd floor exceeds 28C, abnormal noise coming from rooftop compressor.",
  "category_id": "11111111-0000-0000-0000-000000000001",
  "property_id": "33333333-3333-3333-3333-333333333333",
  "priority": "HIGH"
}
```

---

## 3. Assignment Scheduling & Conflict Handling

### Request
```http
POST /api/v1/assignments
Authorization: Bearer <DISPATCHER_TOKEN>
X-Organization-ID: 11111111-1111-1111-1111-111111111111
Content-Type: application/json

{
  "service_request_id": "77777777-7777-7777-7777-777777777777",
  "technician_id": "dddddddd-dddd-dddd-dddd-dddddddddddd",
  "start_at": "2026-11-13T09:00:00Z",
  "end_at": "2026-11-13T11:00:00Z"
}
```

### Conflicting Response (409 Conflict)
```json
{
  "detail": "Technician already has an active assignment in this time window (2026-11-13T09:00:00+00:00 - 2026-11-13T11:00:00+00:00)"
}
```

---

## 4. Idempotent Material Deduction

```http
POST /api/v1/inventory/use
Authorization: Bearer <TECH_TOKEN>
X-Organization-ID: 11111111-1111-1111-1111-111111111111
Content-Type: application/json

{
  "client_command_id": "99999999-9999-9999-9999-999999999999",
  "service_request_id": "77777777-7777-7777-7777-777777777777",
  "inventory_item_id": "55555555-5555-5555-5555-555555555552",
  "quantity": 2
}
```
Re-sending this identical command ID returns the existing deduction record without subtracting from inventory a second time.

