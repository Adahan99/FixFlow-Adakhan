# Cleanup plan (phase C)

> Working file, not part of the submission (DEL-04 does not list it). Delete together with
> `docs/AUDIT.md` before opening the PR.
> Date: 2026-11-13. Evidence = grep over the repository, `git ls-files`, `bunx knip`,
> `uvx deptry .`, `ruff --select F401,F841`, `flutter analyze`, OpenAPI from `app.main:app`.

## Inventory summary

- Git repository root: `C:/Users/comph/Project` (171 tracked files). Submission folder:
  `adahan-mamasharipov/`.
- Nested `.git`: none in the project (only inside the local uv cache `.uv-cache/sdists-v10/.git`,
  untracked).
- Tracked build artifacts, caches, `.env`, local databases, APKs, logs: **none**. All of them exist
  only locally and are already ignored: `web/.next` (147 MB), `web/node_modules` (588 MB),
  `backend/.venv` (146 MB), `mobile/build` (51 MB), `mobile/.dart_tool`, `backend/.pytest_cache`,
  `backend/.ruff_cache`, `backend/uploads` (8 test images from a host-run API),
  `web/tsconfig.tsbuildinfo`, `web/next-env.d.ts`, `mobile/.idea`, `mobile/android/local.properties`,
  `*.iml`, `.env`.
- Non-Android Flutter platforms (`ios/`, `web/`, `linux/`, `macos/`, `windows/`) and the
  `flutter create` counter: already absent. Next.js starter assets (`public/*.svg`): already absent
  (no `public/` folder).
- Cloud SDKs (Supabase, Firebase, …): none (`grep -ri "supabase\|firebase"` → no hits outside docs).
- Largest tracked files: `backend/uv.lock` 289 KB, `web/bun.lock` 153 KB,
  `alembic/versions/0001_initial_schema.py` 86 KB, `docs/AUDIT.md` 59 KB.

## Classification

### Repository root (outside the submission folder)

| Path | Group | Evidence | Action |
| --- | --- | --- | --- |
| `README.md` (root) | UNSURE | Pointer to the personal README. In the shared repository the root README belongs to the organizers (DEL-01); this local one must not overwrite theirs. | Ask |
| `PROJECT_ROADMAP_PROMPT.md` (root) | UNSURE (DELETE candidate) | Points to `adahan-mamasharipov/PROJECT_ROADMAP_PROMPT.md`, which does not exist (broken link). Not referenced anywhere. | Ask |
| `start-all.bat` | UNSURE | Committed by the owner in `f5eb22b`. Local Windows launcher (host uv + `bun run dev`); depends on `.uv-python/.uv-cache`. Not part of DEL-04, outside the personal folder. | Ask |
| `.agent/skills/`, `.agents/skills/` | UNSURE | Agent skills (identical copies for two tool versions). Not product code, outside the personal folder. | Ask |
| `.claude/skills/` | UNSURE | Untracked; added in this session (two design skills). | Ask whether to commit |
| `.gitignore` (root) | UNSURE | Overlaps with `adahan-mamasharipov/.gitignore`; in the shared repository root files are the organizers'. | Ask |
| `.env` (root), `.uv-cache/`, `.uv-python/` | KEEP locally | Untracked and ignored; used by `start-all.bat`. | None |

### Submission folder

