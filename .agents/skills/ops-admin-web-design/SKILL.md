---
name: "ops-admin-web-design"
description: "Use when building or polishing a Next.js admin/operations dashboard (tables, filters, detail pages, scheduling, charts) so it looks like a calm, consistent production SaaS."
---

# Ops admin web design

Goal: a calm operations console. Neutral base, ONE brand accent, color only where it carries meaning. No gradients, no random colors, no decorative emoji.

## Stack defaults
Tailwind v4, shadcn/ui (Radix), lucide-react, TanStack Query + Table, react-hook-form + zod, Recharts, sonner. Reuse what the project already has.

## Tokens (define first, in globals.css, light + dark)
- Neutral scale (zinc/slate); page bg slightly gray, cards white, 1px borders instead of shadows (shadows only on popover/dialog).
- One accent (e.g. teal-600 or indigo-600) for primary buttons, active nav, links, focus ring.
- Semantic: success green, warning amber, danger red, info blue — status and alerts only.
- Font Geist or Inter; body 14px; scale 12/13/14/16/20/24/30; `tabular-nums` for numbers.
- Spacing on 4px grid; radius 8 (cards) / 6 (inputs, buttons).

## Shared components (build once, use everywhere)
- StatusBadge: one map status -> color + icon + label. Never color alone.
- PriorityBadge, SLA badge with text ("3h 20m left", "Overdue by 1h 05m").
- Money: integer minor units -> Intl.NumberFormat currency; divide only for display.
- DateTime: always the organization's timezone, full date + zone in tooltip.
- PageHeader (title, description, primary action right), DataTable (server pagination, sorting, sticky header, ~44px rows, row click -> detail), FilterBar (search, selects, active chips, Clear all, state in URL), EmptyState, ErrorState (message + request id + Retry), skeletons, ConfirmDialog, FormField (label above, hint, inline error, char counter).

## Layout
- Collapsible left sidebar grouped by role; becomes a Sheet on narrow screens.
- Topbar: current organization switcher always visible, notifications bell with unread count, user menu.
- Detail pages: two columns — main content + timeline left, summary cards (status, SLA, assignment, cost, related entities) right; action bar shows only server-allowed actions; actions needing a reason open a dialog with a required field.
- Schedule: rows = people, columns = hours/days, blocks colored by status with text, unavailable time hatched, conflicts outlined + icon, Day/Week toggle.
- Dashboard: KPI card row, then charts with axis labels, legends, tooltips with units and dates, explicit empty states.

## UX rules
- Every form: disabled + spinner while submitting, no double submit, success toast, keep input on error, map server field errors to fields.
- Every list/page: loading skeleton, empty state with CTA, error state with Retry.
- Destructive actions confirm.
- After mutations invalidate queries; never require a full reload. Include org id in every query key; clear cache on org switch.

## Accessibility & responsive
Keyboard reachable, visible focus ring, Esc closes dialogs, aria-label on icon buttons, alt text, AA contrast, prefers-reduced-motion. Check 1440/1024/768/375 px; tables become cards on narrow screens; no page-level horizontal scroll; truncate long text with tooltip.

## Visual QA (always finish with this)
Run the app with seed data, take Playwright screenshots of key pages at 1440 and 375 px, inspect them, fix overlaps, clipped text, inconsistent spacing or button styles, unreadable charts. Repeat until clean.