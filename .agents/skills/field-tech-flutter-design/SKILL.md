---
name: "field-tech-flutter-design"
description: "Use when building or polishing a Flutter Android app for field workers (job lists, job detail, photos, offline queue) so it is clear, robust offline and visually consistent with the web panel."
---

# Field technician Flutter app design

Goal: large, clear controls usable on site, honest states, works offline, same brand family as the web panel.

## Theme
- Material 3, `ColorScheme.fromSeed` with the SAME brand color as the web app; light + dark.
- Default M3 typography; titleLarge for screen titles, bodyMedium for text; tabular figures for times and numbers.
- Spacing 4/8/12/16/24; outlined or tonal cards, no heavy shadows.
- Touch targets >= 48dp; layouts survive textScaleFactor 1.3; Semantics labels on icon buttons.

## Shared widgets (lib/ui/)
StatusChip and PriorityChip (icon + text, same semantic colors as web), SlaChip with text, MoneyText (integer minor units -> formatted currency), DateTimeText (organization timezone), SectionCard, EmptyView, ErrorView with Retry, OfflineBanner ("Offline — showing data synced at 14:32"), PendingSyncBadge, ConfirmSheet.

## Navigation & screens
- NavigationBar: Jobs, Inbox, Profile.
- Jobs list grouped Today / Upcoming / Earlier, pull-to-refresh; card shows title, address, visit window, priority, status, SLA, pending-sync count.
- Job detail: header (title, status, priority, SLA) + section cards (Visit, Location with Copy and geo: intent, Asset, Description, Estimate, Timeline, Notes, Photos, Materials). One pinned primary button for the next server-allowed action; secondary actions in a menu.
- Multi-field actions (complete, add note) in bottom sheets with live validation; button enabled only when requirements are met; server remains the source of truth.

## States on every screen
loading, empty, error + Retry, forbidden, session expired (re-login without losing queued work), offline, sync conflict. Show success only after the server confirms.

## Offline queue pattern
- Cache last synced jobs locally; readable without network.
- Outbox rows: id, client_command_id (UUID created once at action time), type, target id, payload, file path, status PENDING/SENDING/FAILED/CONFLICT, created_at, attempts, last_error.
- Copy photos into the app's persistent directory before queueing.
- Sync on reconnect, on app start and on demand; same client_command_id on every retry; SENDING rows reset to PENDING on start; backoff on network errors.
- 403/404/409 caused by reassignment, closure or lost access -> CONFLICT: keep the draft, show reason, offer Copy text / Discard with confirmation. Never drop or publish silently.
- Online-only actions are disabled offline with a "Requires connection" explanation.

## Visual QA
Run on an emulator with seed data; walk the main flow and the offline flow (airplane mode -> add note/photo -> restart -> reconnect). Capture screenshots at 360x640 dp and a normal size; fix overflow, clipped text, small targets, inconsistent spacing. If no emulator, add golden tests for key widgets.