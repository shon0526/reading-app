# 認証・権限の現状

本書は、リポジトリの**現時点の実装**をもとに、認証（ログイン）と権限（誰が何にアクセスできるか）の仕組みをまとめたものである。設計の全体像は [設計書](./Design.md) の 3 章・5 章を参照。

> 凡例：✅ 実装済み

## 1. 全体像

```
[ブラウザ]
  │ ① supabase.auth.signInWithPassword(email, password)
  ▼
[Supabase Auth] ── アクセストークン（JWT）を発行。セッションはブラウザに保存
  │
  │ ② Authorization: Bearer <JWT> を付けて API 呼び出し
  ▼
[FastAPI バックエンド]
  │ ③ JWKS（公開鍵）で JWT を検証し、sub（ユーザーID）を取り出す ✅（app/auth.py）
  │ ④ reading_app_api で DB に接続し、authenticated ロールと
  │    ユーザーID（auth.uid()）を設定する ✅（app/db.py）
  ▼
[Supabase PostgreSQL]
  ⑤ RLS により auth.uid() = user_id の行だけを操作可能 ✅
```

| 層 | 役割 | 状態 |
| --- | --- | --- |
| フロントエンド | ログイン・セッション管理、未ログイン時のリダイレクト、トークン付与 | ✅ |
| バックエンド（認証） | JWT 検証（`app/auth.py`） | ✅ |
| バックエンド（CORS） | 許可オリジンの制限 | ✅ |
| バックエンド（DB への直接接続） | `reading_app_api` でつなぐセッション（`app/db.py`）。items の読み書きは ORM（`app/models.py`・`app/repository.py`） | ✅ |
| バックエンド（Data API） | ユーザーの JWT 付きクライアント（`app/supabase.py`） | API では使わなくなった（次の PR で削除） |
| DB | テーブル権限・RLS | ✅（マイグレーション＋テスト） |

## 2. フロントエンドの認証

### 2.1 Supabase クライアント（`frontend/src/lib/supabase.ts`）✅

- `@supabase/supabase-js` の `createClient` を `VITE_SUPABASE_URL` と `VITE_SUPABASE_PUBLISHABLE_KEY` で生成
- **用途は認証（ログイン・セッション管理）のみ**。DB への直接アクセスはしない
- publishable key（旧 anon key）はビルド成果物に含まれ誰でも見られる前提。DB 側で `anon` に権限を与えていないため、このキーだけでは `items` にアクセスできない

### 2.2 ログイン（`frontend/src/pages/LoginPage.tsx`）✅

- メールアドレス＋パスワードで `supabase.auth.signInWithPassword` を呼ぶ
- 失敗時は原因を区別せず「メールアドレスまたはパスワードが正しくありません」と表示（アカウントの有無を推測させない）
- 成功時、またはログイン済みで `/login` を開いた場合は `/books` へ遷移
- 新規登録（サインアップ）画面・パスワードリセット画面はない

### 2.3 セッション管理（`frontend/src/auth/AuthProvider.tsx`）✅

- 起動時に `supabase.auth.getSession()` でセッションを取得し、`onAuthStateChange` で変化を購読
- `useAuth()` で `{ session, loading }` を参照できる
- トークンの自動更新は supabase-js に任せている

### 2.4 ルート保護（`frontend/src/auth/RequireAuth.tsx`, `App.tsx`）✅

| パス | 保護 |
| --- | --- |
| `/login` | なし |
| `/`（→ `/books` へリダイレクト） | 要ログイン |
| `/books`, `/books/new`, `/books/:id`, `/books/:id/edit` | 要ログイン |
| `/sites`, `/sites/new`, `/sites/:id`, `/sites/:id/edit` | 要ログイン |
| `*`（404） | なし |

- 読み込み中は「読み込み中…」、未ログインなら `/login` へ `replace` でリダイレクト
- **画面の保護は UX のためであり、セキュリティ上の防御はバックエンドと DB で行う**

### 2.5 API 呼び出し（`frontend/src/lib/api.ts`）✅

- リクエストごとに `getSession()` で最新のアクセストークンを取得し、`Authorization: Bearer <token>` を付与
- API が **401** を返したら `supabase.auth.signOut()` を呼ぶ（`onAuthStateChange` によりセッションが消え、`RequireAuth` が `/login` へ遷移させる）

