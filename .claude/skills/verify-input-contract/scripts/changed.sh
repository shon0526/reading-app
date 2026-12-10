#!/usr/bin/env bash
# Did covered code change since the sync commit recorded in SKILL.md? Prints the diff stat; exit 1 if yes.
cd "$(dirname "$0")/../../../.." || exit 2
SYNC="$(grep -m1 '^Sync commit:' .claude/skills/verify-input-contract/SKILL.md | sed 's/.*`\(.*\)`.*/\1/')"
FILES="frontend/src/lib/validation.ts frontend/src/lib/tags.ts frontend/src/types.ts backend/migrations/versions"
# shellcheck disable=SC2086
out="$(git diff --stat "$SYNC"..HEAD -- $FILES; git status --short -- $FILES)"
if [ -n "$out" ]; then echo "covered code changed since $SYNC:"; echo "$out"; exit 1; fi
echo "covered code unchanged since $SYNC"
