#!/bin/sh
# Apply versioned migrations before serving (TECH-06). A failure aborts the container start,
# so a broken schema never reaches readiness.
set -eu

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  echo '{"level":"INFO","logger":"entrypoint","message":"applying database migrations"}'
  alembic upgrade head
fi

if [ "$#" -gt 0 ] && [ "$1" = "uvicorn" ] && [ -n "${WEB_CONCURRENCY:-}" ]; then
  exec "$@" --workers "${WEB_CONCURRENCY}"
fi
exec "$@"
