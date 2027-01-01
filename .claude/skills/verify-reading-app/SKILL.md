---
name: verify-reading-app
description: Drive the Reading App (React + Vite frontend, FastAPI backend, local Supabase Auth/Postgres) the way a user does, in real Chrome through Playwright, and capture proof. Use to confirm a change to login, route guarding, navigation, or anything the browser shows or the API returns, before saying it works.
---

# Verify Reading App

The surface is a browser: `http://localhost:5173` (Vite) talking to FastAPI on `http://127.0.0.1:8000` and to the **already running local Supabase stack** (Auth `:54321`, Postgres `:54322`). Unit tests (`frontend` vitest, `backend` pytest) do not replace this; they never start the real stack.

## What exists today (read first)

Books and sites can be **created and viewed**: `POST /api/books|sites` and `GET /api/books|sites/{id}` exist, and the `create-book` / `create-site` journeys drive them. **List, edit and delete are not implemented**: `GET /api/books|sites`, `PUT` and `DELETE` return 405, so list pages show an error banner (`Method Not Allowed`) and saving an edit or deleting shows the same text. When you implement one of them, extend the feature file under `features/` and add a journey in `scripts/drive.mjs` in the same PR. Source of truth for intended behaviour: `docs/Design.md`, `docs/auth.md`, `docs/api.md`.

## Launch

```bash
.claude/skills/verify-reading-app/scripts/launch.sh
```

Does, in order: refuses if `:8000` or `:5173` is taken; checks Supabase Auth health; installs missing deps (`frontend` `npm ci`, `backend` `uv sync`, this skill's `playwright-core`); `alembic upgrade head` against `MIGRATION_DATABASE_URL` (empty DB works); signs up `verify-bot@example.test` through Supabase's public signup endpoint and proves it can log in; starts uvicorn and vite, logging to `.run/*.log`. Prints `ready: ...` only when the API answers, Vite serves, and the user can log in.

Needs `backend/.env` and `frontend/.env` (copy from `.env.example`; the publishable key comes from `supabase status`). They are gitignored, so a fresh git worktree lacks them: copy them from the main checkout. Ports are pinned by `VITE_API_BASE_URL` and `CORS_ORIGINS`, so a second instance cannot run side by side. If a port is busy, stop and ask; never kill by name.

Supabase itself is never started or stopped by this skill. If Auth health fails, tell the user to run `supabase start`.

## Doctor

```bash
.claude/skills/verify-reading-app/scripts/doctor.sh   # read-only, exit 0 = worth driving
```

Run it first whenever a journey misbehaves. It checks Supabase Auth, that `public.items` exists, API and Vite answer, that both ports are owned by the processes `launch.sh` started, and that Playwright and Chrome are present.

## Drive

```bash
cd .claude/skills/verify-reading-app
node scripts/drive.mjs <journey>    # login-guard | login-failure | login-success | logout | create-book | create-site
```

Uses system Google Chrome (`channel: 'chrome'`, no browser download), headless, one fresh context per run. Selectors are Japanese UI labels and ARIA roles: `メールアドレス`, `パスワード`, button `ログイン`, button `ログアウト`, `role=alert`, headings `本一覧` / `サイト一覧`. Add journeys by adding a function and an entry in the `journeys` map; keep stable handles, no coordinates.

Exit code is 0 only if every check passed. Per-feature recipes and expected end states: `features/README.md`.

## Evidence

Each run writes `artifacts/<journey>/`: `final.png`, `final.aria.txt`, `result.json` (checks with pass/fail, final URL, every `/api/*` and `/auth/v1/*` response status). A proof must show the real user path (typing into the form, not setting localStorage), the action and the resulting state, and side effects: for login, the `POST /auth/v1/token` status in `result.json` and the session key in the browser; for item writes, also the row in `public.items`, read with `psql postgresql://postgres:postgres@127.0.0.1:54322/postgres` as `postgres` (the create journeys do this and record it in `result.json`). Never mock Supabase; it is local and real.

`artifacts/` is gitignored and survives cleanup. Attach or quote the `result.json` lines you rely on.

## Cleanup

```bash
.claude/skills/verify-reading-app/scripts/cleanup.sh
```

Stops only the two processes recorded in `.run/*.pid` (and their children), and deletes `verify-bot@example.test` from `auth.users` (cascades to its `items`). It leaves Supabase and `artifacts/` alone. Run it after failed attempts too.

## Helpers

| File | Invocation |
| --- | --- |
| `scripts/launch.sh` | no args |
| `scripts/doctor.sh` | no args |
| `scripts/cleanup.sh` | no args |
| `scripts/drive.mjs` | `node scripts/drive.mjs <journey>` from this directory |
| `scripts/common.sh` | sourced by the shell scripts; holds ports, URLs, verification credentials |

The verification credentials are local-only throwaway values for a local Supabase; never use them against a hosted project.
