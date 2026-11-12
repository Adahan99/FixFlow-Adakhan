#!/usr/bin/env bash
set -euo pipefail

echo "============================================="
echo "=== Running Full FixFlow Verification Suite ==="
echo "============================================="

# 1. Backend Verification
echo ""
echo ">>> [1/3] Verifying Backend (Python / uv / ruff / pytest)..."
(
  cd "$(dirname "$0")/../backend"
  uv sync --frozen
  uv run ruff check .
  uv run ruff format --check .
  # uv run ty check . || true
  uv run pytest -q
)
echo ">>> Backend checks PASSED."

# 2. Web Frontend Verification
echo ""
echo ">>> [2/3] Verifying Web (Bun / Next.js / ESLint / TypeScript / Vitest)..."
(
  cd "$(dirname "$0")/../web"
  bun install --frozen-lockfile
  bun run lint
  bun run typecheck
  bun run test:ci
  bun run build
)
echo ">>> Web checks PASSED."

# 3. Mobile Android Verification
echo ""
echo ">>> [3/3] Verifying Mobile (Flutter / Dart / APK)..."
(
  cd "$(dirname "$0")/../mobile"
  flutter pub get
  dart format --output=none --set-exit-if-changed lib test
  flutter analyze
  flutter test
  flutter build apk --debug
)
echo ">>> Mobile checks PASSED."

echo ""
echo "============================================="
echo "=== ALL CHECKS PASSED SUCCESSFULLY! ==="
echo "============================================="

