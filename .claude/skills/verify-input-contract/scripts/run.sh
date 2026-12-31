#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")/.."
[ -d node_modules/fast-check ] || npm ci --silent || npm install --silent || exit 2
curl -fsS -m 3 http://127.0.0.1:54321/auth/v1/health >/dev/null 2>&1 || { echo "ERROR: local Supabase not running (supabase start)" >&2; exit 2; }
(cd ../../../backend && uv run alembic upgrade head >/dev/null 2>&1) || { echo "ERROR: alembic upgrade head failed (backend/.env MIGRATION_DATABASE_URL?)" >&2; exit 2; }

echo "== gate (NUL and lone surrogates excluded)"
npx tsx scripts/check.ts --skip-nul --skip-surrogates "$@"; gate=$?
echo "== full (nothing excluded)"
npx tsx scripts/check.ts "$@"; full=$?

if [ "$gate" = 2 ] || [ "$full" = 2 ]; then exit 2; fi
if [ "$gate" = 0 ] && [ "$full" = 1 ]; then echo "-- full run failed: confirm the counterexample is F1 (NUL) or F2 (lone surrogate) from SKILL.md; anything else is a new finding"; fi
if [ "$gate" = 0 ] && [ "$full" = 0 ]; then echo "-- full run passes: F1/F2 look fixed. Remove the exclusions from run.sh and SKILL.md."; fi
exit "$gate"