### 2.6 ログアウト（`frontend/src/components/Header.tsx`）✅

- ヘッダーの「ログアウト」ボタンで `signOut()` → `/login` へ遷移
- ナビゲーションとログアウトボタンはログイン中のみ表示

## 3. バックエンドの認証

### 3.1 JWT 検証（`backend/app/auth.py`）✅

- JWKS URL：`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`（`PyJWKClient` でキャッシュ。取得のタイムアウトは 5 秒）
- ヘッダーの `alg` が ES256 / RS256 でない、または `kid` がないトークンは、公開鍵を取りに行かずに拒否する
- 検証項目：署名（ES256 / RS256）、`exp`（必須、時計のずれは 10 秒まで許容）、`aud = "authenticated"`、`sub`（必須、UUID 形式）
- 依存関数 `get_current_user` が `CurrentUser(id, access_token)` を返す。`access_token` は `repr` には出さない（Data API の呼び出し用で、API では使わなくなった。次の PR で削除）
- Supabase プロジェクトは非対称鍵（Signing Keys）を有効にしておく必要がある（HS256 共有シークレットは使わない）

| 状況 | 応答 |
| --- | --- |
| ヘッダーなし、Bearer 形式でない | 401「認証が必要です」 |
| 検証失敗、公開鍵の一覧にない `kid` | 401「認証情報が無効です」 |
| 公開鍵を取得・解析できない | 503「サーバーに接続できません。時間をおいてもう一度お試しください」（ログには例外の種類だけを出す） |

401 はトークン自体に問題があるときだけ返す。フロントは 401 でログアウトするため（2.5）、公開鍵を取得できないだけの場合は 503 にする。

items API（`app/routers/items.py`）は登録（POST）と 1 件取得（GET）を実装済みで、どちらも `get_current_user` を必須にしている。`repository.py` では RLS に加えて `user_id` と `type` でも絞り込む。認証不要のエンドポイントは `GET /api/health` だけ。API の仕様は [api設計書](./api.md) を参照。

### 3.2 Data API クライアント（`backend/app/supabase.py`）

**API では使わなくなった（次の PR で削除）。** 今はテスト（`test_supabase_rest.py`）だけが使う。`rest_client(access_token)` で、リクエストごとに `{SUPABASE_URL}/rest/v1` 向けのクライアントを作る。

- `apikey: <SUPABASE_PUBLISHABLE_KEY>` と `Authorization: Bearer <ユーザーの JWT>` を付ける。Supabase が JWT を検証し、`authenticated` ロールと `auth.uid()` を設定する
- クライアントは共有しないため、別リクエストにトークンが残らない
- `SUPABASE_PUBLISHABLE_KEY` が `sb_publishable_` で始まらない（secret key など）場合、設定の読み込みでエラーにする

### 3.3 DB への直接接続（`backend/app/db.py`）✅

設計書 3.3・6.2 の方針：`user_session(user)` で、`reading_app_api` の接続を 1 トランザクションの間だけそのユーザーとして使う。

- トランザクションの先頭で `authenticated` に切り替え、`request.jwt.claims` に `sub` と `role`、`statement_timeout` に 10 秒を設定する。すべてトランザクション内だけで有効で、接続を使い回しても残らない
- 正常に終われば commit、例外が出れば rollback する
- `user_session` を通さずに接続すると、`items` は権限エラーになる（フェイルクローズ）
- `DATABASE_URL` が未設定・空の場合と、ユーザーが `reading_app_api`（プーラー経由は `reading_app_api.<プロジェクトID>`）でない場合は、アプリが起動しない。エラーや `repr` に接続文字列は出さない

### 3.4 CORS（`backend/app/main.py`）✅

- 許可オリジン：環境変数 `CORS_ORIGINS`（カンマ区切り、既定 `http://localhost:5173`）。`*` は使わない
- 許可メソッド：`GET`, `POST`, `PUT`, `DELETE`
- 許可ヘッダー：`Authorization`, `Content-Type`

## 4. DB の権限（`backend/migrations/versions/`）✅

### 4.1 ロール

