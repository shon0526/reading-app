# api設計書

本書は、バックエンド（`backend/app/`）の**現時点の実装**をもとに API の仕様をまとめたものである。設計の全体像は [設計書](./Design.md) の 6 章、認証の仕組みは [認証・権限](./auth.md) を参照。

## 1. 共通仕様

| 項目 | 内容 |
| --- | --- |
| ベース URL | ローカルは `http://localhost:8000`。フロントエンドは `VITE_API_BASE_URL` で指定する |
| 形式 | リクエスト・レスポンスとも JSON（`Content-Type: application/json`） |
| 認証 | `Authorization: Bearer <Supabase のアクセストークン>`（`/api/health` は不要） |
| 日時 | ISO 8601（UTC、例：`2027-01-01T06:00:00.123456Z`） |
| CORS | `CORS_ORIGINS` に書いたオリジンだけを許可する |

## 2. エンドポイント一覧

| メソッド | パス | 認証 | 成功 | 内容 |
| --- | --- | --- | --- | --- |
| GET | `/api/health` | 不要 | 200 | 死活確認。`{"status": "ok"}` を返す |
| POST | `/api/books` | 必要 | 201 | 本の登録 |
| GET | `/api/books/{id}` | 必要 | 200 | 本の1件取得 |
| POST | `/api/sites` | 必要 | 201 | サイトの登録 |
| GET | `/api/sites/{id}` | 必要 | 200 | サイトの1件取得 |

**一覧（GET `/api/books`・`/api/sites`）、更新（PUT）、削除（DELETE）は未実装**で、呼ぶと 405 `{"detail": "Method Not Allowed"}` を返す。画面の一覧、編集の保存、削除は今はこのエラーになる。

## 3. 登録（POST `/api/books`・`/api/sites`）

### 3.1 リクエスト項目

種別（本・サイト）はパスで決まり、ユーザーはトークンから決まる。

| 項目 | 型 | 必須 | ルール |
| --- | --- | --- | --- |
| `title` | 文字列 | ○ | 前後の空白を除去して 1〜200 文字 |
| `url` | 文字列 / null | サイトのみ ○ | 前後の空白を除去する。`http://` か `https://` で始まり、2048 文字以内。本は省略・`null`・空文字を `null` として保存する |
| `memo` | 文字列 / null | — | 前後の空白を除去して 10,000 文字以内。空になる場合は `null`。途中の改行は保持する |
| `status` | 文字列 / null | — | `want_to_read`（読みたい）/ `reading`（読書中）/ `done`（読了）/ `null`。空文字は不可 |
| `tags` | 文字列の配列 | — | 各タグの前後の空白を除去し、空のタグと重複を除く。その後で 10 個以内、1 タグ 30 文字以内。省略時は `[]`（`null` は不可） |

- 上記以外の項目（`id`、`user_id`、`type`、`created_at` など）を送ると 422
- 「空白」は JavaScript の `trim()` と同じ範囲（全角空白、改行、BOM などを含む）
- NUL 文字（`\u0000`）と、対になっていないサロゲートは、どの文字列項目でも 422「使用できない文字が含まれています」
- API の文字数はコードポイント数で数える。画面のフォームは JavaScript の `length`（UTF-16 の単位）で数えるため、絵文字などは画面の方が早く上限になる
- タグの「,」「、」区切りは画面側の処理で、API は配列の要素をそのまま 1 つのタグとして扱う

### 3.2 リクエスト例

```http
POST /api/sites HTTP/1.1
Authorization: Bearer <アクセストークン>
Content-Type: application/json

{
  "title": "FastAPI のチュートリアル",
  "url": "https://example.com/fastapi",
  "memo": "依存関係の注入を学んだ。\n次は認証。",
  "status": "reading",
  "tags": ["Python", "API"]
}
```

本は `url` を省略できる。最小のリクエストは `{"title": "リーダブルコード"}`。

### 3.3 レスポンス例（201 Created）

```json
{
  "id": "3f2b8c1e-5a4d-4e8f-9b0a-1c2d3e4f5a6b",
  "title": "FastAPI のチュートリアル",
  "url": "https://example.com/fastapi",
  "memo": "依存関係の注入を学んだ。\n次は認証。",
  "status": "reading",
  "tags": ["Python", "API"],
  "created_at": "2027-01-01T06:00:00.123456Z",
  "updated_at": "2027-01-01T06:00:00.123456Z"
}
```

