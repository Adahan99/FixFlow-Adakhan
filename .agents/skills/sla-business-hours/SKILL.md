---
name: sla-business-hours
description: Use when implementing FixFlow SLA deadlines, business-hours calculation, holidays, estimate pause, priority change recalculation, at-risk/overdue status, escalation notifications, or the local overdue-scan command.
---

# SLA with business hours

## Spec
- Budget (business hours): HIGH 8, NORMAL 24, LOW 48. Default Mon-Fri 09:00-18:00 in organization timezone (Asia/Bishkek, UTC+6); weekends closed; holidays excluded.
- Clock starts at request creation. Paused while an estimate is AWAITING_APPROVAL.
- Status: ON_TRACK, AT_RISK (remaining <= 25% of budget), OVERDUE (remaining < 0).
- Priority change: new budget minus already used business minutes; audit it.
- On COMPLETED freeze the SLA result.

## Implementation guide
1. Work in **integer minutes**. Store timestamps in UTC, compute in org IANA timezone using `zoneinfo`.
2. Write one pure function `business_minutes_between(start, end, schedule, holidays)`, and the inverse `add_business_minutes(start, minutes, schedule, holidays)` to get the due date. Pure = easy to test.
3. Keep an `sla_event` history (CREATED, PAUSED, RESUMED, PRIORITY_CHANGED, COMPLETED) so consumed time can be recomputed exactly; used = business minutes outside paused intervals.
4. Remaining = budget - used. Due date = add remaining business minutes from now (skipping pauses).
5. CLI: `uv run python -m app.cli sla-scan [--as-of ISO]` finds newly overdue requests and inserts one escalation notification each, protected by a unique key (idempotent on rerun).

## Tests (E2E-07)
- HIGH created Friday 17:00 -> due rolls over the weekend to Monday.
- Holiday on Monday pushes to Tuesday.
- Estimate pause does not consume time.
- Running `sla-scan` twice creates one escalation.