| ロール | 用途 | 権限・属性 | 使う場所 |
| --- | --- | --- | --- |
| `postgres` | マイグレーション（Alembic）・テストデータ準備 | 管理者 | 手元の PC のみ（`MIGRATION_DATABASE_URL` / `TEST_DATABASE_URL`） |
| `authenticated` | Supabase 標準ロール。RLS の対象 | `items` の `SELECT / INSERT / UPDATE / DELETE` | `user_session`（3.3）で切り替えたとき。ユーザーの JWT 付きで Data API を呼んだときも同じ |
| `anon` | Supabase 標準ロール（未ログイン） | `items` に対する権限をすべて `REVOKE` | publishable key だけで Data API を呼んだとき（何もできない） |
| `reading_app_api` | バックエンドから DB に直接つなぐためのロール（`0005`） | ログインのみ（`NOINHERIT`・`NOBYPASSRLS`）。`authenticated` への切り替えだけができ、表の権限は直接持たない | Render と手元の PC（`DATABASE_URL`）。アプリは `user_session` からだけ使う（3.3） |

- **`reading_app_api` は、`authenticated` に切り替えなければ `items` を読み書きできない（フェイルクローズ）**
- Data API は publishable key で外から呼べる。ユーザーの JWT がなければ `anon` になり、何もできない
- `alembic_version`（Alembic の管理用）は RLS を有効にしてポリシーを作らず、`anon` と `authenticated` の権限も外す（`0003`）
- `public` に新しく作る表には、`anon` と `authenticated` の権限が自動では付かない（`0003`）。必要な分だけ `grant` する
- `reading_app_api` のパスワードはマイグレーションに書かない。ステージング・本番は適用後に手作業で設定し（設計書 11.4）、ローカルはテストが設定する（設計書 9.2）
- `0005` の `downgrade` では、`reading_app_api` をロールごと削除する

### 4.2 行レベルセキュリティ（RLS）

`public.items` で RLS を有効化し、`authenticated` に次のポリシーを設定：

| ポリシー | 操作 | 条件 |
| --- | --- | --- |
| `items_select_own` | SELECT | `user_id = (select auth.uid())` |
| `items_insert_own` | INSERT | WITH CHECK `user_id = (select auth.uid())` |
| `items_update_own` | UPDATE | USING / WITH CHECK とも `user_id = (select auth.uid())` |
| `items_delete_own` | DELETE | `user_id = (select auth.uid())` |

- `user_id` の既定値は `auth.uid()`。`auth.users(id)` への外部キー（ユーザー削除時は CASCADE）
- `auth.uid()` は `request.jwt.claims` の `sub` を返す。未設定なら `NULL` となり、どの行にも一致しない

### 4.3 テストで確認済みの事項（`backend/tests/test_security.py`）

| テスト | 確認内容 |
| --- | --- |
| `test_user_id_defaults_to_auth_uid` | `user_id` 省略時はログインユーザーの ID になる |
| `test_other_users_items_are_not_listed` | 他ユーザーの行は見えない |
| `test_cannot_update_or_delete_other_users_items` | 他ユーザーの行は更新・削除できない（影響行数 0） |
| `test_cannot_insert_with_other_users_user_id` | 他人の `user_id` を指定した INSERT は RLS 違反 |
| `test_cannot_change_user_id_to_other_user` | `user_id` を他人に書き換える UPDATE は RLS 違反 |
| `test_no_items_visible_when_user_not_set` | ロール切り替えのみでユーザーID 未設定なら何も見えない |
| `test_api_role_can_only_login` | `reading_app_api` はログインでき、スーパーユーザー・RLS の回避・権限の継承・ロールや DB の作成はできない |
| `test_api_role_can_only_switch_to_authenticated` | `reading_app_api` は `authenticated` だけのメンバーで、切り替えるまで権限は使えない |
| `test_api_role_has_no_direct_table_privileges` | `reading_app_api` は `items` と `alembic_version` の権限を直接持たない |
| `test_anon_cannot_access_items` | `anon` は permission denied |
| `test_rls_is_enabled_on_all_public_tables` | `public` の全テーブルで RLS が有効 |
| `test_api_roles_have_no_privileges_on_alembic_version` | `anon` と `authenticated` は `alembic_version` の権限を持たない |
| `test_authenticated_has_only_crud_on_items` | `authenticated` の `items` への権限は CRUD だけ |
| `test_new_public_tables_are_not_exposed_by_default` | 新しい表に `anon` と `authenticated` の権限が自動で付かない |

