# Route guarding and navigation

Guarded routes send signed-out users to `/login`; the header navigates between books and sites; a signed-in user opening `/login` is sent to `/books`.

## Sub-features

- `guard` `/books`, `/sites/new` and the other item routes redirect to `/login` when signed out.
- `nav` header links `本` and `サイト` switch lists.
- `login-bounce` signed-in `/login` redirects to `/books`.
- `not-found` unknown paths show `ページが見つかりません` (not covered by a journey yet).

## How to get to it (user POV)

Type a guarded URL into the address bar, or click `本` / `サイト` in the header.

## Driving it with scripts/drive.mjs

- **Guard.** `node scripts/drive.mjs login-guard`. Both `/books` and `/sites/new` end at `/login`; no `ログアウト` button is rendered.
- **Nav and bounce.** `node scripts/drive.mjs login-success`. After login, click `サイト`; heading `サイト一覧` and URL `/sites`; then open `/login` and end at `/books`.
- **Proof.** `result.json` checks plus `final.aria.txt` showing the header with nav links.

## Gotchas

- Guarding is UX only (see `docs/auth.md` 2.4); it proves nothing about API security. Backend enforcement needs its own tests.
- While the session loads, `RequireAuth` shows `読み込み中…`; wait for a URL or heading, never a fixed sleep.
