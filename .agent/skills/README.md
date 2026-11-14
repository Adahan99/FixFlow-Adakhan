# Antigravity skills for FixFlow

Twelve skills tuned to the FixFlow requirements (multi-tenant FastAPI + Next.js + Flutter).

| Skill | Use it for |
|---|---|
| fixflow-scope-triage | Prioritizing work, vertical slices, honest status |
| multitenant-isolation | Org isolation in API, files, cache |
| postgres-concurrency | Overlap constraint, stock, idempotency, races |
| lifecycle-state-machine | Ticket transitions + permissions |
| sla-business-hours | SLA, holidays, pause, escalation |
| fastapi-backend-conventions | Backend layout, errors, tooling |
| nextjs-web-conventions | Web app, cache, a11y, scripts |
| flutter-offline-queue | Android offline outbox, conflicts |
| testing-and-verification | Tests, smoke, verify-all |
| delivery-and-docs | Repo layout, PR, docs, seed, video |
| ops-admin-web-design | Next.js ops console look: tokens, shared components, layout, visual QA |
| field-tech-flutter-design | Flutter field app look: M3 theme, shared widgets, screen states, offline UX |

## Install
Project level (recommended), from your project root:

    mkdir -p .agents/skills
    cp -R fixflow-antigravity-skills/* .agents/skills/

Older Antigravity versions use `.agent/skills/` instead of `.agents/skills/`.
Global: `~/.gemini/antigravity/skills/` (some versions: `~/.gemini/config/skills/`).

Restart the agent session afterwards. Skills activate by description; you can also invoke one by name (e.g. `/postgres-concurrency`).
