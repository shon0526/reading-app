---
name: verify-input-contract
description: Check that every item the frontend form accepts (frontend/src/lib/validation.ts, tags.ts) is also accepted by the database (public.items CHECK constraints, RLS, psycopg encoding). Property-based, thousands of generated inputs against the real validator and the real local Postgres. Use when you change form validation, item fields, tag parsing, status values, or a migration that touches public.items.
---

# Verify the form-to-database input contract

## The property

**Plain words:** if the form lets a user submit an item, the database must store it.

**Harm when it breaks:** the user types a long memo, presses save, gets a server error, and loses it. Every client-side limit is a promise that the server will accept what passes it. Today the promise is kept by hand-copying numbers between `validation.ts` and the migration.

Formally: for every `type` in {book, site} and every `ItemFormValues v` with `validateItem(type, v) == {}`, the insert of `{type, ...toItemInput(v)}` into `public.items` as role `authenticated` (with `auth.uid()` set) does not raise.

## Tool, and why

[fast-check](https://github.com/dubzzz/fast-check) (property-based testing, seeded and shrinking) on the real TypeScript validator, feeding the real Postgres through the backend's own `psycopg` driver. This is **not** a proof. It was chosen because no verifier runs on this TypeScript, the property spans two languages plus a database, and a hand-written model of the CHECK constraints would be a second copy that can drift from the migration. Testing the real code and the real database avoids that. Generators are hostile on purpose: arbitrary UTF-16 (NUL, lone surrogates, BOM, U+2028), emoji (2 UTF-16 units, 1 code point), SQL metacharacters, and lengths at limit-2..limit+2 for title (200), url (2048), memo (10000), tag length (30) and tag count (10).

## Run it

```bash
.claude/skills/verify-input-contract/scripts/run.sh            # default 400 runs per pass, ~10 s
.claude/skills/verify-input-contract/scripts/run.sh --runs 5000 --seed 1   # deeper / different seed
.claude/skills/verify-input-contract/scripts/changed.sh        # did covered code change since the sync commit?
```

Needs: local Supabase running (`supabase start`; Postgres on `:54322`), `backend/.env` with `TEST_DATABASE_URL` and `MIGRATION_DATABASE_URL` (copy from the main checkout in a fresh git worktree), `uv`, Node. First run installs this folder's `fast-check` and `tsx`. `run.sh` applies `alembic upgrade head` to the local database first. Nothing is ever committed to the database: every insert is inside a savepoint and the fixture `auth.users` row is rolled back.

Exit code: `0` gate passed, `1` gate failed, `2` infrastructure problem (not a finding).

## Reading the result

`run.sh` runs two passes:

- **gate** excludes NUL and lone surrogates (open findings below). It must pass. A failure here is a new finding or a regression: read the shrunk counterexample, it is the smallest form input the database refused, and `DB said` is Postgres's own reason (`CheckViolation ... items_title_check` names the constraint).
- **full** excludes nothing. While F1/F2 are open it fails; confirm the counterexample is F1 or F2. If it passes, the findings are fixed: delete the exclusions in `run.sh` and the findings from this file.

A failure is a real bug unless the property itself is wrong. Decide: (1) is the new validation rule intended? Then the constraint or the migration must change too (new Alembic revision, never edit `0001`). (2) Did a database rule intentionally get stricter or looser? Then change `validation.ts`. (3) Is the generator producing something no browser form can emit? Then say why in this file before narrowing it. Do not widen the gate's exclusions to make a failure go away.

## Open findings (the current code breaks the property)

**F1. NUL character.** Smallest case: title `"\u0000"` (book, everything else minimal). The form accepts it (`"\u0000".trim()` is non-empty). Postgres `text` cannot hold NUL; psycopg raises `DataError: PostgreSQL text fields cannot contain NUL (0x00) bytes`. pydantic accepts `"a\u0000b"` in JSON (checked with `TypeAdapter(str).validate_json`), so once the routers exist this is an HTTP 500, not a 422. Applies to title, url, memo and tags. Fix options: reject `\u0000` in `validateItem` and in the backend schema.

**F2. Lone UTF-16 surrogate.** Smallest case: tags `"\ud800"`. The form accepts it; psycopg raises `UnicodeEncodeError ... surrogates not allowed`. In the real request path pydantic's JSON parser rejects `"\ud800"` first (`Invalid JSON: unexpected end of hex escape`), so the user would get a 422 with an unhelpful message rather than a 500. Not yet confirmed over HTTP because `backend/app/routers/` is empty.

Neither finding has been fixed in product code; this skill only reports.

## What is verified, and what is not

Verified, by sampling (seed `20261209`, 400 runs per pass by default; about 100 accepted inputs per pass): the CHECK constraints `items_type_check`, `items_title_check`, `items_url_check`, `items_memo_check`, `items_status_check`, `items_tags_check`, `site_requires_url`, the `NOT NULL` columns, and the RLS insert policy and `auth.uid()` default, against the form's own acceptance.

Not verified: the reverse direction (inputs the form rejects but the database would accept; harmless), update paths (same constraints, not exercised), per-tag length and tag format (the database has no constraint, so the form's 30-character rule is unchecked), the HTTP layer and pydantic schemas (not written yet), duplicates of tags, and the database's rejection of `anon`. A pass covers generated inputs, not all inputs; raise `--runs` before trusting a change to limits.

## Coverage record

Files and symbols this verification describes:

- `frontend/src/lib/validation.ts`: `validateItem`, `toItemInput`, constants `TITLE_MAX`, `URL_MAX`, `MEMO_MAX`, `TAG_MAX_LENGTH`, `TAG_MAX_COUNT`
- `frontend/src/lib/tags.ts`: `parseTags`
- `frontend/src/types.ts`: `STATUSES`
- `backend/migrations/versions/0001_create_items.py`: all CHECK constraints, RLS policies, column defaults on `public.items`
- `backend/migrations/versions/0004_make_memo_nullable.py`: `memo` is nullable (a blank memo is sent as `null`)
- Harness: `scripts/check.ts` (generators + property), `scripts/db_bridge.py` (insert as the backend would)

Sync commit: `885d6c0`

`scripts/changed.sh` prints what changed in those files since the sync commit. When it reports changes, re-read the diff, update the generators or the property if the contract moved (a new field needs a generator in `check.ts` and a column in `db_bridge.py`), run `run.sh`, and only then move the sync commit above to the commit you checked. Never move it without running the check. When the routers land, add them to this record and extend `db_bridge.py` to go through HTTP.

## Proven to catch breaks

Confirmed on 2026-12-09 at `71848ef` by temporarily editing the real `validation.ts`: raising `TITLE_MAX` to 201, raising `MEMO_MAX` to 10001, raising `TAG_MAX_COUNT` to 11, and removing the `http(s)://` check each made the gate fail with the matching `CheckViolation` (`items_title_check`, `items_memo_check`, `items_tags_check`, `items_url_check`). Each edit was reverted and the baseline returned to gate-pass.