`user_id` と `type` は返さない。保存された値（空白の除去後）が返る。

## 4. 1件取得（GET `/api/books/{id}`・`/api/sites/{id}`）

成功時は 200 で、3.3 と同じ形式を返す。

次の場合はいずれも 404 `{"detail": "データが見つかりません"}` を返し、区別しない（他人のデータがあるかどうかを知らせないため）。

- その `id` のデータがない
- 他のユーザーのデータ
- 種別が違う（本の `id` を `/api/sites/{id}` で指定した、またはその逆）

`id` が UUID の形式でない場合は 422。

## 5. エラー

| ステータス | `detail` | 起きる場合 |
| --- | --- | --- |
| 401 | `認証が必要です` | `Authorization` ヘッダーがない、Bearer 形式でない |
| 401 | `認証情報が無効です` | トークンが壊れている、期限切れ、署名や `aud`・`sub` が不正 |
| 404 | `データが見つかりません` | 4 章の場合 |
| 422 | エラーの配列 | 入力チェックエラー、JSON の形式不正、`id` の形式不正 |
| 500 | `サーバーエラーが発生しました` | DB が制約違反や権限エラーなどを返した、想定外の例外 |
| 503 | `サーバーに接続できません。時間をおいてもう一度お試しください` | 公開鍵（JWKS）を取得できない、DB に接続できない・接続が切れた、空いている接続を待つ時間や SQL の実行時間が 10 秒を超えた |

- 401 には `WWW-Authenticate: Bearer` ヘッダーが付く
- 定義していないパスは 404 `Not Found`、定義していないメソッドは 405 `Method Not Allowed`
- `detail` は **422 だけが配列**で、それ以外は文字列。配列の要素は `type`・`loc`・`msg` の 3 つだけで、送られた値は含めない

```json
{
  "detail": [
    { "type": "title_required", "loc": ["body", "title"], "msg": "タイトルを入力してください" }
  ]
}
```

`msg` が日本語になるのは、このアプリで定義した入力ルールだけ。必須項目の欠落（`Field required`）、型や選択肢の違い、想定外の項目、JSON や UUID の形式不正は、Pydantic の英語の文言になる。

### 5.1 401 と 503・500 の使い分け

**401 は、利用者のトークン自体に問題があるときだけ返す。** フロントエンドは 401 を受けるとログアウトするため（`lib/api.ts`）、サーバー側の都合で 401 を返すと、正しくログインしている利用者まで追い出してしまう。そのため次のようにする。

- 公開鍵を取得できず、トークンを検証できない → 503
- DB が権限エラーなどを返した → 500（401・403 にしない）

### 5.2 POST が失敗しても保存されている場合がある

API は、DB への保存の確定（commit）が成功してから 201 を返す。commit に失敗すれば 503 などを返し、201 にはならない。ただし、DB が保存を確定した直後に、その結果を受け取る前に接続が切れると、保存されていても 503 になる。重複登録を防ぐ仕組みはないため、そのまま再送すると同じ内容が 2 件できることがある。

## 6. 登録の処理の流れ

```
[フロントエンド] lib/validation.ts で入力チェック → POST /api/books
  ▼
① CORS（main.py）
② 認証（auth.py の get_current_user）
     JWKS で署名・exp・aud・sub を検証 → CurrentUser(id, access_token)
     失敗は 401（公開鍵を取得できなければ 503）
③ 入力チェック・整形（schemas.py の BookIn / SiteIn）
     失敗は 422
④ 保存（repository.py の create_item）
     user_id はトークンの sub、type はパスから設定
     db.py の user_session で reading_app_api として DB に接続し、
     authenticated ロールとユーザーID を設定してから insert
     接続できない・時間切れは 503、制約違反などは 500
  ▼
[Supabase PostgreSQL] RLS と CHECK 制約を確認して insert し、作成した行を返す
  ▼
⑤ ItemOut に変換し、commit が成功したら 201 を返す
  ▼
[フロントエンド] /books/{id} に移動し、GET /api/books/{id} で表示
```
