# 設計書

本書は [要件定義書](./Requirements-specification.md) をもとに、実装に必要な設計を定める。

## 1. 技術スタック

| 区分 | 採用技術 | 備考 |
| --- | --- | --- |
| フロントエンド言語 | TypeScript | |
| フロントエンド | React 19 + Vite | SPA として構築 |
| ルーティング | React Router v7 | |
| 認証クライアント | @supabase/supabase-js | ログイン・セッション管理のみに使用（DB には直接アクセスしない） |
| スタイル | プレーンな CSS（CSS Modules） | UI ライブラリは使わない |
| フロントエンドテスト | Vitest + React Testing Library | |
| バックエンド言語 | Python 3.12 | |
| パッケージ管理 | uv | `pyproject.toml` + `uv.lock` |
| バックエンド | FastAPI + Uvicorn | |
| 入力チェック | Pydantic v2 | |
| JWT 検証 | PyJWT | Supabase の公開鍵（JWKS）で検証 |
| DB アクセス | Supabase の Data API（PostgREST） | project URL と publishable key、ユーザーのアクセストークンで呼ぶ |
| HTTP クライアント | httpx | Data API の呼び出しに使う |
| ORM・DB ドライバ | SQLAlchemy 2.0 + psycopg 3 | マイグレーションとテストでのみ使う |
| マイグレーション | Alembic | DDL・RLS・権限をすべて管理 |
| バックエンドテスト | pytest + FastAPI TestClient | ローカルの Supabase（Docker）に対して実行 |
| DB | Supabase (PostgreSQL) | |
| ローカル DB | Supabase CLI（`supabase start`） | Docker が必要 |
| Node.js | LTS 版 | |

## 2. ディレクトリ構成

モノレポ構成とし、フロントエンドとバックエンドを1つのリポジトリで管理する。

```
reading-app/
├── docs/                          # 要求定義・要件定義・設計書
├── supabase/
│   └── config.toml                # Supabase CLI のローカル環境設定
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts
│   ├── wrangler.jsonc             # Cloudflare Workers のデプロイ設定（静的配信・SPA 対応）
│   ├── .env.example
│   ├── public/
│   └── src/
│       ├── main.tsx               # エントリーポイント
│       ├── App.tsx                # ルーティング定義
│       ├── types.ts               # Item 型・ステータス定義
│       ├── lib/
│       │   ├── supabase.ts        # Supabase クライアント（認証のみ）
│       │   ├── api.ts             # バックエンド API 呼び出し
│       │   ├── tags.ts            # タグ文字列 ⇔ 配列の変換
│       │   └── validation.ts      # 入力チェック
│       ├── auth/
│       │   ├── AuthProvider.tsx   # セッション状態の管理
│       │   └── RequireAuth.tsx    # 未ログイン時のリダイレクト
│       ├── components/
│       │   ├── Header.tsx         # 共通ヘッダー
│       │   ├── ItemForm.tsx       # 登録・編集フォーム（本・サイト共通）
│       │   ├── StatusBadge.tsx    # ステータス表示
│       │   ├── TagList.tsx        # タグ表示
│       │   └── ExternalLink.tsx   # 外部リンク
│       ├── pages/
│       │   ├── LoginPage.tsx
│       │   ├── ItemListPage.tsx   # 一覧（本・サイト共通）
│       │   ├── ItemDetailPage.tsx # 詳細（本・サイト共通）
│       │   ├── ItemNewPage.tsx    # 登録（本・サイト共通）
│       │   └── ItemEditPage.tsx   # 編集（本・サイト共通）
│       └── styles/
└── backend/
    ├── pyproject.toml             # 依存関係（uv で管理）
    ├── uv.lock
    ├── .python-version
    ├── .env.example               # 開発用
    ├── .env.staging.example       # ステージング用
    ├── .env.production.example    # 本番用
    ├── scripts/
    │   └── check_db.py            # 接続確認（マイグレーション用 DB・アプリ用 DB・Data API）
    ├── alembic.ini
    ├── migrations/
    │   ├── env.py
    │   └── versions/
    │       ├── 0001_create_items.py   # テーブル・RLS・権限
    │       ├── 0002_drop_reading_app_api_role.py  # 使わなくなったロールの削除
    │       ├── 0003_lock_down_public_tables.py  # alembic_version の RLS・既定の権限の見直し
    │       ├── 0004_make_memo_nullable.py  # memo を任意項目にする
    │       └── 0005_create_reading_app_api_role.py  # DB に直接つなぐためのロールの作成
    ├── app/
    │   ├── main.py                # FastAPI アプリ・CORS・ルーター登録
    │   ├── config.py              # 環境変数の読み込み
    │   ├── auth.py                # JWT 検証（認証の依存関数）
    │   ├── supabase.py            # Data API クライアント（ユーザーのトークン付き）
    │   ├── db.py                  # DB への直接接続とセッション（まだ API では使わない）
    │   ├── schemas.py             # Pydantic モデル
    │   ├── repository.py          # items の CRUD 処理
    │   └── routers/
    │       └── items.py           # /api/books, /api/sites のルーター生成
    └── tests/
        ├── conftest.py            # テスト用 DB・ユーザー・クライアント
        ├── test_schemas.py        # 入力チェック
        ├── test_auth.py           # JWT 検証
        ├── test_items_api.py      # API の CRUD
        ├── test_supabase_rest.py  # Data API 経由の接続と RLS
        ├── test_config.py         # 環境変数の読み込みとチェック
        ├── test_db.py             # 直接接続のセッション（ロール・ユーザーの切り替え）
        └── test_security.py       # 他ユーザーのデータ・RLS・権限
```

本とサイトは項目と振る舞いがほぼ同じため、画面・API ともに共通の実装を使い、種別（`book` / `site`）を引数で切り替える。

## 3. セキュリティ設計

