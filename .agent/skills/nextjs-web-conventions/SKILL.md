---
name: nextjs-web-conventions
description: Use when building the FixFlow web app (Next.js 16, React, TypeScript strict, Bun). Covers role-based layouts, org-scoped caching, forms, accessibility, responsive design, live updates and required package.json scripts.
---

# Next.js web conventions

## Setup
- Next.js 16.x stable, React, TypeScript `strict: true`, **Bun** (`bun install --frozen-lockfile`, commit `bun.lock`).
- Required scripts in `package.json`: `lint`, `typecheck` (`tsc --noEmit`), `test:ci`, `build`.
- API base URL from env (`NEXT_PUBLIC_API_URL`), default `http://localhost:8000`. No secrets in client code.

## Structure
`web/src/app/(customer|dispatcher|admin)/...` with protected layouts per role; central `api` client that attaches the token and the selected organization header; typed responses.

## Rules
1. **Org isolation in cache**: every query key starts with `[orgId, ...]`. On org switch, clear the whole client cache. Do not statically cache or SSR-cache authenticated data across users.
2. Mutations invalidate the affected queries (TanStack Query or equivalent) so no manual browser reload is needed.
3. Live updates: connect an SSE stream with auth; on message or reconnect, invalidate and refetch.
4. Forms: visible labels, inline validation errors (title 5-120, description 20-3000), disabled submit while pending (no double submit), error recovery, confirm dialogs for dangerous actions.
5. Accessibility: keyboard navigation, visible focus ring, semantic HTML, alt text, status shown with text/icon plus color.
6. Responsive: works at desktop and ~375px width; tables collapse to cards.
7. Show session-expired and forbidden states clearly. Server is the authority; hiding buttons is just UX.
8. Charts (14-day new vs completed, priority/category distribution): axis labels, units, dates, legend, tooltips. Data from the API only.
9. English UI complete.

## Tests
Vitest + Testing Library: required-field validation, request list search/filter, protected route redirect, list refreshes after a successful mutation. Tests must have real assertions.
