# FixFlow — Multi-Tenant Field Service Management Platform

> **Project Video Demonstration**: [https://youtu.be/DEMO_VIDEO_LINK_PLACEHOLDER](https://youtu.be/DEMO_VIDEO_LINK_PLACEHOLDER)

---

## 1. Overview & System Status

FixFlow is a comprehensive field service management and facility maintenance platform supporting independent organizations, dispatchers, field technicians, and customers.

- **Backend**: Python 3.13+, FastAPI, PostgreSQL 17, SQLAlchemy 2.x, Alembic, uv.
- **Web**: Next.js 16.x App Router, React 19, TypeScript (strict mode), Bun.
- **Mobile**: Flutter / Dart Android application with offline task caching and sync queue.
- **Orchestration**: Single root `compose.yaml` (services: `db`, `backend`, `web`).

---

## 2. Quick Start & Docker Compose

### Prerequisites
- Docker Engine & Docker Compose
- Or locally: Python 3.13 (`uv`), Bun, Flutter SDK

### Launch with Docker
1. Copy configuration file:
   ```bash
   cp .env.example .env
   ```
2. Start all services:
   ```bash
   docker compose up -d --build
   ```
3. Migrations are applied automatically by the backend container on start (`alembic upgrade head`).
4. Populate deterministic seed data:
   ```bash
   docker compose exec backend python -m app.seed.seed_data
   ```

### Default Service URLs & Ports
- **Web Application**: [http://localhost:3000](http://localhost:3000)
- **API Documentation (Swagger / OpenAPI)**: [http://localhost:8000/api/v1/docs](http://localhost:8000/api/v1/docs)
- **Readiness Probe**: [http://localhost:8000/api/v1/health/ready](http://localhost:8000/api/v1/health/ready)

---

## 3. Demonstration Accounts (Seed Data)

All demo accounts use password: `Password123!`

| Role | Email | Organization | Notes |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin@fixflow.com` | Apex Facility Services | Full org admin, staff, inventory, SLA reports |
| **Dispatcher** | `dispatcher@fixflow.com` | Apex Facility Services | Triage, schedule visits, manage estimates |
| **Customer** | `customer@fixflow.com` | Apex Facility Services | Submit requests, approve estimates, reviews |
| **Technician** | `tech@fixflow.com` | Apex Facility Services | Mobile app, accept tasks, write-off materials |
| **Cross-Org User** | `cross@fixflow.com` | Apex & Prime Tech | Customer in Apex, Dispatcher in Prime Tech |

---

## 4. Mobile Android Application

### Local API Connection
- **Android Emulator**: Uses `http://10.0.2.2:8000/api/v1` by default.
- **Physical Device**: Set your computer's LAN IP (e.g. `http://192.168.1.50:8000/api/v1`) in the app settings.

### Building APK
```bash
cd mobile
flutter pub get
flutter build apk --debug
```
The output APK is generated at:
`mobile/build/app/outputs/flutter-apk/app-debug.apk`

---

## 5. Verification & Testing

Run all automated checks (backend, web, mobile):
```bash
./scripts/verify-all.sh
```

Run integration smoke tests against a running backend:
```bash
./scripts/smoke.sh
```

---

## 6. Architecture & Documentation Links
- [System Architecture](docs/ARCHITECTURE.md)
- [API Reference & HTTP Examples](docs/API.md)
- [Product Decisions & Workflow Improvement](docs/PRODUCT_DECISIONS.md)
- [Known Limitations & Security Notes](docs/KNOWN_LIMITATIONS.md)
- [Verification Report](docs/VERIFICATION.md)
- [AI Tooling Usage](docs/AI_USAGE.md)