バックエンドの API は、Supabase の Data API（PostgREST）を project URL と publishable key で呼ぶ。DB に直接つなぐ仕組み（6.2.1）も用意したが、まだ API では使っていない。リクエストにはログイン中のユーザーのアクセストークンを付けるため、DB では `authenticated` ロールとして実行され、RLS がそのまま効く。

### 3.1 基本方針

1. **バックエンドに置く Supabase のキーは publishable key だけにする。** RLS を回避できる secret key（旧 service_role key）は置かない。`SUPABASE_PUBLISHABLE_KEY` が `sb_publishable_` で始まらなければ起動時にエラーにする
2. **Data API にはユーザーのアクセストークンを付けて呼ぶ。** Supabase がトークンを検証し、`authenticated` ロールと `auth.uid()` を設定する
3. **トークンを付け忘れたら何もできない（フェイルクローズ）。** publishable key だけのリクエストは `anon` として扱われ、`anon` には `items` の権限がないためエラーになる
4. **マイグレーションは別の資格情報で実行する。** テーブル作成などの管理者権限（`MIGRATION_DATABASE_URL`）は手元の作業でのみ使い、Render には置かない

### 3.2 DB ロール

| ロール | 用途 | 権限 | 使う場所 |
| --- | --- | --- | --- |
| `postgres` | マイグレーション（Alembic） | 管理者 | 手元の PC のみ |
| `authenticated` | Supabase 標準ロール。RLS の対象 | `items` の select / insert / update / delete | ユーザーのトークン付きで Data API を呼んだとき |
| `anon` | Supabase 標準ロール（未ログイン） | `items` の権限なし | publishable key だけで Data API を呼んだとき |
| `reading_app_api` | バックエンドから DB に直接つなぐためのロール | ログインのみ。`NOINHERIT` のため、`authenticated` の権限は `SET ROLE` するまで使えない | まだ API では使っていない（アプリは Data API 経由のまま）。`DATABASE_URL` でログインし、`user_session`（`app/db.py`）で `authenticated` に切り替える |

`reading_app_api` は `BYPASSRLS` を持たず、スーパーユーザーでもない。テーブルの権限を直接与えないため、`authenticated` に切り替えなければ `items` を読み書きできない。

### 3.3 リクエストごとの Data API クライアント

`app/supabase.py` の `rest_client(access_token)` で、リクエストごとにクライアントを作る。

```python
# app/supabase.py
def rest_client(access_token: str) -> httpx.Client:
    s = get_settings()
    return httpx.Client(
        base_url=f"{s.supabase_url.rstrip('/')}/rest/v1",
        headers={"apikey": s.supabase_publishable_key, "Authorization": f"Bearer {access_token}"},
        timeout=10,
    )
```

- クライアントをリクエスト間で共有しないため、別のリクエストにユーザーのトークンが引き継がれることはない
- トークンは検証済みの `Authorization` ヘッダーの値だけを使い、リクエストボディなどの値は使わない

### 3.4 脅威と対策

| 脅威 | 対策 |
| --- | --- |
| 公開キーを使い、ブラウザから Data API を直接操作される | RLS により、ログインしたユーザー本人の行しか操作できない。新規登録も無効化済み |
| バックエンドのバグで他人のデータを操作してしまう | RLS（3.3）に加え、リポジトリ層でも `user_id` で絞り込む。テストで他ユーザーのデータにアクセスできないことを確認する |
| ユーザーのトークンを付け忘れる | `anon` として扱われ、操作がエラーになる（フェイルクローズ）。テストでも確認する |
| 前のリクエストのトークンが残る | クライアントをリクエストごとに作り、共有しない |
| secret key を取り違えてバックエンドに置く | `sb_publishable_` で始まらないキーは起動時にエラーにする。`check_db.py` も secret key（`items` を読めてしまう）を NG にする |
| クエリの改ざん（インジェクション） | Data API のフィルタは httpx の `params` で渡し、文字列連結・f-string で URL のクエリを組み立てない |
| 送られてきた値で `id` / `user_id` / `type` / 日時を書き換えられる（マスアサインメント） | 入力用 Pydantic モデルにはこれらの項目を持たせない。`extra="forbid"` で想定外の項目はエラーにする。`user_id` は JWT から、`type` はエンドポイントから設定する |
| DB 接続情報の漏えい | Render には DB の接続文字列を置かない（publishable key は公開前提の値）。`DATABASE_URL` と `MIGRATION_DATABASE_URL` は手元の `.env*` にだけ置き、`.env*` は Git 管理外。`DATABASE_URL` は設定のエラーや `repr` に出さない |
| `postgres` の接続文字列を取り違えて `DATABASE_URL` に置く | ユーザーが `reading_app_api`（プーラー経由は `reading_app_api.<プロジェクトID>`）でなければ起動時にエラーにする。`check_db.py` も NG にする |
| 通信の盗聴 | Data API・API とも HTTPS のみ。マイグレーションの DB 接続は `sslmode=require` |
| エラーメッセージからの内部情報漏えい | Data API のエラーや想定外の例外は、500（接続失敗・5xx は 503）と定型文だけを返す。ログにトークンや接続文字列を出さない |
| トークンの偽造・期限切れトークンの利用 | JWKS で署名・有効期限・`aud` を検証する |
| 他ドメインからの API 呼び出し | CORS で Cloudflare Workers（フロントエンド）のオリジンだけを許可する |
| 依存ライブラリの脆弱性 | `uv.lock` でバージョンを固定し、Dependabot（`.github/dependabot.yml`）の PR で更新し、手元で動作確認してからマージする。`pip-audit` で既知の脆弱性を確認する |

## 4. データベース設計

### 4.1 テーブル定義（`items`）

| カラム | 型 | NULL | 既定値 | 説明 |
| --- | --- | --- | --- | --- |
| id | uuid | 不可 | `gen_random_uuid()` | 主キー |
| user_id | uuid | 不可 | `auth.uid()` | 所有者（`auth.users.id` への外部キー、削除時 cascade） |
| type | text | 不可 | | `book` / `site` |
| title | text | 不可 | | タイトル |
| url | text | 可 | | URL |
| memo | text | 可 | | 学んだことのメモ |
| status | text | 可 | | `want_to_read` / `reading` / `done` |
| tags | text[] | 不可 | `'{}'` | タグ（複数） |
| created_at | timestamptz | 不可 | `now()` | 登録日時（自動設定） |
| updated_at | timestamptz | 不可 | `now()` | 更新日時（トリガーで自動更新） |

