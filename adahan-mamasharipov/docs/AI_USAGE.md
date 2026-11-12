# AI Assistants Usage & Verification

In accordance with DOC-06, this document details the AI tools employed during development and the verification methodology applied to all generated outputs.

## 1. AI Tooling Employed
- **Google Antigravity Assistant**: Used for project scaffolding, schema definition according to the FixFlow 2.0 technical specification, boilerplate generation for Next.js and Flutter, and initial test setup.

## 2. Verification Methodology
- **Automated Linting & Type Checking**:
  - Python: `ruff check .`, `ruff format --check .`
  - Web: TypeScript strict mode compiler (`tsc --noEmit`), ESLint
  - Mobile: `dart format --output=none --set-exit-if-changed lib test`, `flutter analyze`
- **Unit & Concurrency Verification**:
  - Independent unit tests for working hour SLA calculations.
  - Verification of database isolation invariants across tenants.
  - Concurrency checks for overlapping technician schedules and material deductions.
- **Manual Review**:
  - Review of all generated SQL migrations, constraints, and business logic state transitions against the specification rules.