| Path | Group | Evidence | Action |
| --- | --- | --- | --- |
| `README.md`, `compose.yaml`, `.env.example`, `.gitattributes`, `.gitignore` | KEEP | DEL-04, TECH-04/05 | — |
| `backend/{pyproject.toml,uv.lock,alembic/,app/,tests/}` | KEEP | DEL-04 | — |
| `backend/README.md` | KEEP | `pyproject.toml: readme = "README.md"` | — |
| `backend/Dockerfile`, `.dockerignore`, `docker-entrypoint.sh` | KEEP | `compose.yaml` build context | — |
| `backend/app/**` modules | KEEP | `ruff --select F401,F841` clean; every router is included in `api/v1/router.py`; every service is imported by a router or test | — |
| dependency `python-dateutil` | DELETE | No import anywhere (`grep -rn dateutil`) | Removed, `uv.lock` updated |
| dependency `psycopg[binary]` | MOVE | Imported only by `tests/conftest.py` | Moved to the `dev` group |
| deptry DEP002 for `uvicorn`, `asyncpg`, `email-validator`, `python-multipart`, `pyjwt`, `pillow`, `argon2-cffi` | KEEP (false positive) | Runtime server (Dockerfile CMD), SQLAlchemy driver in `DATABASE_URL`, `EmailStr`, `UploadFile/Form`, import names `jwt`/`PIL`/`argon2` | — |
| deptry DEP001 `starlette` | KEEP | Transitive dependency of FastAPI | — |
| settings `DEFAULT_TIMEZONE`, `API_V1_PREFIX`, `ALLOWED_IMAGE_TYPES` + `DEFAULT_TIMEZONE` in compose/.env.example | DELETE | Read by nothing (`grep -rn` over `app/`, `tests/`, `alembic/`) | Removed |
| `web/{package.json,bun.lock,src/,Dockerfile,.dockerignore,eslint.config.mjs,next.config.ts,postcss.config.mjs,tailwind.config.ts,tsconfig.json,vitest.config.mts,vitest.setup.ts}` | KEEP | Build/lint/test configuration, DEL-04 | — |
| `web` deps `clsx`, `tailwind-merge`, `@testing-library/react`, `@testing-library/user-event` | DELETE | `bunx knip`: unused | Removed, `bun.lock` updated |
| `web/src/app/page.tsx` (landing) | KEEP | Entry route linking to login and role areas | Removed unused `Wrench` import |
| Hardcoded technicians/UUIDs in `dispatcher/page.tsx`, `dispatcher/schedule/page.tsx` | DELETE | Fake data (PROD-02) | Replaced with `/candidates` and `/schedule` |
| Inventory and maintenance tabs in `admin/page.tsx` | DELETE | Call `/inventory`, `/inventory/{id}/restock`, `/maintenance`, `/maintenance/generate` — not in OpenAPI | Removed |
| Prefilled password and links to non-existent `*@fixflow.com` accounts in `login/page.tsx` | DELETE | Seed accounts are `*@apex.example.com`; SEC-03 | Removed |
| `web/src/lib/types.ts` | KEEP, rewritten | Was out of sync with OpenAPI (`ADMIN` vs `ORG_ADMIN`, flat `sla_status`, missing `Page<T>`) | Rewritten from OpenAPI |
| `mobile/{pubspec.yaml,pubspec.lock,lib/,test/,android/,analysis_options.yaml,.metadata}` | KEEP | DEL-04, Flutter tooling | — |
| dependency `intl` | DELETE | No import in `lib/` or `test/` | Removed, `pubspec.lock` updated |
| dependency `material_ui` | KEEP | Imported by every widget file (official Material package) | — |
| `mobile/lib/core/sync_queue.dart` (`enqueueNote`, `removeAction`) | UNSURE | Never called; only `getQueue()` is used for a counter that is therefore always 0. Draft of the MOB-05 outbox on `shared_preferences` (the target design uses a local database). | Ask |
| `mobile/test/widget_test.dart` | KEEP | Tests the real login screen, not the counter template | — |
| `scripts/verify-all.sh`, `scripts/smoke.sh` | KEEP | QA-05, QA-08 | smoke fixed to real seed account |
| `docs/{ARCHITECTURE,API,PRODUCT_DECISIONS,KNOWN_LIMITATIONS,VERIFICATION,AI_USAGE}.md` | KEEP | DEL-04 | `API.md` examples rewritten to the real contract |
| `docs/AUDIT.md` | UNSURE | Working file ("delete before the PR"), committed by the owner | Ask: delete now or before PR |
| `docs/CLEANUP_PLAN.md` | KEEP until PR | This file | Delete before PR |

## Cross-component consistency (C.5)

| Check | Before | After |
| --- | --- | --- |
| Roles | web `ADMIN`; backend `ORG_ADMIN` | web `ORG_ADMIN` |
| Statuses / priorities / SLA | values equal; web read non-existent `sla_status`, `description`, `triage_notes` on list items | web reads `sla.status`, `RequestSummary` fields |
| Login response | web, mobile, smoke and API.md used `active_organization_id` / `role` (never returned) | all use `memberships[]` |
| Endpoints | web: `/inventory*`, `/maintenance*`, `GET /assignments`, `/organizations/members`, `POST /files/upload/{id}`, `POST /requests/{id}/triage`; mobile: `GET /assignments` | only endpoints present in OpenAPI |
| Request fields | `desired_visit_window_*`, `technician_id`, `priority_change_reason`, `triage_notes`, `file_type` | `desired_window_*`, `technician_profile_id`, `reason`, `note`, `kind` |
| Organization header | `X-Organization-ID` in clients/docs | `X-Organization-Id` (as in OpenAPI; HTTP headers are case-insensitive, so this is consistency only) |
| Money | no client code handles money after the inventory tab removal | — |
| Dates | browser timezone (`toLocaleString`, `new Date(local).toISOString()`) | organization timezone in web; mobile shows no dates yet |
| Env names | `DEFAULT_TIMEZONE` passed but unused; mobile URL only via an unreachable prefs key | removed; `--dart-define=API_BASE_URL` |
| Ports / services | `db`, `backend`, `web`; 8000/3000 overridable | unchanged (already correct) |
| Local `.env` files (untracked) | contain keys that compose does not read (`POSTGRES_HOST`, `DATABASE_URL`, `DATABASE_URL_SYNC`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `UPLOAD_DIR`) | not edited (local secrets); regenerate from `.env.example` |
