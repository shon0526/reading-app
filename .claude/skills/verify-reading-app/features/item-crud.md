# Item create, edit, delete

Forms at `/books/new`, `/sites/new`, `/books/:id/edit`, `/sites/:id/edit`; delete from the detail page. Form rules (title 1-200, memo optional up to 10000 (blank is sent as null), `http(s)://` URL, site requires URL, max 10 tags) live in `frontend/src/lib/validation.ts` and mirror DB CHECK constraints in `backend/migrations/versions/0001_create_items.py` (`memo` made nullable in `0004_make_memo_nullable.py`).

## Sub-features

- `create` submit the form, land on the detail page.
- `edit` change fields, see them persisted.
- `delete` remove an item, list no longer shows it.
- `validate` client-side messages for invalid input.

## How to get to it (user POV)

`新規登録` on a list page; the title link on the list opens the detail page with edit and delete.

## Driving it with scripts/drive.mjs

No journey exists yet. Client-side validation could be driven today (`/books/new` renders for a signed-in user) but submitting returns 404 because `POST /api/books` does not exist. When routers land, each action needs the visible result and a `psql` check of `public.items` as `postgres` (row exists, `user_id` equals the verification user, `updated_at` moves on edit, row gone after delete).

## Gotchas

- Submissions create rows owned by `verify-bot@example.test`; `cleanup.sh` removes them through `ON DELETE CASCADE`.
- Cross-user isolation must be verified with a second user, not by reading the UI as one user.
