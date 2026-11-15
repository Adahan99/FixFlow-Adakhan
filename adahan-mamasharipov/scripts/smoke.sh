#!/usr/bin/env bash
set -euo pipefail

API_URL="${API_URL:-http://localhost:8000/api/v1}"

echo ">>> [Smoke] Verifying FixFlow API health..."
READY_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "${API_URL}/health/ready" || echo "000")
if [ "$READY_STATUS" != "200" ]; then
  echo "ERROR: Backend readiness probe failed with status $READY_STATUS"
  exit 1
fi
echo "Backend is ready (HTTP 200)."

echo ">>> [Smoke] Seeding demo-only data (idempotent)..."
if ! docker compose exec -T backend python -m app.seed.seed_data; then
  echo "ERROR: seeding failed"
  exit 1
fi

echo ">>> [Smoke] Signing in as the demo-only seed customer..."
LOGIN_RESP=$(curl -s -X POST "${API_URL}/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"${SMOKE_EMAIL:-customer@apex.example.com}\",\"password\":\"${SMOKE_PASSWORD:-demo1234}\"}")

TOKEN=$(echo "$LOGIN_RESP" | grep -o '"access_token":"[^"]*' | cut -d'"' -f4 || echo "")
# Organization of the first membership (the seed customer has exactly one).
ORG_ID=$(echo "$LOGIN_RESP" | grep -o '"organization_id":"[^"]*' | head -n 1 | cut -d'"' -f4 || echo "")

if [ -z "$TOKEN" ] || [ -z "$ORG_ID" ]; then
  echo "ERROR: Failed to authenticate customer user. Response: $LOGIN_RESP"
  exit 1
fi
echo "Authenticated customer successfully."

echo ">>> [Smoke] Testing expected permission rejection (Customer accessing Admin-only Audit endpoint)..."
FORBIDDEN_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "${API_URL}/audit" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Organization-Id: ${ORG_ID}" || echo "000")

if [ "$FORBIDDEN_STATUS" != "403" ]; then
  echo "ERROR: Expected HTTP 403 Forbidden for customer accessing /audit, but got $FORBIDDEN_STATUS"
  exit 1
fi
echo "Access control test PASSED (received expected HTTP 403 Forbidden)."

echo ">>> [Smoke] Smoke test suite PASSED!"