### 4.2 マイグレーション（`migrations/versions/0001_create_items.py`）

マイグレーションは Alembic で手書きする。テーブルは `op.create_table` で作成し、RLS・トリガー・ロール・権限など ORM で表せない部分は `op.execute` で SQL を実行する。`autogenerate` を使う場合も、生成結果は必ず目で確認する。

適用する内容（SQL で表すと次のとおり）：

```sql
-- テーブル
create table public.items (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  type        text not null check (type in ('book', 'site')),
  title       text not null check (char_length(title) between 1 and 200),
  url         text check (url is null or (url ~ '^https?://' and char_length(url) <= 2048)),
  memo        text check (memo is null or char_length(memo) between 1 and 10000),
  status      text check (status is null or status in ('want_to_read', 'reading', 'done')),
  tags        text[] not null default '{}' check (cardinality(tags) <= 10),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  constraint site_requires_url check (type <> 'site' or url is not null)
);

create index items_user_type_created_idx
  on public.items (user_id, type, created_at desc);

-- updated_at の自動更新
create function public.set_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create trigger items_set_updated_at
  before update on public.items
  for each row execute function public.set_updated_at();

-- 行レベルセキュリティ
alter table public.items enable row level security;

create policy items_select_own on public.items
  for select to authenticated using (user_id = (select auth.uid()));
create policy items_insert_own on public.items
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy items_update_own on public.items
  for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy items_delete_own on public.items
  for delete to authenticated using (user_id = (select auth.uid()));

-- 権限：authenticated にだけ CRUD を許可し、anon には何も与えない
revoke all on public.items from anon;
grant select, insert, update, delete on public.items to authenticated;
```

- `(select auth.uid())` と書くのは、行ごとに関数を呼ばず1回だけ評価させるため（Supabase 推奨の書き方）
- ダウングレード（`downgrade`）では上記を逆順に削除する
- `0001` はバックエンドが DB に直接接続していたころのロール `reading_app_api` も作る。Data API に切り替えたため、`0002` で削除する
- `0005` で、再び DB に直接つなぐ準備として `reading_app_api` を作り直す。パスワードはマイグレーションに書かず、適用後に設定する（11.4）
- `0001` では `memo` を `not null` で作る。任意項目にしたため、`0004` で `not null` を外す（上の SQL は適用後の状態）
- `0003` で、Data API から触れる範囲を必要な分だけに絞る
  - Alembic が `public` に自動で作る `alembic_version` は、RLS を有効にし（ポリシーなし＝全拒否）、`anon` と `authenticated` の権限を外す
  - `items` の `authenticated` の権限を CRUD だけにする（Supabase の既定権限で、RLS の対象外の `TRUNCATE` なども付いていたため）
  - `postgres` が `public` に作る表へ `anon` と `authenticated` の権限が自動で付く既定の設定をやめる
- **`public` に表を追加するときは、同じマイグレーションで RLS の有効化・ポリシー・`grant` を必ず書く。** `grant` を書かないと Data API から使えず、RLS を忘れると `test_security.py` が失敗する

### 4.3 入力チェックの役割分担

- 入力チェックは API（Pydantic）で行い、DB の CHECK 制約は最後の防御として同じ条件を持たせる
- タグ1件ごとの文字数（30文字以内）と重複除去は API 側でのみチェックする（配列要素への CHECK 制約は書きにくいため）

## 5. 認証設計

### 5.1 認証の流れ

```
1. フロント: supabase.auth.signInWithPassword(email, password)
      → Supabase Auth がアクセストークン（JWT）を発行。セッションはブラウザに保存される
2. フロント: API 呼び出し時に Authorization: Bearer <アクセストークン> を付与
3. バックエンド: JWKS（公開鍵）で JWT の署名・有効期限・audience を検証
      → 検証 OK なら sub（ユーザーID）を取得
4. バックエンド: publishable key とアクセストークンを付けて Data API を呼ぶ（3.3）
      → Supabase が authenticated ロールとユーザーID を設定し、RLS により自分の行だけが対象になる
```

### 5.2 バックエンドの JWT 検証（`app/auth.py`）

- JWKS の URL：`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`
- 検証内容：署名（ES256 / RS256）、有効期限（`exp`）、`aud = "authenticated"`、`sub` が UUID 形式であること
- 公開鍵は PyJWT の `PyJWKClient` でキャッシュし、リクエストごとに取得しない
- `exp` と `sub` は必須。時計のずれは 10 秒（`leeway`）まで許容する
- `Authorization` ヘッダーがない、または検証に失敗した場合は 401 を返す
- 公開鍵を取得できず検証できない場合は、401 ではなく 503 を返す（フロントは 401 でログアウトするため）。トークンの `kid` が公開鍵の一覧にない場合は 401
- `CurrentUser` は、Data API の呼び出しに使う `access_token` も持つ（`repr` には出さない）
- Supabase プロジェクトが旧方式（HS256 の共有シークレット）の場合は、管理画面の **JWT Keys** から非対称鍵（Signing Keys）に移行してから使う

```python
# app/auth.py（イメージ）
@dataclass(frozen=True)
class CurrentUser:
    id: str
    access_token: str = field(repr=False)

def get_current_user(cred = Depends(HTTPBearer(auto_error=False)),
                     jwks = Depends(get_jwks_client)) -> CurrentUser:
    if cred is None:
        raise _unauthorized("認証が必要です")
    # ヘッダーが読めない、alg が ES256 / RS256 でない、kid がない場合は、鍵を取りに行かず 401
    header = jwt.get_unverified_header(cred.credentials)
    ...
    try:
        key = jwks.get_signing_key(header["kid"])
    except Exception:
        ...  # 一覧にない kid は 401、それ以外（取得・解析の失敗）は 503
    try:
        payload = jwt.decode(cred.credentials, key, algorithms=["ES256", "RS256"],
                             audience="authenticated", leeway=10,
                             options={"require": ["exp", "sub"]})
        user_id = str(uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized() from None
    return CurrentUser(id=user_id, access_token=cred.credentials)
```

