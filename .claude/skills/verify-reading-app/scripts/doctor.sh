#!/usr/bin/env bash
# Read-only: is this instance worth driving? Exit 0 only if every check passes.
source "$(dirname "$0")/common.sh"
fail=0
check() { if eval "$2" >/dev/null 2>&1; then echo "ok    $1"; else echo "FAIL  $1"; fail=1; fi; }

owned() { # port pidfile: the listener on the port is the process (or child of) we started
  local pid; pid="$(cat "$RUN_DIR/$2.pid" 2>/dev/null)" || return 1
  lsof -tiTCP:"$1" -sTCP:LISTEN | while read -r l; do
    p="$l"; while [ "$p" -gt 1 ]; do [ "$p" = "$pid" ] && exit 0; p="$(ps -o ppid= -p "$p" | tr -d ' ')"; done
  done; [ "${PIPESTATUS[1]}" = 0 ]
}
check "Supabase Auth healthy ($SUPABASE_API)"   "curl -fsS -m 3 $SUPABASE_API/auth/v1/health"
check "Postgres has public.items"               "psql '$SUPABASE_DB' -Atc 'select 1 from public.items limit 1'"
check "backend /api/health answers"             "curl -fsS -m 3 http://127.0.0.1:$BACKEND_PORT/api/health"
check "backend port owned by our launch"        "owned $BACKEND_PORT backend"
check "frontend serves index"                   "curl -fsS -m 3 http://localhost:$FRONTEND_PORT/ | grep -q root"
check "frontend port owned by our launch"       "owned $FRONTEND_PORT frontend"
check "playwright-core installed"               "test -d '$SKILL_DIR/node_modules/playwright-core'"
check "Google Chrome present"                   "test -d '/Applications/Google Chrome.app'"
exit $fail
