# AI assistants usage and verification

In accordance with DOC-06, this document lists the AI tools used during development and how their
output was checked.

## 1. AI tooling employed

- **Google Antigravity Assistant**: project scaffolding, schema definition from the FixFlow 2.0
  specification, boilerplate for Next.js and Flutter, initial test setup.
- **Claude Code (Anthropic)**: the Android technician app (screens, offline outbox, sync, live updates),
  its tests, the demo seed data and demo history, the **On my way** feature across backend, web and app,
  the README and the documentation updates, and local debugging sessions.

## 2. Verification methodology

Nothing generated was accepted without running it.

- **Static checks:** `ruff check` and `ruff format`, `tsc --noEmit`, `flutter analyze`,
  `dart format --set-exit-if-changed`.
- **Automated tests:** backend pytest against a real PostgreSQL (isolation between organizations,
  lifecycle, concurrency of schedules and stock, SLA calculations), web vitest, mobile widget and unit
  tests with fake HTTP and an in-memory database.
- **Manual runs:** the stack was started from empty volumes with Docker Compose, seeded, and the flows
  were exercised against the real API and on physical Android phones. Results are listed in
  [VERIFICATION.md](VERIFICATION.md), including what was not verified.
- **Review:** generated SQL migrations, constraints and state transitions were read against the
  specification; failing or flaky checks are reported instead of hidden (see
  [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)).