### 5.3 フロントエンドのセッション管理

- `AuthProvider` で `supabase.auth.getSession()` と `onAuthStateChange` を使ってセッションを管理する
- `RequireAuth` で未ログイン時に `/login` へリダイレクトする
- トークンの自動更新は supabase-js に任せる。API 呼び出し時は毎回 `getSession()` で最新のトークンを取得する
- API が 401 を返した場合は `signOut()` して `/login` へ遷移する

## 6. バックエンド設計

### 6.1 モジュール構成

| ファイル | 役割 |
| --- | --- |
| `main.py` | FastAPI アプリ生成、CORS 設定、ルーター登録、例外ハンドラー・ミドルウェア、`/api/health` |
| `config.py` | 環境変数を読み込む（pydantic-settings） |
| `auth.py` | JWT 検証、`get_current_user` 依存関数 |
| `supabase.py` | ユーザーのトークン付き Data API クライアント（`rest_client`） |
| `db.py` | DB に直接つなぐエンジンと、ユーザーごとのセッション（`user_session`）。まだ API では使わない |
| `schemas.py` | リクエスト・レスポンスの Pydantic モデル |
| `repository.py` | items の CRUD（一覧・取得・作成・更新・削除） |
| `routers/items.py` | `create_items_router(item_type)` で本・サイトのルーターを生成 |

処理の流れ：`routers` → `repository` → Data API（`supabase.py`）。ルーターから直接 Data API を呼ばない。

`main.py` での登録：

```python
app.include_router(create_items_router("book"), prefix="/api/books", tags=["books"])
app.include_router(create_items_router("site"), prefix="/api/sites", tags=["sites"])
```

### 6.2 Data API 接続（`app/supabase.py`）

| 設定 | 値 | 理由 |
| --- | --- | --- |
| 接続先 | `{SUPABASE_URL}/rest/v1` | Supabase の Data API（PostgREST）。HTTPS なので Render から IPv4 で届く |
| `apikey` ヘッダー | publishable key | プロジェクトの識別。これだけでは `anon` として扱われ、`items` を操作できない |
| `Authorization` ヘッダー | `Bearer <ユーザーのアクセストークン>` | `authenticated` ロールと `auth.uid()` を設定させ、RLS を効かせる |
| タイムアウト | 10 秒 | Data API が応答しないときにリクエストを止める |

- 作成・更新・削除で結果の行が必要なときは `Prefer: return=representation` を付ける
- RLS で対象外の行は、エラーではなく 0 件（空の配列）として返る

#### 6.2.1 DB への直接接続（`app/db.py`）

SQLAlchemy で DB に直接つなぐための仕組み。**まだ API からは使っておらず、`repository.py` は Data API を呼ぶ。**

`user_session(user)` は、すべての DB 操作を1つのトランザクションにまとめるコンテキストマネージャー。先頭で次の3つを設定し、正常に終われば commit、例外が出れば rollback する。

| 設定 | 内容 |
| --- | --- |
| `set local role authenticated` | RLS の対象ロールに切り替える。切り替えないと `items` は権限エラーになる（フェイルクローズ） |
| `request.jwt.claims` | `auth.uid()` が返すユーザーID（検証済みの JWT の `sub`）とロール。値はバインド変数で渡す |
| `statement_timeout` | 10 秒。終わらない SQL を止める |

- 3つともトランザクション内だけで有効にする。接続をプールに返すと消えるため、別のリクエストにロールやユーザーが引き継がれない
- トランザクションの途中で `commit()` を呼ばない。レスポンス用モデルへの変換は `with` の中で済ませる
- FastAPI の `yield` 依存関数にはしない。後処理がレスポンスの送信後に走り、commit に失敗しても成功を返してしまうため

| エンジンの設定 | 値 | 理由 |
| --- | --- | --- |
| 接続先 | `DATABASE_URL`（ステージング・本番は Session pooler、`sslmode=require`） | Supabase の直接接続は IPv6 のみで、Render から接続できないため |
| プール | `pool_size=5`, `max_overflow=0`, `pool_timeout=10` | 接続数を 5 本までにし、空きを待つのは 10 秒まで |
| 切断の検知 | `pool_pre_ping=True` | 切れた接続を使う前に見つけてつなぎ直す |
| 接続のタイムアウト | `connect_timeout=10` | DB が応答しないときに 10 秒で諦める |
| エラーの表示 | `hide_parameters=True` | SQLAlchemy のエラーに、SQL に渡した値を出さない。DB が返すメッセージには値が入ることがあるため、エラーの本文はログに出さない |

### 6.3 リポジトリ（`app/repository.py`）

| 関数 | 処理 |
| --- | --- |
| `list_items(user, type)` | `user_id` と `type` で絞り込み、`created_at desc` で全件取得 |
| `get_item(user, type, id)` | 1件取得。なければ `None` |
| `create_item(user, type, data)` | insert し、`Prefer: return=representation` で作成した行を返す |
| `update_item(user, type, id, data)` | 全項目を置き換えて update。対象がなければ `None` |
| `delete_item(user, type, id)` | delete。削除できたら `True` |

- `user` は `CurrentUser`。トークンとユーザー ID はここから取り出す
- 実装済みは `get_item` と `create_item`。`list_items`・`update_item`・`delete_item` は未実装
- すべての関数で `user_id` と `type` を必ず条件に含める（作成では送る行に設定する。RLS と合わせた二重のチェック）
- 引数の `data` は Pydantic モデルで、許可された項目（title, url, memo, status, tags）だけを Data API に送る

### 6.4 Pydantic モデル（`app/schemas.py`）

