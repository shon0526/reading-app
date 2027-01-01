# Item create, detail, edit, delete

Forms at `/books/new`, `/sites/new`, `/books/:id/edit`, `/sites/:id/edit`; delete from the detail page. Form rules (title 1-200, memo optional up to 10000 (blank is sent as null), `http(s)://` URL, site requires URL, max 10 tags) live in `frontend/src/lib/validation.ts` and mirror DB CHECK constraints in `backend/migrations/versions/0001_create_items.py` (`memo` made nullable in `0004_make_memo_nullable.py`).

## Sub-features

- `create` submit the form, land on the detail page. Implemented.
- `detail` show one item, also after a reload. Implemented.
- `edit` change fields, see them persisted. Not implemented (`PUT` returns 405).
- `delete` remove an item, list no longer shows it. Not implemented (`DELETE` returns 405).
- `validate` client-side messages for invalid input. No journey yet.

## How to get to it (user POV)

`新規登録` on a list page; after `登録` the detail page opens with `編集` and `削除`. The title link on the list will also open it once the list API exists.

## Driving it with scripts/drive.mjs

- **Create a book / a site.** `node scripts/drive.mjs create-book` and `create-site`. Log in, open the list, choose `新規登録`, fill the form (title wrapped in full-width spaces with an emoji, multi-line memo, status `読書中`, one confirmed tag and one still being typed; no URL for the book, a URL for the site), press `登録`.
- **Expected.** `POST 201 /api/books|sites`, then `GET 200 .../<id>` on `/books/<id>` or `/sites/<id>`. The detail page shows the input (title trimmed, both tags, line breaks kept) before and after a reload.
- **Side effects.** The journey reads `public.items` with `psql`: exactly one new row, `user_id` of the verification user, `type`, `title`, `tags`, `url`, `memo`, `status`.
- **Edit / delete.** No journey. Today `保存` on the edit page and `削除` on the detail page both show `Method Not Allowed`. When the API lands, check the visible result and the row (`updated_at` moves on edit, row gone after delete).

## Gotchas

- Submissions create rows owned by `verify-bot@example.test`; `cleanup.sh` removes them through `ON DELETE CASCADE`.
- The detail page calls the API twice on mount in dev (React StrictMode); count `GET` responses with `>=`, not `==`.
- Cross-user isolation is not covered by a journey; `backend/tests/test_items_api.py` covers it at the API.
