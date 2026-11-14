<div align="center">

# 🔧 FixFlow

**Multi-tenant field service management: customers report problems, dispatchers schedule them, technicians fix them from an offline-capable Android app.**

`FastAPI` · `PostgreSQL` · `Next.js` · `Flutter (Android)` · `Docker Compose`

> 🎥 **Video demo:** [https://youtu.be/DEMO_VIDEO_LINK_PLACEHOLDER](https://youtu.be/DEMO_VIDEO_LINK_PLACEHOLDER)

</div>

---

## Contents

1. [What is inside](#1-what-is-inside)
2. [Quick start in 5 minutes (backend + web)](#2-quick-start-in-5-minutes-backend--web)
3. [Demo accounts](#3-demo-accounts)
4. [Mobile app (Android)](#4-mobile-app-android)
5. [How to use the system](#5-how-to-use-the-system)
6. [Guided demo scenario](#6-guided-demo-scenario)
7. [Tests and checks](#7-tests-and-checks)
8. [Troubleshooting](#8-troubleshooting)
9. [Project structure and docs](#9-project-structure-and-docs)
10. [Кратко по-русски](#10-кратко-по-русски)

---

## 1. What is inside

| Part | Who uses it | Stack | Where |
| :--- | :--- | :--- | :--- |
| **Web panel** | Customers, dispatchers, admins | Next.js 16, React 19, TypeScript, Bun | `web/` |
| **REST API** | Web and mobile | FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 17 | `backend/` |
| **Technician app** | Field technicians | Flutter (Android only), Riverpod, drift (SQLite), dio | `mobile/` |

**Main features**

- Request lifecycle driven by the server: `SUBMITTED → TRIAGED → SCHEDULED → ACCEPTED → IN_PROGRESS → COMPLETED → CLOSED` (plus `BLOCKED`, `CANCELED`, `REOPENED`). The apps only show actions the server allows.
- Scheduling with conflict detection (a technician cannot be double-booked), skills and availability.
- SLA clocks, overdue queue, escalation, maintenance plans, estimates and approvals, inventory and material usage.
- Reports: daily flow, distribution by priority/category, technician utilization, costs.
- **Technician app works offline:** jobs are cached, notes and photos are queued and synced later without duplicates (every queued action carries one stable `client_command_id`).
- **Live updates:** a job assigned on the web appears in the app within about 30 seconds (SSE stream with polling fallback).
- **"On my way" (our own feature):** before a visit the technician taps **On my way** in the app and picks an ETA (10/20/30/45 min). The customer sees a live banner with the ETA on the request page and gets a notification; the technician can update the ETA.
- Multi-tenancy: every request is scoped to an organization (`X-Organization-Id`).

```
 Browser (Next.js, :3000)        Android app (Flutter)
        │  same-origin proxy              │  HTTP + bearer token
        └───────────────┬─────────────────┘
                        ▼
                 FastAPI (:8000)  ──►  PostgreSQL (:5432)
```

---

## 2. Quick start in 5 minutes (backend + web)

### Requirements

- **Docker Desktop** (Compose v2). Nothing else is needed for the backend and the web panel.
- Free ports: `3000`, `8000`, `5432`.

### Steps

First open the project folder:

```bash
cd adahan-mamasharipov
```

Run all commands below from that folder (it contains `compose.yaml`).

**1. Create the config file**

```bash
cp .env.example .env          # Windows PowerShell: copy .env.example .env
```

The defaults work as they are (demo-only values).

**2. Build and start everything**

```bash
docker compose up -d --build
```

The first build takes a few minutes. Database migrations run automatically when the backend starts.

**3. Load demo accounts and data**

```bash
docker compose exec backend python -m app.seed.seed_data
```

You should see `Seed complete (demo-only data).` and a line like `Demo history: 20 finished, 4 new, 2 overdue, 4 upcoming requests`. It takes about 30 seconds.

The seed creates users, two technicians with skills and working hours, categories, a stock of materials (one item is low on stock) and a month of demo history: about 30 requests (finished and rated, new, overdue, and upcoming visits), notes, photos, material usage and approved estimates. Reports, the schedule and the technician app are filled right away. Dates are relative to today. Running the seed again is safe: it adds nothing twice.

**4. Open it**

| What | URL |
| :--- | :--- |
| Web panel | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/api/v1/docs |
| Health check | http://localhost:8000/api/v1/health/ready |

Sign in with any account from the next section.

> **Reset everything** (wipes the database, then repeat steps 2–3):
> `docker compose down -v`

---

## 3. Demo accounts

Password for **all** accounts: `demo1234` (demo-only data).

| Role | Email | Organization |
| :--- | :--- | :--- |
| Administrator | `admin@apex.example.com` | Apex Facility Services |
| Dispatcher | `dispatcher@apex.example.com` | Apex Facility Services |
| Customer | `customer@apex.example.com` | Apex Facility Services |
| **Technician (use in the mobile app)** | `tech@apex.example.com` (Tom) | Apex Facility Services |
| Technician (second) | `tech2@apex.example.com` (Sam) | Apex Facility Services |
| Administrator | `admin@prime.example.com` | Prime Tech Maintenance |
| Cross-org user | `cross@example.com` | Customer in Apex, Dispatcher in Prime Tech |

On the web login page you can click a demo account to fill the form.

---

## 4. Mobile app (Android)

The technician app lives in `mobile/`. It is **Android only**: no Firebase, no map keys, no cloud services.

### 4.1 One-time setup

1. Install the **Flutter SDK** (stable) and **Android Studio** (it brings the Android SDK).
2. In Android Studio → *SDK Manager* → *SDK Tools*, install **Android SDK Command-line Tools** and **NDK (Side by side)**.
   The project pins the NDK version in `mobile/android/app/build.gradle.kts` (`ndkVersion`). If Gradle says *"did not install NDK …"*, install that exact version or change the value to the one you have.
3. Check your setup:
   ```bash
   flutter doctor
   cd mobile
   flutter pub get
   ```
4. Make sure the backend is running and seeded (section 2).

### 4.2 Run on a real phone over USB (recommended)

1. On the phone: *Settings → About phone →* tap **Build number** 7 times, then *Developer options →* turn on **USB debugging** (Xiaomi/Redmi: also **Install via USB**; Samsung: turn **Auto Blocker** off).
2. Connect the cable, allow the debugging prompt on the phone, then find the device ID:
   ```bash
   flutter devices
   ```
3. Forward the phone's `localhost:8000` to your computer (repeat after every reconnect of the cable). `adb` is in `<Android SDK>/platform-tools`:
   ```bash
   adb -s <DEVICE_ID> reverse tcp:8000 tcp:8000
   ```
4. Run with hot reload:
   ```bash
   cd mobile
   flutter run -d <DEVICE_ID> --dart-define=API_BASE_URL=http://localhost:8000
   ```
   In the terminal: `r` hot reload · `R` restart · `q` quit.

With `adb reverse` you do not need your computer's IP address or a firewall rule.

### 4.3 Run on an emulator

```bash
flutter emulators --launch <emulator_id>
cd mobile
flutter run -d emulator-5554
```

No extra flags: inside the emulator `http://10.0.2.2:8000` (the default) points to your computer.

### 4.4 Phone and computer on the same Wi-Fi (no cable)

Use your computer's LAN address instead of `localhost`, and allow port 8000 in the firewall:

```bash
flutter run -d <DEVICE_ID> --dart-define=API_BASE_URL=http://192.168.1.50:8000
```

The server address can also be changed on the login screen under **Advanced** (it is remembered).

### 4.5 Sign in and use

Log in as `tech@apex.example.com` / `demo1234`. The job list has three tabs: **Today**, **Upcoming**, **Earlier**. Open a job and use the bottom button for the next allowed step: Accept → Start → add notes, photos and materials → Complete (summary of at least 20 characters, at least one photo, materials confirmed).

### 4.6 Build an APK file

```bash
cd mobile
flutter build apk --debug
```

Result: `mobile/build/app/outputs/flutter-apk/app-debug.apk`. Pass `--dart-define=API_BASE_URL=...` to bake in a server address.

---

## 5. How to use the system

### 5.1 Web panel (http://localhost:3000)

After login you land on the page of your role. If your account belongs to several organizations, pick one first (you can switch it later in the header).

| Role | What you can do |
| :--- | :--- |
| **Customer** | **New request**: title (5+ characters), description (20+), category, property, optional asset, priority, preferred visit time, up to a few photos. Your list shows every request with its status and SLA; when your technician announces **On my way**, a banner with the ETA appears on the request page; open one to see the timeline, notes, estimate (approve or reject it), and to leave a rating after it is closed. |
| **Dispatcher** | **Requests**: filter and search, open a request, triage it (priority, note), see suitable technicians (skills, availability, conflicts) and assign a time slot. **Schedule**: calendar of visits per technician. **Overdue**: requests past their SLA. **Properties**, **Reports** (daily flow, distribution, utilization, costs). Create estimates and close finished work (a reason is required). |
| **Administrator** | Everything a dispatcher does, plus **Catalog** (categories and skills), **Technicians** and **Staff**, **Inventory** (stock, restock, low-stock), **Maintenance** plans (recurring jobs), **Audit** log and **Settings**. |

Typical flow: customer creates a request → dispatcher triages and assigns → technician works in the app → dispatcher closes → customer rates.

### 5.2 Technician app (Android)

| Screen | What it does |
| :--- | :--- |
| **Login** | Email and password. **Advanced** holds the server address (remembered between launches). If you belong to several organizations, an organization picker follows. |
| **Jobs** | Your assigned visits in three tabs: **Today**, **Upcoming**, **Earlier**. Each card shows time window, title, address, status and priority. Pull down to refresh. Search and status filter are at the top. |
| **Job detail** | Address, property, asset, category, priority, visit window, description, estimate, SLA, notes, photos and materials. The big button at the bottom is the next step the server allows: **Accept**, **Start**, **Complete** or **Resume**; the menu holds the rest (**Decline**, **Block** with a reason). **Start** is disabled while an estimate waits for the customer's approval, and the reason is shown. |
| **On my way** | Card on scheduled/accepted visits: choose 10, 20, 30 or 45 minutes and send. The customer is notified at once (needs a connection); afterwards you can update the ETA. |
| **Add note / Add photo** | Text note with an optional photo, or a photo from the camera or gallery. Works offline (see below). |
| **Add material** | Choose an item from the inventory, set the quantity; current stock is shown and a lack of stock is reported inline. Needs a connection. |
| **Complete** | Needs a summary of at least 20 characters, at least one photo and confirmed materials; the button stays disabled until then. |
| **Inbox** | Notifications (new assignment, changes). Unread ones are highlighted; tap one to open the job. A badge shows the unread count. |
| **Profile** | Your name, organization and role, server address, **Outbox** (queued items with count, **Sync now**, Retry and Delete for each item), **Availability** (read-only) and **Log out** (warns if the outbox is not empty). |

**Offline behaviour**

- Jobs you already loaded stay readable without a connection, also after restarting the app. A banner shows you are offline.
- Notes and photos added offline appear at once with **Pending sync** and are sent when the network returns, at app start, on pull-to-refresh or via **Sync now**. Retrying never creates duplicates.
- If the server rejects a queued item (job reassigned, closed, or access lost) it becomes a **Conflict**: the draft is kept, the reason is shown, and you can **Copy text** or **Discard** it.
- Accept, Start, Block, Resume, Complete and materials need a connection and show *Requires connection* when offline.
- If your session expires you are asked to sign in again; queued items are kept.

---

## 6. Guided demo scenario

Good for a screen recording. Put the web panel and the phone side by side.

1. **Customer** (web, `customer@apex.example.com`): *New request* → fill the form, attach a photo → submit.
2. **Dispatcher** (web, `dispatcher@apex.example.com`): open the request → *Triage* → choose technician **Tom Technician** and a time slot → assign. The calendar rejects overlapping visits.
3. **Technician** (phone, `tech@apex.example.com`): the job appears within about 30 seconds with a *New job assigned* message and an Inbox badge. Open it → **Accept**. Before driving to the site tap **On my way**, pick an ETA and confirm: the customer's page shows a banner *"Tom is on the way, arriving in about 20 min"* at once and an *EN_ROUTE* notification arrives. Then **Start**.
4. **Offline test:** switch on airplane mode, add a note and a photo (they show *Pending sync*), close the app, reopen it, switch the network on. Exactly one note and one photo reach the server.
5. Add a material, then **Complete** (summary ≥ 20 characters + photo).
6. **Dispatcher:** close the request with a reason, then open **Reports** for the numbers.

---

## 7. Tests and checks

| What | Command |
| :--- | :--- |
| Mobile: format, analyze, tests | `cd mobile && dart format --output=none --set-exit-if-changed lib test && flutter analyze && flutter test --timeout=60s` |
| One mobile test file | `flutter test test/screens_test.dart --timeout=60s` |
| Everything (backend, web, mobile) | `./adahan-mamasharipov/scripts/verify-all.sh` |
| API smoke test against a running backend | `./adahan-mamasharipov/scripts/smoke.sh` |

Mobile tests use fake HTTP and an in-memory database; they cover list/detail rendering, the server-driven primary action, offline queue survival after restart, retries reusing `client_command_id`, `403/404/409 → CONFLICT` with the draft kept, online-only actions disabled offline, and the Complete rules.

---

## 8. Troubleshooting

| Problem | Fix |
| :--- | :--- |
| Web says *Incorrect email or password* | The database is empty. Run the seed command from section 2, step 3. |
| App: *Can't reach the server* | 1) Backend running? 2) Run `adb reverse tcp:8000 tcp:8000` again. 3) Login screen → **Advanced** → server URL must be `http://localhost:8000` (phone over USB) or `http://10.0.2.2:8000` (emulator). |
| `flutter devices` does not show the phone | Check the cable (use a data cable), USB mode *File transfer*, **USB debugging** on, accept the prompt. Samsung: turn off **Auto Blocker**. Run `adb kill-server`, then `adb devices`. |
| I do not see my jobs in the app | Check the **Upcoming** tab (the list opens on *Today*), pull down to refresh, and make sure you are signed in as the technician the job is assigned to. |
| Gradle: *NDK … did not install* | Install the NDK version from `mobile/android/app/build.gradle.kts`, or set `ndkVersion` to the one you have. |
| `flutter test` fails with *cannot delete sqlite3.dll* | A leftover test process holds the file. Stop `flutter_tester` / `dart` in Task Manager and rerun. |
| Port 3000 / 8000 / 5432 is already in use | Stop the other program, or change `WEB_PORT` / `API_PORT` / `POSTGRES_PORT` in `.env`. |
| Logs show repeated *password authentication failed for user "fixflow"* | An old process outside Docker (for example a local `uvicorn`) uses an outdated password. Stop it, or run `docker compose down -v` and start again. |

---

## 9. Project structure and docs

```
.
├── backend/      FastAPI app, Alembic migrations, seed data, tests
├── web/          Next.js web panel (customer, dispatcher, admin)
├── mobile/       Flutter Android technician app
├── scripts/      verify-all.sh, smoke.sh
├── docs/         architecture, API reference, decisions, limitations
└── compose.yaml  db + backend + web
```

- [System architecture](adahan-mamasharipov/docs/ARCHITECTURE.md)
- [API reference and HTTP examples](adahan-mamasharipov/docs/API.md)
- [Product decisions](adahan-mamasharipov/docs/PRODUCT_DECISIONS.md)
- [Known limitations and security notes](adahan-mamasharipov/docs/KNOWN_LIMITATIONS.md)
- [Verification report](adahan-mamasharipov/docs/VERIFICATION.md)
- [AI tooling usage](adahan-mamasharipov/docs/AI_USAGE.md)

---

## 10. Кратко по-русски

**Бэкенд и веб** (нужен только Docker):

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec backend python -m app.seed.seed_data
```

Веб: http://localhost:3000, API: http://localhost:8000/api/v1/docs. Все аккаунты (см. раздел 3) с паролем `demo1234`.

**Мобильное приложение на телефоне** (USB-отладка включена):

```bash
flutter devices                                   # узнать ID телефона
adb -s <ID> reverse tcp:8000 tcp:8000             # проброс порта (после каждого переподключения кабеля)
cd mobile
flutter run -d <ID> --dart-define=API_BASE_URL=http://localhost:8000
```

Логин техника: `tech@apex.example.com` / `demo1234`. Новые заявки смотрите на вкладке **Upcoming**. На эмуляторе запускайте просто `flutter run -d emulator-5554`. Если приложение пишет «Can't reach the server», повторите `adb reverse` и проверьте адрес в **Advanced** на экране входа.
