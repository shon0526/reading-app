# Sign in and sign out

A user signs in with email and password through Supabase Auth and signs out from the header. There is no signup or password-reset screen.

## Sub-features

- `login-ok` valid credentials go to `/books` with a stored session.
- `login-bad` wrong password or unknown email shows one identical message.
- `logout` ends the session and returns to `/login`.

## How to get to it (user POV)

- Open `http://localhost:5173/login`, or open any guarded page while signed out.
- Choose `ログアウト` in the header while signed in.

## Driving it with scripts/drive.mjs

Preconditions: `launch.sh` printed `ready` (it creates `verify-bot@example.test`); `doctor.sh` exits 0.

- **Bad password.** `node scripts/drive.mjs login-failure`. An alert reads `メールアドレスまたはパスワードが正しくありません`, URL stays `/login`, and `result.json` shows `POST 400 /auth/v1/token`.
- **Unknown account.** Same journey, second attempt. The alert text is identical, so accounts cannot be enumerated.
- **Good login.** `node scripts/drive.mjs login-success`. `POST 200 /auth/v1/token`, URL `/books`, `ログアウト` visible, a `localStorage` key containing `auth-token` exists.
- **Logout.** `node scripts/drive.mjs logout`. `POST 204 /auth/v1/logout`, URL `/login`, the `auth-token` key is gone, and `/books` redirects to `/login` again.
- **Proof.** `artifacts/<journey>/result.json` (every check `ok: true`) plus `final.png`.

## Gotchas

- `frontend/.env` must hold the local publishable key. A wrong key makes every login fail with 401 and the failure message looks identical to a bad password; check the status in `result.json`.
- Supabase rate limits sign-ins (30 per 5 minutes per IP in `supabase/config.toml`). Do not loop the journeys.
- `launch.sh` deletes nothing; `cleanup.sh` deletes the verification user, so a later launch recreates it.