| モデル | 用途 | 項目 |
| --- | --- | --- |
| `ItemBase` | 共通入力 | title, memo, status, tags |
| `BookIn` | 本の登録・更新 | ItemBase + url（任意） |
| `SiteIn` | サイトの登録・更新 | ItemBase + url（必須） |
| `ItemOut` | レスポンス | id, title, url, memo, status, tags, created_at, updated_at |

- 入力モデルは `model_config = ConfigDict(extra="forbid")` とし、`id` / `user_id` / `type` / 日時などを送られたら 422 にする
- `ItemOut` は Data API が返す JSON から変換する。`user_id` はレスポンスに含めない

入力チェック（要件定義書 4.2 に対応）：

| 項目 | ルール |
| --- | --- |
| title | 前後の空白を除去し、1〜200文字 |
| url | 前後の空白を除去し、`^https?://` に一致、2048文字以内。空文字は `null` として扱う |
| memo | 任意。10,000文字以内。空文字・前後の空白だけの場合は `null` として扱う |
| status | `want_to_read` / `reading` / `done` / `null` |
| tags | 各タグの前後空白を除去、空のタグは除外、1タグ30文字以内、重複を除去、最大10個 |

- 「前後の空白」は、フロントの JavaScript の `trim()` と同じ範囲にする（Python の `str.strip()` とは対象の文字が異なる）
- NUL 文字（`\u0000`）と対になっていないサロゲートは DB に保存できないため、title・url・memo・tags のどれでも拒否する

`url` は `HttpUrl` 型を使わず文字列として扱う（`HttpUrl` は末尾に `/` を付けるなど、入力値を書き換えるため）。

### 6.5 エンドポイントの処理

`{type}` はルーター生成時に固定した値（`book` / `site`）。

| API | 処理 |
| --- | --- |
| GET 一覧 | `list_items` を呼び、配列で返す（200） |
| GET 詳細 | `get_item` を呼ぶ。`None` なら 404 |
| POST | `create_item` を呼び、作成した行を返す（201） |
| PUT | `update_item` を呼ぶ。`None` なら 404 |
| DELETE | `delete_item` を呼ぶ。`False` なら 404、成功時 204 |

- `id` は UUID 型でパスから受け取る（形式不正は FastAPI が 422 を返す）
- 他ユーザーの行は見えないため、存在しない場合と同じく 404 になる
- 公開鍵の取得失敗や、Data API への接続失敗・5xx は 503（6.7）
- 実装済みは GET 詳細と POST。詳しい仕様は [api設計書](./api.md)

### 6.6 CORS

- `CORS_ORIGINS` 環境変数（カンマ区切り）に書いたオリジンだけを許可する。`*` は使わない
- 許可メソッド：GET, POST, PUT, DELETE。許可ヘッダー：`Authorization`, `Content-Type`

### 6.7 エラーハンドリング

- 入力チェックエラーは 422 を返す。`detail` は配列で、各要素は `type`・`loc`・`msg` だけにする（FastAPI 標準の `input` などは返さない）
- Data API への接続失敗・タイムアウト・5xx は 503 `{ "detail": "サーバーに接続できません。時間をおいてもう一度お試しください" }` を返す
- Data API の 4xx と想定外の例外はログを出力し、500 `{ "detail": "サーバーエラーが発生しました" }` を返す（内部情報は返さない）
- 想定外の例外の 500 は、CORS ミドルウェアの内側に置いたミドルウェアで返す（外側で返すと CORS ヘッダーが付かず、ブラウザがレスポンスを読めない）
- ログにはリクエストのパス・ステータス・エラー種別を出し、`Authorization` ヘッダーや接続文字列は出さない

## 7. フロントエンド設計

### 7.1 ルーティング

| パス | コンポーネント | 認証 |
| --- | --- | --- |
| `/login` | `LoginPage` | 不要（ログイン済みなら `/books` へ） |
| `/` | `/books` へリダイレクト | 必要 |
| `/books` | `ItemListPage type="book"` | 必要 |
| `/books/new` | `ItemNewPage type="book"` | 必要 |
| `/books/:id` | `ItemDetailPage type="book"` | 必要 |
| `/books/:id/edit` | `ItemEditPage type="book"` | 必要 |
| `/sites` 〜 `/sites/:id/edit` | 上記と同じコンポーネントに `type="site"` | 必要 |
| 上記以外 | 「ページが見つかりません」表示 | — |

### 7.2 API クライアント（`lib/api.ts`）

- `VITE_API_BASE_URL` をベース URL とする
- 呼び出しのたびに `getSession()` でトークンを取得し、`Authorization` ヘッダーを付ける
- 提供する関数：`listItems(type)`, `getItem(type, id)`, `createItem(type, input)`, `updateItem(type, id, input)`, `deleteItem(type, id)`
- `type` から `/api/books` または `/api/sites` のパスを組み立てる
- エラー時は HTTP ステータスと `detail` を持つ `ApiError` を投げる

データ取得はページごとに `useEffect` + `useState` で行い、状態管理ライブラリは使わない。

### 7.3 画面ごとの設計

