---
name: delivery-and-docs
description: Use when preparing the FixFlow submission - repo folder layout, git branch and PR rules, README, required docs files, seed data, demo video checklist and deadline timing. Use before committing, before opening the PR, and when writing any docs/*.md file.
---

# Delivery and docs

## Repo rules
- Everything inside ONE folder `name-surname/` (lowercase latin). Never touch the repo root or other folders. No nested `.git`.
- Branch `submission/name-surname`; PR to `main` titled `FixFlow: Name Surname`; do not merge it yourself.
- Structure: `README.md, compose.yaml, .env.example, backend/{pyproject.toml,uv.lock,alembic/,app/,tests/}, web/{package.json,bun.lock}, mobile/{pubspec.yaml,pubspec.lock,lib/,test/,android/}, scripts/{verify-all.sh,smoke.sh}, docs/{ARCHITECTURE,API,PRODUCT_DECISIONS,KNOWN_LIMITATIONS,VERIFICATION,AI_USAGE}.md`.
- Do not commit: build outputs, APKs, caches, local DBs, `.env` with secrets, real personal data. Use meaningful commit messages.
- Timeline (Asia/Bishkek): repo access Sun 15 Nov 16:00; last commit and non-draft PR before 18:00. Prepare everything locally first and keep the local git history.

## README (top = YouTube link)
Description, feature status (honest), versions tested, env setup, run (`docker compose up`), migrate/seed, URLs/ports, demo accounts (marked demo-only), Android emulator/phone setup and APK path, tests, smoke, links to docs and limitations.

## Docs content
- ARCHITECTURE: components, DB/files, data flows, org isolation, concurrency protection.
- API: endpoint overview plus real HTTP examples (login, create request, assign, conflict 409, offline command retry).
- PRODUCT_DECISIONS: one working original feature, user problem, behavior, verification, >= 3 trade-offs.
- KNOWN_LIMITATIONS: unfinished items and >= 3 security/reliability risks with how to reproduce.
- VERIFICATION: real commands and results.
- AI_USAGE: which assistants, how outputs were verified.
- Code, API fields and docs in English.

## Seed
Deterministic, idempotent (rerun does not duplicate): 2 orgs, 5 customers, 3 dispatchers/admins, 6 technicians, 10 properties, 15 assets, 8 categories, 20 inventory items, 50+ requests across all statuses, 3 maintenance plans, one low-stock item, one user in both orgs with different roles. Demo passwords marked disposable.

## Video (~5 min)
Create request on web -> dispatcher assigns -> technician acts in Android -> backend update visible -> one conflict or offline scenario -> original feature -> tests/CI -> one engineering decision. No real secrets on screen.
