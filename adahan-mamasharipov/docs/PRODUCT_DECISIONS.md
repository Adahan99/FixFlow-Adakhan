# Product Decisions & Original Workflow Improvement

## 1. Original Workflow Improvement (WEB-09)

### Smart Technician Dispatch Recommendation Engine
- **User Problem**: In high-volume service organizations, dispatchers waste valuable minutes manually comparing technician work hours, cross-referencing category skill matrices, inspecting past vacation calendars, and calculating existing workload percentages.
- **Workflow Improvement**: An automated Candidate Scoring and Pre-Validation Assistant embedded directly within the Dispatcher's Triage drawer.
  1. Filters technicians who satisfy 100% of the service category's required skills.
  2. Evaluates calendar availability on the target date, automatically excluding scheduled leaves.
  3. Sorts candidates by lowest current weekly utilization percentage to prevent technician burnout and balance team load.
  4. Pre-validates conflicts in real-time, giving dispatchers instant visual confidence before confirming an assignment.
- **Verification**: Verified via test cases ensuring candidates with missing skills or overlapping assignments receive clear warning badges.

---

## 2. Technical & Product Trade-offs

1. **Trade-off 1: Optimistic vs. Pessimistic Concurrency for Inventory Deductions**
   - *Choice*: Pessimistic row-level locking (`SELECT ... FOR UPDATE`) combined with client-generated idempotent UUID tokens (`client_command_id`).
   - *Alternative*: Optimistic concurrency version numbers.
   - *Rationale*: Field technicians working in environments with spotty network connections might submit identical retry requests. Pessimistic locking combined with persistent command UUIDs guarantees zero double-spend without forcing client-side retry loops.

2. **Trade-off 2: Integer Tyiyn vs. Decimal Storage for Currency**
   - *Choice*: Storing all monetary amounts in integer tyiyn (1 KGS = 100 tyiyn).
   - *Alternative*: Using `NUMERIC(12, 2)` or floating point.
   - *Rationale*: Eliminates floating point inaccuracies and simplifies JSON serialization across Python, TypeScript, and Dart.

3. **Trade-off 3: Server-side SLA Calendar Computation vs. Continuous Background Workers**
   - *Choice*: Dynamic SLA deadline calculation upon ticket creation and priority changes, backed by an on-demand audit and escalation scanner (`/reports/dashboard` and CLI check).
   - *Alternative*: Continuous 1-second polling background daemon.
   - *Rationale*: Eliminates unnecessary CPU consumption while guaranteeing deterministic, reproducible SLA deadline timestamps according to exact organization working hours and holiday lists.

