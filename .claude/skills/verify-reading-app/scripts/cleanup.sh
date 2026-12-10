#!/usr/bin/env bash
# Stop only what launch.sh started, delete the verification user (cascades to its items).
# Evidence in artifacts/ is never touched.
source "$(dirname "$0")/common.sh"
for name in backend frontend; do
  pidfile="$RUN_DIR/$name.pid"
  [ -f "$pidfile" ] || continue
  pid="$(cat "$pidfile")"
  pkill -TERM -P "$pid" 2>/dev/null || true
  kill -TERM "$pid" 2>/dev/null || true
  rm -f "$pidfile"
done
sleep 1
psql "$SUPABASE_DB" -qAt -c "delete from auth.users where email = '$VERIFY_EMAIL'" >/dev/null 2>&1 || true
echo "cleaned up (evidence kept in $SKILL_DIR/artifacts)"
