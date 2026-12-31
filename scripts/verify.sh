#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
bun="${BUN_BIN:-bun}"
uv="${UV_BIN:-uv}"
cd "$root"
if [[ -z "${TEST_DATABASE_URL:-}" ]]; then
  echo "TEST_DATABASE_URL must point to an isolated PostgreSQL database" >&2
  exit 2
fi
if [[ -n "${DATABASE_URL:-}" ]]; then
  export NW016R_DEVELOPMENT_DATABASE_URL="$DATABASE_URL"
fi
export DATABASE_URL="$TEST_DATABASE_URL"
export NW016R_MIGRATION_TEST_DATABASE_URL="$TEST_DATABASE_URL"
docker compose up -d --wait postgres
(
  cd apps/api
  "$uv" sync --locked
  "$uv" run --locked python tests/verify_database.py
)
(
  cd apps/api
  "$uv" run --locked alembic upgrade head
  "$uv" run --locked alembic current
  "$uv" run --locked ruff check .
  "$uv" run --locked ruff format --check .
  "$uv" run --locked pyright src tests
  "$uv" run --locked pytest -q
  "$uv" build
)
(
  cd apps/api
  API_INTERNAL_URL=http://127.0.0.1:8000 \
    "$uv" run --locked uvicorn api.main:app --host 127.0.0.1 --port 8000 \
    >/tmp/nirwaste-api.log 2>&1 &
  api_pid=$!
  cd ../web
  "$bun" install --frozen-lockfile
  "$bun" run lint
  "$bun" run format:check
  "$bun" run typecheck
  "$bun" run build
  API_INTERNAL_URL=http://127.0.0.1:8000 \
    "$bun" run start --hostname 127.0.0.1 --port 3000 \
    >/tmp/nirwaste-web.log 2>&1 &
  web_pid=$!
  trap 'kill "$web_pid" "$api_pid" 2>/dev/null || true; wait "$web_pid" "$api_pid" 2>/dev/null || true' EXIT
  for attempt in {1..50}; do
    if curl --fail --silent http://127.0.0.1:8000/health/live >/dev/null; then break; fi
    sleep 0.2
  done
  curl --fail --silent http://127.0.0.1:8000/health/live >/dev/null || {
    cat /tmp/nirwaste-api.log >&2
    echo "API smoke server did not become ready" >&2
    exit 1
  }
  for attempt in {1..50}; do
    if curl --fail --silent http://127.0.0.1:3000/ >/dev/null; then break; fi
    sleep 0.2
  done
  SMOKE_WEB_URL=http://127.0.0.1:3000 "$bun" run test:smoke || {
    cat /tmp/nirwaste-api.log /tmp/nirwaste-web.log >&2
    exit 1
  }
)
git -C "$root" diff --check