`backend/tests/test_supabase_rest.py`（ローカル Supabase の Data API に publishable key で接続）：

| テスト | 確認内容 |
| --- | --- |
| `test_user_can_create_and_list_own_items` | JWT 付きで登録した行が自分の `user_id` で保存され、一覧に出る |
| `test_other_users_items_are_invisible_and_untouchable` | 他ユーザーの行は一覧に出ず、更新・削除は 0 件 |
| `test_cannot_insert_with_other_users_user_id` | 他人の `user_id` を指定した登録は 403 |
| `test_publishable_key_alone_cannot_read_tables` | JWT なし（publishable key だけ）では `items` も `alembic_version` も 401 |
| `test_forged_token_is_rejected` | 署名を改ざんした JWT は 401 |

`backend/tests/test_db.py`（ローカルの DB に `reading_app_api` で接続）：

| テスト | 確認内容 |
| --- | --- |
| `test_only_own_items_are_visible` | 登録した行の `user_id` は本人になり、本人の行だけが見える |
| `test_items_are_denied_without_user_session` | `user_session` を通さないと `items` は permission denied |
| `test_user_does_not_remain_on_reused_connection` | 同じ接続を使い回しても、前のロール・ユーザー・`statement_timeout` が残らない（commit 後と rollback 後） |
| `test_nothing_is_saved_when_exception_is_raised` | 例外が出たら行は保存されない |
| `test_slow_statement_is_canceled` | `statement_timeout` を超えた SQL は止まる |
| `test_errors_do_not_contain_bound_values` | SQLAlchemy のエラーに、SQL に渡した値が出ない |

`backend/tests/test_config.py`（`DATABASE_URL` に関するもの）：

| テスト | 確認内容 |
| --- | --- |
| `test_app_does_not_start_without_database_url` | 未設定・空ならアプリが起動せず、エラーから原因がわかる |
| `test_database_url_accepts_api_role` | `reading_app_api` と `reading_app_api.<プロジェクトID>` を受け付ける |
| `test_rejects_invalid_database_url_without_leaking_it` | `postgres` など別のユーザーや読み取れない値は拒否し、エラーにパスワードを出さない |
| `test_repr_does_not_contain_database_url` | 設定の `repr` にパスワードが出ない |

### 4.4 API の認証テスト

`backend/tests/test_auth.py`（テスト用の鍵ペアを使い、公開鍵の取得は差し替える）：

| テスト | 確認内容 |
| --- | --- |
| `test_valid_token_returns_user` | ES256 / RS256 の正しいトークンで `CurrentUser` を返す |
| `test_id_is_normalized_uuid` | `sub` を正規化した UUID にする |
| `test_repr_does_not_contain_token` | `CurrentUser` の `repr` にトークンが出ない |
| `test_allows_small_clock_skew` | 数秒の時計のずれは許容する |
| `test_keys_are_cached` | 公開鍵はキャッシュし、毎回取得しない |
| `test_missing_bearer_credentials` | Bearer のトークンがなければ 401「認証が必要です」 |
| `test_rejected_without_fetching_keys` | 壊れたトークン、`kid` なし、HS256、`none` などは鍵を取得せず 401 |
| `test_invalid_token` | 期限切れ、`exp`・`sub` なし、`aud` 違い、鍵違い、未知の `kid` などは 401 |
| `test_unknown_kid_after_refetch` | 未知の `kid` は鍵を取り直しても 401 |
| `test_jwks_failure_is_503` | 公開鍵の取得・解析に失敗したら 503 |
| `test_jwks_failure_on_refetch_is_503` | 鍵の取り直しに失敗したら 503 |
| `test_jwks_failure_logs_only_exception_type` | ログに例外の詳細やトークンを出さない |
| `test_jwks_client_uses_supabase_url` | JWKS の URL を `SUPABASE_URL` から作る |

`backend/tests/test_items_api.py`（ローカル Supabase の本物のトークンと DB を使う）：

