#!/usr/bin/env bash
# Start backend (uvicorn :8000) and frontend (vite :5173) for verification and create the
# verification user. Refuses to start if either port is already taken: never double-drive.
set -euo pipefail
source "$(dirname "$0")/common.sh"

for p in "$BACKEND_PORT" "$FRONTEND_PORT"; do
  if lsof -iTCP:"$p" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "port $p is already in use; not starting a second instance. Run scripts/doctor.sh or stop the owner yourself." >&2
    exit 1
  fi
done

# Local Supabase (Auth :54321, Postgres :54322) is NOT started here: it is the user's long-running stack.
curl -fsS -m 5 "$SUPABASE_API/auth/v1/health" >/dev/null \
  || { echo "local Supabase is not running (supabase start). Auth health check failed." >&2; exit 1; }
for f in backend/.env frontend/.env; do
  [ -f "$REPO_ROOT/$f" ] || { echo "$f is missing; copy it from $f.example (frontend needs VITE_SUPABASE_PUBLISHABLE_KEY from 'supabase status')." >&2; exit 1; }
done

# One-time deps (idempotent).
[ -d "$REPO_ROOT/frontend/node_modules" ] || (cd "$REPO_ROOT/frontend" && npm ci)
(cd "$REPO_ROOT/backend" && uv sync --quiet)
[ -d "$SKILL_DIR/node_modules/playwright-core" ] || (cd "$SKILL_DIR" && npm install --silent)

# Migrations (empty DB -> head). MIGRATION_DATABASE_URL comes from backend/.env.
(cd "$REPO_ROOT/backend" && uv run alembic upgrade head)

# Verification user via the same public signup endpoint the app's Auth uses. Idempotent.
PUB_KEY="$(grep '^VITE_SUPABASE_PUBLISHABLE_KEY=' "$REPO_ROOT/frontend/.env" | cut -d= -f2-)"
curl -sS -m 10 -o /dev/null -X POST "$SUPABASE_API/auth/v1/signup" \
  -H "apikey: $PUB_KEY" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$VERIFY_EMAIL\",\"password\":\"$VERIFY_PASSWORD\"}" || true
# Ready means "the user can log in", not "the process answers".
code="$(curl -sS -m 10 -o /dev/null -w '%{http_code}' -X POST "$SUPABASE_API/auth/v1/token?grant_type=password" \
  -H "apikey: $PUB_KEY" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$VERIFY_EMAIL\",\"password\":\"$VERIFY_PASSWORD\"}")"
[ "$code" = 200 ] || { echo "verification user cannot log in (HTTP $code)" >&2; exit 1; }

(cd "$REPO_ROOT/backend" && exec uv run uvicorn app.main:app --port "$BACKEND_PORT" >"$RUN_DIR/backend.log" 2>&1) &
echo $! >"$RUN_DIR/backend.pid"
(cd "$REPO_ROOT/frontend" && exec npm run dev -- --port "$FRONTEND_PORT" --strictPort >"$RUN_DIR/frontend.log" 2>&1) &
echo $! >"$RUN_DIR/frontend.pid"

for i in $(seq 1 60); do
  if curl -fsS -m 2 "http://127.0.0.1:$BACKEND_PORT/api/health" >/dev/null 2>&1 \
     && curl -fsS -m 2 "http://localhost:$FRONTEND_PORT/" >/dev/null 2>&1; then
    echo "ready: backend :$BACKEND_PORT, frontend :$FRONTEND_PORT, user $VERIFY_EMAIL"
    exit 0
  fi
  sleep 1
done
echo "not ready after 60s; see $RUN_DIR/*.log" >&2
exit 1
