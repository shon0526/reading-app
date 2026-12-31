# shellcheck shell=bash
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$SKILL_DIR/../../.." && pwd)"
RUN_DIR="$SKILL_DIR/.run"
BACKEND_PORT=8000
FRONTEND_PORT=5173
SUPABASE_API="http://127.0.0.1:54321"
SUPABASE_DB="postgresql://postgres:postgres@127.0.0.1:54322/postgres"
VERIFY_EMAIL="verify-bot@example.test"
VERIFY_PASSWORD="verify-bot-pass-123"
mkdir -p "$RUN_DIR"
