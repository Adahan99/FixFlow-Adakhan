---
name: flutter-offline-queue
description: Use when building the FixFlow Android technician app in Flutter. Covers state management choice, local persistent storage, offline outbox for notes and photos with stable client command IDs, sync conflict handling, and online-only actions.
---

# Flutter technician app: offline outbox

## Stack (pick once, document in docs/ARCHITECTURE.md)
Riverpod (state), Dio or http (API), **drift** or sqflite (persistent local DB), connectivity_plus. Use `10.0.2.2:8000` for the Android emulator; physical device uses the PC LAN IP. API URL is a runtime setting, never a secret baked into the APK.

## Local tables
- `tasks_cache` (last synced assignments for offline read)
- `outbox` (id = client_command_id UUID generated **once at creation**, type NOTE|PHOTO, request_id, payload, local_file_path, created_at, status PENDING|SYNCING|CONFLICT|FAILED, last_error)

## Behavior
1. Offline allowed only for notes and photos on already-loaded assigned tasks. Show "Pending sync" with queued time and Retry / Delete actions.
2. Online-only (disabled offline with an explanation): accept, status changes, start work (estimate check), material deduction.
3. Sync on connectivity restore and on app start: send each item with its stable `client_command_id`. Retrying the same ID must create exactly one note/file (server enforces; see `postgres-concurrency`).
4. On 409/403/404 (reassigned, closed, access lost): mark CONFLICT, **keep the draft**, show the reason, and require an explicit user decision (keep/export/discard) before deleting.
5. Never show success when the server rejected; handle loading, empty, error, forbidden, session expired, offline.
6. Outbox must survive app restart (E2E-04). Photos are copied into app storage before queuing.

## Tests
Widget/unit tests: task list renders, outbox persists across restart (reopen DB), idempotent retry uses the same ID, conflict keeps the draft.

## Build
```
flutter pub get && dart format --output=none --set-exit-if-changed lib test && flutter analyze && flutter test && flutter build apk --debug
```
