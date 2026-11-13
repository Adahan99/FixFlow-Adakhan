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

## 3. Demonstration Accounts (demo-only seed data)

Password for all demo accounts: `Demo-Pass-123!` (disposable, demo-only).

| Role | Email | Organization |
| :--- | :--- | :--- |
| Administrator | `admin@apex.example.com` | Apex Facility Services |
| Dispatcher | `dispatcher@apex.example.com` | Apex Facility Services |
| Customer | `customer@apex.example.com` | Apex Facility Services |
| Technician | `tech@apex.example.com` | Apex Facility Services |
| Administrator | `admin@prime.example.com` | Prime Tech Maintenance |
| Cross-org user | `cross@example.com` | Customer in Apex, Dispatcher in Prime Tech |

---

## 4. Mobile Android Application

### Local API Connection
The API URL is fixed at build time with `--dart-define=API_BASE_URL=...` (no secrets are built into the APK).
- **Android Emulator**: default `http://10.0.2.2:8000/api/v1` (the host machine as seen from the emulator).
- **Physical Device**: build with your computer's LAN address, e.g.
  `flutter build apk --debug --dart-define=API_BASE_URL=http://192.168.1.50:8000/api/v1`.
  CORS does not apply to the native app, so no backend change is needed.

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

