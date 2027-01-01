# Book and site list

`/books` and `/sites` list the signed-in user's items (title, URL, status, tags, created date).

## Sub-features

- `list-empty` shows `まだ登録がありません` for a user with no items.
- `list-rows` shows one table row per item, newest first.
- `list-error` shows an alert with `再読み込み` when the API fails.

## How to get to it (user POV)

Sign in; `/books` is the landing page; `サイト` in the header opens `/sites`.

## Driving it with scripts/drive.mjs

No journey exists yet. Current observable behaviour: `GET /api/books` and `GET /api/sites` return 405 (the list API is not implemented; only `POST` exists on that path), so the page shows the `list-error` alert with `Method Not Allowed`; `login-success` records those 405s in `result.json`. When the list API lands, add a journey that seeds rows with `psql` as `postgres` (user id from `select id from auth.users where email='verify-bot@example.test'`), opens `/books`, and asserts one row per seeded item and an empty state for the other user's rows.

## Gotchas

- This feature is blocked on `list_items` in `backend/app/repository.py` and the list route in `backend/app/routers/items.py`. A journey that passes by ignoring the 405 would be a false proof; do not weaken it.
- The list page calls the API twice on mount in dev (React StrictMode); count responses with `>=`, not `==`.
