# Verification and Validation Report

## 1. Clean Startup Verification

- **Services**: `db` (PostgreSQL 17), `backend` (FastAPI), `web` (Next.js 16).
- **Execution Command**:
  ```bash
  docker compose up -d --build
  ```
- **Readiness Verification**:
  - `GET http://localhost:8000/api/v1/health/live` returns `{"status":"alive"}` (HTTP 200).
  - `GET http://localhost:8000/api/v1/health/ready` returns `{"status":"ready","database":"connected"}` (HTTP 200).

## 2. Deterministic Database Seed (SEED-01 - SEED-04)

- **Execution Command**:
  ```bash
  (cd backend && python -m app.seed.seed_data)
  ```
- **Seeded Entities**:
  - 2 Organizations (Apex Facility Services, Prime Tech Maintenance).
  - 5 Demonstration Users with pre-hashed passwords (`Password123!`).
  - Cross-organization membership (Chris Cross).
  - Service categories with skill requirements.
  - Commercial property and Carrier chiller asset.
  - Inventory items including low-stock item (quantity 2, threshold 5).
  - Preventive maintenance plan (already due).
  - Service requests with active SLA timers.

## 3. Automated Test Suites (QA-01 - QA-05)

- **Backend**:
  ```bash
  cd backend && pytest -q
  ```
- **Web**:
  ```bash
  cd web && bun run test:ci
  ```
- **Mobile**:
  ```bash
  cd mobile && flutter test
  ```
- **Smoke Script (QA-08)**:
  ```bash
  ./scripts/smoke.sh
  ```

