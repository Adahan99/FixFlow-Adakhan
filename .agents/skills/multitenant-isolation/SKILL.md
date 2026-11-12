---
name: multitenant-isolation
description: Use whenever writing or reviewing FixFlow backend queries, endpoints, caches, file access, notifications, reports or live streams. Enforces strict organization isolation (org_id on every row, server-side role/ownership checks). Use for any API endpoint, repository function, or security review.
---

# Multi-tenant isolation (FixFlow)

## Rules
1. Every organization-owned table has `organization_id NOT NULL` with an index starting with it.
2. Every request resolves an **OrgContext** (user, membership, role, organization_id) in one FastAPI dependency. The org comes from an explicit header (`X-Organization-Id`) or path, and the server verifies an active membership every time.
3. Every query filters by `organization_id`. Put it in a repository helper so it cannot be forgotten; never fetch by bare ID.
4. Prevent cross-org links with **composite foreign keys**, e.g. `(organization_id, property_id) -> property(organization_id, id)`. Add unique `(organization_id, id)` on parents.
5. Foreign-org IDs return **404** (no existence leak); wrong role inside the org returns **403**; unauthenticated 401.
6. Ownership checks: a customer sees only requests where `created_by = user.id`; technician sees only assigned requests and minimal client data; internal notes hidden from customers.
7. Files: serve only through an authenticated endpoint that re-checks org and request access. Never expose raw storage paths. Generate server-side file names (UUID), never use client file names in paths.
8. Notifications: filter by `recipient_user_id` AND `organization_id`.
9. Reports, audit, SSE/WebSocket streams: scoped by org from the authenticated context, not from query params.
10. Frontend: put organization id in every cache key; clear or isolate the cache on org switch; do not put org data in shared SSR caches.
11. Roles are organization-level only. No global admin.

## Tests to write (E2E-09)
User of org B requests org A's: request, asset, file, inventory item, notification, report, audit, stream -> all denied, body leaks nothing.