| 画面 | 主な表示・操作 |
| --- | --- |
| ログイン | メールアドレス、パスワード、ログインボタン。送信中はボタンを無効化 |
| 一覧 | 表形式（タイトル／URL／ステータス／タグ／登録日）。右上に「新規登録」ボタン。タイトルをクリックすると詳細へ |
| 詳細 | 全項目を表示。メモは改行を保持して表示（`white-space: pre-wrap`）。「編集」「削除」ボタン |
| 登録・編集 | `ItemForm` を使う。編集時は既存値を初期表示。「キャンセル」と「登録」（編集時は「保存」）ボタン。見た目は [Miro のワイヤーフレーム](https://miro.com/app/board/uXjVE_FB3ts=/) に合わせる |

`ItemForm` の仕様：

- 入力項目：タイトル、URL、メモ（テキストエリア）、ステータス（セレクト）、タグ（チップ表示の入力欄）
- URL のラベルは、本なら「URL（任意）」、サイトなら「URL」とする
- タグは Enter・「,」「、」で確定してチップになり、× で削除する（`TagInput`）。送信時に入力途中の文字列も含めて配列へ変換する（`lib/tags.ts`）
- 送信前に要件定義書 4.2 と同じチェックと、使えない文字（NUL・対になっていないサロゲート）の拒否を行い（`lib/validation.ts`）、項目ごとにエラーを表示する。API から 422 が返った場合はフォーム上部にエラーを表示する
- 送信中は保存ボタンを無効化し、二重送信を防ぐ

### 7.4 表示ルール

- 登録日は `YYYY/MM/DD` 形式（ブラウザのローカル時刻）で表示する
- ステータス・メモが未設定の場合は「—」を表示する
- 外部リンクは `ExternalLink` コンポーネントで `target="_blank" rel="noopener noreferrer"` を付ける
- ユーザーが入力した文字列は React の通常の描画（自動エスケープ）で表示し、`dangerouslySetInnerHTML` は使わない
- URL は `http://` / `https://` で始まる場合だけリンクにする（`javascript:` などを防ぐ）

### 7.5 読み込み中の表示

- データ取得中は「読み込み中…」を表示する
- Render の初回起動待ちに配慮し、5秒以上応答がない場合は「サーバーを起動しています。少々お待ちください（最大1分程度）」と表示する
- 取得に失敗した場合はエラーメッセージと「再読み込み」ボタンを表示する

## 8. 環境変数

### 8.1 フロントエンド（`frontend/.env`）

| 変数 | 内容 | 例 |
| --- | --- | --- |
| `VITE_SUPABASE_URL` | Supabase プロジェクト URL | `https://xxxx.supabase.co` |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | publishable key（旧 anon key） | `sb_publishable_...` |
| `VITE_API_BASE_URL` | バックエンドの URL | `http://localhost:8000` |

フロントの環境変数はビルド後のコードに含まれ、誰でも見られる。公開してよい値だけを置く。

### 8.2 バックエンド（開発は `backend/.env`、ステージングは `backend/.env.staging`、本番は `backend/.env.production`）

| 変数 | 内容 | 置き場所 |
| --- | --- | --- |
| `SUPABASE_URL` | Supabase プロジェクト URL（Data API の呼び出しと JWKS の取得に使う） | ローカル・Render |
| `SUPABASE_PUBLISHABLE_KEY` | publishable key（`sb_publishable_...`）。Project Settings → API Keys で確認する | ローカル・Render |
| `CORS_ORIGINS` | 許可するオリジン（カンマ区切り） | ローカル・Render |
| `DATABASE_URL` | `reading_app_api` ロールでの接続文字列（アプリ用）。まだ API では使わないため、未設定でも起動する。値があるときは、ユーザーが `reading_app_api` でなければ起動時にエラーにする | ローカルのみ（Render に追加するのは、API を直接接続に切り替える PR のマージ前） |
| `MIGRATION_DATABASE_URL` | `postgres` ロールでの接続文字列（Alembic 用） | **ローカルのみ**（Render には置かない） |
| `TEST_DATABASE_URL` | ローカル Supabase の接続文字列（テスト用） | ローカルのみ |

- `.env`・`.env.staging`・`.env.production` は `.gitignore` に入れ、リポジトリには `.env.example`・`.env.staging.example`・`.env.production.example` のみを置く
- secret key（旧 service role key）は使わないため、どこにも設定しない（パスワード変更時など、手元の作業でのみ使う）

## 9. 開発環境

### 9.1 事前準備

- Docker Desktop
- uv
- Node.js（LTS）
- Supabase CLI

### 9.2 起動方法

| 対象 | コマンド | URL |
| --- | --- | --- |
| ローカル DB | `supabase start` | Postgres: `localhost:54322`、管理画面: http://localhost:54323 |
| マイグレーション | `cd backend && uv run alembic upgrade head` | — |
| バックエンド | `cd backend && uv sync && uv run uvicorn app.main:app --reload` | http://localhost:8000（API ドキュメント：`/docs`） |
| フロントエンド | `cd frontend && npm install && npm run dev` | http://localhost:5173 |
| バックエンドテスト | `cd backend && uv run pytest` | — |
| フロントエンドテスト | `cd frontend && npm test` | — |

- 開発中はローカルの Supabase を使う。ステージング・本番の Supabase に接続するのは、マイグレーションと接続確認のときだけ
- テスト（`TEST_DATABASE_URL`・`DATABASE_URL`）はテーブルの中身を書き換えるため、ローカルの Supabase でのみ実行する。ステージング・本番には向けない（ローカル以外を指定すると、テストは始まらずに終了する）
- 接続確認は `cd backend && uv run python scripts/check_db.py`（開発）、`uv run python scripts/check_db.py .env.staging`（ステージング）、`uv run python scripts/check_db.py .env.production`（本番）
- `.env.staging` と `.env.production` は `.worktreeinclude` の対象外なので、worktree には引き継がれない
- `check_db.py` は、マイグレーション用 DB・アプリ用 DB（`DATABASE_URL`）・Data API の 3 つを確認する。アプリ用 DB では、`reading_app_api` のままでは `items` を読めず、`authenticated` に切り替えると読めることを確かめる
- ローカルの `reading_app_api` のパスワードは、テスト（`uv run pytest`）を実行すると `DATABASE_URL` と同じ値に設定される。`DATABASE_URL` が未設定なら `.env.example` の値になる。ステージング・本番は 11.4 の手順で設定する

## 10. テスト設計（テスト駆動開発）

### 10.1 進め方

1機能ずつ、次のサイクルで実装する。

1. **Red**：これから作る振る舞いのテストを書き、失敗することを確認する
2. **Green**：テストが通る最小限の実装をする
3. **Refactor**：テストが通ったまま、コードを整理する

テストは「要件定義書の項目」と対応づけて書き、テスト名から仕様が読めるようにする（例：`test_サイトはURLなしで登録できない`）。

### 10.2 バックエンド

| 種類 | 対象 | 方法 |
| --- | --- | --- |
| 単体 | `schemas.py`（入力チェック） | Pydantic モデルに直接値を渡す。境界値（0 / 1 / 200 / 201 文字など）を網羅する |
| 単体 | `auth.py`（JWT 検証） | テスト用の鍵ペアでトークンを作り、JWKS クライアントと公開鍵の取得を差し替える。正常・期限切れ・署名不正・aud 不正・ヘッダーなし・公開鍵の取得失敗を確認する |
| API | `routers` + `repository` | TestClient で API を呼ぶ（現在は登録と詳細取得）。ローカル Supabase に作ったテスト用ユーザーの本物のトークンと DB を使う。Data API の異常系だけは応答を差し替える |
| 設定 | `config.py` | 不正な値を拒否し、エラーや `repr` に接続文字列を出さないことを確認する |
| セッション | `db.py` | ローカルの DB に `reading_app_api` で接続して確認する |
| セキュリティ | RLS・権限 | 下のとおり |

セキュリティテストで確認すること（DB の権限は `test_security.py`、API の 404・422 は `test_items_api.py`）：

- ユーザー A で作ったデータは、ユーザー B の一覧・詳細・更新・削除の対象にならない（404 になる）
- 本の ID を `/api/sites/{id}` で指定しても取得できない
- ユーザーのトークンを付けずに（publishable key だけで）`items` を読むと権限エラーになる（フェイルクローズ）。Data API 経由の確認は `test_supabase_rest.py` で行う
- `public` の全テーブルで RLS が有効になっている。`alembic_version` は Data API のロールから操作できない
- `items` の `authenticated` の権限は CRUD だけで、新しく作った表には権限が自動で付かない
- `reading_app_api` はログインと `authenticated` への切り替えだけができ、`items` と `alembic_version` の権限を直接持たない
- `user_session` を通さずに `reading_app_api` で接続すると、`items` は権限エラーになる。接続を使い回しても、前のユーザーのロール・ユーザーID・`statement_timeout` は残らない（commit と rollback の両方。`test_db.py`）
- `set_config` でユーザー B を設定した状態では、ユーザー A の行が見えない（RLS が効いている）
- リクエストボディに `user_id` / `id` / `type` を含めると 422 になる

テスト用 DB の扱い：

- `conftest.py` でテスト開始時にマイグレーションを適用し、`reading_app_api` のパスワードを設定し（9.2）、テスト用ユーザー A・B を `auth.users` に作成する
- 各テストの後に `items` を空にし、テスト同士が影響しないようにする

### 10.3 フロントエンド

| 種類 | 対象 | 方法 |
| --- | --- | --- |
| 単体（TDD） | `lib/tags.ts`、`lib/validation.ts` | Vitest で入出力を確認する |
| コンポーネント（TDD） | `ItemForm` | React Testing Library で入力・エラー表示・送信内容を確認する |
| 手動 | 各画面 | 全画面の CRUD、ログイン・ログアウト、未ログイン時のリダイレクト |

### 10.4 結合確認（デプロイ後・手動）

- 本番環境で CRUD が一通り動くこと
- 外部リンクが新しいタブで開くこと
- 未ログインで API を直接呼ぶと 401 になること

## 11. デプロイ設計

### 11.1 フロントエンド（Cloudflare Workers）

Workers の静的アセット配信（Static Assets）を使う。Worker のコードは書かず、ビルド済みのファイルを配信するだけにする（静的アセットへのリクエストは無料）。

| 設定 | 値 |
| --- | --- |
| 連携 | Workers Builds で GitHub リポジトリと連携（main ブランチへの push で自動デプロイ） |
| region | Tokyo |
| ルートディレクトリ | `frontend` |
| ビルドコマンド | `npm run build` |
| デプロイコマンド | `npx wrangler deploy` |
| 出力ディレクトリ | `dist`（`wrangler.jsonc` の `assets.directory` で指定） |
| 環境変数 | 8.1 の3つを Workers Builds の**ビルド変数**に設定する（`VITE_API_BASE_URL` は Render の URL） |
| SPA 対応 | `wrangler.jsonc` の `not_found_handling` を `single-page-application` にし、直接 URL アクセス時も `index.html` を返す |
| URL | `https://reading-app.<アカウントのサブドメイン>.workers.dev` |

`frontend/wrangler.jsonc`：

```jsonc
{
  "name": "reading-app",
  "compatibility_date": "2026-12-01",
  "assets": {
    "directory": "./dist",
    "not_found_handling": "single-page-application"
  }
}
```

- `VITE_*` の値はビルド時にコードへ埋め込まれる。Worker の実行時の変数（Variables and Secrets）に設定してもフロントには反映されないため、必ずビルド変数に設定する
- `wrangler` は `devDependencies` に追加し、バージョンを `package-lock.json` で固定する
- `miniflare`（`wrangler` の依存）が脆弱性のある `ws` 8.23.1 に固定しているため、`package.json` の `overrides` で 8.23.4 以上に上書きしている。`miniflare` が 8.23.4 以上に依存するようになったら削除する

### 11.2 バックエンド（Render）

| 設定 | 値 |
| --- | --- |
| サービス種別 | Web Service（無料プラン） |
| 連携 | GitHub リポジトリ連携（main ブランチへの push で自動デプロイ） |
| region | Singapore |
| ルートディレクトリ | `backend` |
| ビルドコマンド | `pip install uv && uv sync --frozen --no-dev` |
| 起動コマンド | `uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| ヘルスチェック | `/api/health` |
| 環境変数 | `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `CORS_ORIGINS`（Cloudflare Workers の URL）, `PYTHON_VERSION=3.12.12` |

- `PYTHON_VERSION` は patch まで含めて指定する（Render の仕様で `3.12` のような省略形は使えない）
- `CORS_ORIGINS` の末尾の `/` は読み込み時に取り除くため、付いていても付いていなくてもよい
- `MIGRATION_DATABASE_URL`・`TEST_DATABASE_URL` は Render に置かない（アプリの起動には不要）
- `DATABASE_URL` もまだ Render に置かない。API を直接接続に切り替える PR のマージ前に追加する
- Render は Blueprint（`render.yaml`）を使わず、ダッシュボードで上表のとおり設定する

マイグレーションは Render では実行しない。手元の PC から `uv run --env-file .env.production alembic upgrade head` を実行する。

デプロイ手順（初回）：

1. 本番 Supabase を 11.3 のとおり用意する（マイグレーションと `reading_app_api` のパスワード設定まで）
2. `cd backend && uv run python scripts/check_db.py .env.production` で、マイグレーション用 DB・アプリ用 DB・Data API がすべて OK になることを確認する
3. Render で Web Service を作り、上表の設定と環境変数を入れてデプロイする
4. `https://<Render の URL>/api/health` が `{"status":"ok"}` を返すことを確認する
5. Cloudflare Workers の URL が決まったら `CORS_ORIGINS` を更新する（保存時に再デプロイを選び、新しい値を反映する）

本番マイグレーション手順（スキーマ変更時）：

1. 先にステージングで試す：`backend` で `uv run --env-file .env.staging alembic upgrade head` を実行し、`uv run python scripts/check_db.py .env.staging` が OK になることを確認する（失敗したら本番には流さず、マイグレーションを直す）
2. マイグレーションを含む PR を main にマージする前に、`uv run --env-file .env.production alembic current` を実行し、本番の現在のリビジョンを確認する
3. `uv run --env-file .env.production alembic upgrade head` を実行する
4. もう一度 `alembic current` を実行し、`(head)` になっていることを確認してから PR をマージする（Render が新しいコードをデプロイする）

### 11.3 Supabase（ステージング・本番）

Supabase のプロジェクトはステージング用と本番用の2つを作り、どちらも下表のとおり設定する（ステージングは `.env.staging`、本番は `.env.production` を使う）。ステージングは本番に流す前にマイグレーションを試すための環境で、日々の開発やテストには使わない。

| 作業 | 内容 |
| --- | --- |
| region | Tokyo |
| マイグレーション | 手元から `uv run --env-file .env.production alembic upgrade head` |
| `reading_app_api` のパスワード | マイグレーション後に 11.4 の手順で設定し、`DATABASE_URL` にする（手元のみ） |
| ユーザー作成 | Authentication → Users → Add user（Auto Confirm User にチェック） |
| サインアップ無効化 | Authentication → Sign In / Providers → Allow new users to sign up をオフ |
| JWT 署名鍵 | JWT Keys で非対称鍵（Signing Keys）が有効になっていることを確認 |
| Data API のキー | Project Settings → API Keys の publishable key を `SUPABASE_PUBLISHABLE_KEY` にする |
| マイグレーション用の接続文字列 | Connect → Session pooler の接続文字列を `MIGRATION_DATABASE_URL` にする（手元のみ） |

### 11.4 `reading_app_api` のパスワード設定

`0005` を適用した直後の `reading_app_api` にはパスワードがなく、ログインできない。ステージングと本番で別のパスワードを、手元の `psql` から設定する（ローカルはテストが自動で設定する。9.2 を参照）。

1. 十分に長いランダムなパスワードを作り、パスワードマネージャーに保存する（接続文字列にそのまま入れられるよう、英数字だけにする）
2. `postgres` ロールで接続する。接続文字列は `MIGRATION_DATABASE_URL` と同じ接続先だが、先頭を `postgresql+psycopg://` ではなく `postgresql://` にする。`postgres` のパスワードは接続文字列に書かず、聞かれたら入力する

   ```bash
   # Session pooler
   psql "postgresql://postgres.<プロジェクトID>@<ホスト>:5432/postgres?sslmode=require"
   ```

3. `psql` の中で次を実行し、1 のパスワードを2回入力する

   ```
   \password reading_app_api
   ```

4. 手元の `.env.staging`・`.env.production` の `DATABASE_URL` に、このパスワードを入れた接続文字列を書く。接続先は `MIGRATION_DATABASE_URL` と同じ Session pooler で、ユーザーは `reading_app_api.<プロジェクトID>` にする
5. `uv run python scripts/check_db.py .env.staging`（本番は `.env.production`）が OK になることを確認する

- `alter role ... password '...'` は使わない。パスワードの平文がコマンドの履歴や DB のログに残ることがある。`\password` は入力を表示せず、暗号化した値だけを DB に送る
- `0005` を `downgrade` するとロールごと消えるため、もう一度 `upgrade` した後にパスワードを設定し直す
- API はまだこのロールでつながないため、Render に `DATABASE_URL` を置く必要はない。API を直接接続に切り替える PR のマージ前に追加する

## 12. 実装順序

各ステップはテスト駆動開発（10.1）で進める。

1. 環境構築：Supabase CLI・uv・Vite の初期化、`supabase start`
2. DB：マイグレーション作成 → セキュリティテスト（RLS・権限）を先に書いて通す
3. バックエンド：入力チェック → JWT 検証 → リポジトリ → API（一覧 → 詳細 → 登録 → 更新 → 削除）
4. フロントエンド：`lib`（タグ変換・入力チェック）→ 認証（ログイン・ログアウト）→ 一覧 → 詳細 → 登録・編集 → 削除
5. デプロイ：ステージング・本番 Supabase の設定 → Render → Cloudflare Workers → CORS 設定の更新 → 本番での動作確認

## 13. 実装時に確認する事項

| 事項 | 確認方法 | 想定どおりでない場合 |
| --- | --- | --- |
| 本番の publishable key で Data API に届き、ログインなしでは `items` を読めないか | `check_db.py .env.production` | Project Settings → API Keys と Data API の公開スキーマ（`public`）を見直す |
| ユーザーのトークン付きで `items` を読み書きできるか | 本番での動作確認（10.4） | `items` への `authenticated` の権限と RLS を見直す |
