---
name: lifecycle-state-machine
description: Use when implementing or testing FixFlow service request status transitions, role permissions per transition, cancellation/reopen/blocked flows, and audit of each change. Contains the full allowed-transition table.
---

# Service request lifecycle

Single source of truth: one transition table in code (`app/domain/lifecycle.py`), used by API, tests and UI "allowed actions".

## Allowed transitions
| From | To | Who | Extra rules |
|---|---|---|---|
| SUBMITTED | TRIAGED | dispatcher/admin | |
| TRIAGED | SCHEDULED | dispatcher/admin | valid time, skills match, availability, no overlap |
| SCHEDULED | ACCEPTED | assigned technician | |
| SCHEDULED/ACCEPTED | TRIAGED | technician (decline) or dispatcher (unassign) | frees time, keep history |
| ACCEPTED | IN_PROGRESS | assigned technician only | blocked if a sent estimate is not APPROVED |
| IN_PROGRESS | BLOCKED | technician | reason required |
| BLOCKED | IN_PROGRESS | technician | resolution note required |
| IN_PROGRESS | COMPLETED | technician | note >= 20 chars, >= 1 valid photo, materials consistent |
| COMPLETED | CLOSED | customer; dispatcher/admin with reason | |
| COMPLETED | REOPENED | customer | reason |
| REOPENED | TRIAGED | dispatcher/admin | |
| SUBMITTED | CANCELED | customer, dispatcher/admin | reason for staff |
| TRIAGED/SCHEDULED | CANCELED | dispatcher/admin | reason |

CLOSED and CANCELED are terminal. Anything else -> explicit 409 with code `INVALID_TRANSITION`.

## Rules
- Every transition: one DB transaction = compare-and-set status + status history row + audit event + notification.
- Check: role, org, resource ownership, source state, extra rules. UI hiding is not security.
- Expose `allowed_actions` in the request detail response, computed with the same table.
- Test every allowed edge and a sample of forbidden edges per role (parametrized pytest).