| テスト | 確認内容 |
| --- | --- |
| `test_create_and_get` | 登録して取得でき、`user_id` と `type` が正しく保存される |
| `test_get_not_found` | 存在しない ID、他ユーザー、種別違いは 404 |
| `test_get_with_invalid_id` | UUID でない ID は 422 |
| `test_invalid_input` | `user_id` などの指定や不正な入力は 422 で、保存されない |
| `test_unauthorized` | トークンなし・署名を改ざんしたトークンは 401 |
| `test_connection_refused_is_503` | DB に接続できなければ 503 |
| `test_pool_timeout_is_503` | 空いている接続を待つ時間が切れたら 503 |
| `test_statement_timeout_is_503` | SQL の実行時間が `statement_timeout` を超えたら 503 |
| `test_disconnect_is_503` | 処理の途中で接続が切れたら 503 |
| `test_create_does_not_succeed_when_commit_fails` | commit に失敗したら 201 を返さず、行も残らない |
| `test_check_violation_is_500` | CHECK 制約の違反は 500 |
| `test_deleted_user_with_valid_token_is_500` | 削除済みのユーザーの、期限が残るトークンで登録すると 500（外部キー違反） |
| `test_permission_error_is_500` | ロールを切り替え忘れると権限エラーになり、500（401・403 にしない） |
| `test_other_db_errors` | 切断を表すほかのエラーは 503、残りの SQLAlchemy のエラーは 500 |
| `test_unexpected_exception_is_500` | 想定外の例外は 500 |

DB エラーと想定外の例外のテストでは、応答とログに入力値・トークン・接続文字列・内部のメッセージが出ないことも確かめる。

`backend/tests/test_repository.py`・`backend/tests/test_models.py`（ローカルの DB を使う）：

| テスト | 確認内容 |
| --- | --- |
| `test_only_own_items_are_found_without_rls` | RLS が効かない接続でも、`repository.py` の絞り込みだけで他ユーザーの行は見つからない |
| `test_item_matches_table` | `Item` モデルの列の名前・型・NULL の可否・主キーが、実際の `items` と一致する |

## 5. Supabase Auth の設定

### 5.1 ローカル（`supabase/config.toml`）

| 項目 | 値 | 備考 |
| --- | --- | --- |
| `jwt_expiry` | 3600 | アクセストークンの有効期限 1 時間 |
| `enable_refresh_token_rotation` | true | リフレッシュトークンのローテーション |
| `enable_signup` | **true** | 本番では無効化する（下記） |
| `enable_anonymous_sign_ins` | false | |
| `minimum_password_length` | 6 | |
| `auth.email.enable_confirmations` | false | メール確認なしでログイン可 |
| MFA・外部プロバイダー | 未使用 | |

### 5.2 本番（設計書 11.3 の手順）

- ユーザーは管理画面（Authentication → Users → Add user、Auto Confirm User にチェック）で手動作成する
- 「Allow new users to sign up」をオフにし、サインアップを無効化する
- JWT Keys で非対称鍵（Signing Keys）が有効であることを確認する

## 6. 認証関連の環境変数

| 変数 | 場所 | 内容 | 秘匿 |
| --- | --- | --- | --- |
| `VITE_SUPABASE_URL` | フロント | Supabase プロジェクト URL | 公開可 |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | フロント | publishable key | 公開可 |
| `SUPABASE_URL` | バックエンド | JWKS 取得元 | 公開可 |
| `SUPABASE_PUBLISHABLE_KEY` | バックエンド | publishable key（`sb_publishable_...` 以外は拒否）。API では使わなくなった（次の PR で、手元と CI のテスト・接続確認専用にする） | 公開可 |
| `CORS_ORIGINS` | バックエンド | 許可オリジン | 公開可 |
| `DATABASE_URL` | バックエンド | `reading_app_api` の接続文字列（必須。ほかのユーザーは拒否） | **秘匿** |
| `MIGRATION_DATABASE_URL` / `TEST_DATABASE_URL` | ローカルのみ | `postgres` の接続文字列 | **秘匿**（Render に置かない） |

## 7. 未対応・注意点

- items API の一覧・更新・削除（`GET /api/books|sites`、`PUT`、`DELETE`）は未実装。実装するときも `get_current_user` を必須にする
- ローカルの `supabase/config.toml` は `enable_signup = true` のまま。本番では管理画面で必ず無効化すること
- 権限モデルは「ログインユーザー本人の行のみ」の 1 種類で、管理者ロールや共有機能はない
