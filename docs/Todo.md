# 残りのタスク（本番公開まで）

手順の詳細は [Design.md](./Design.md) の 11 章を参照する。上から順に進める。

## 完了済み

- [x] フロントエンドの Cloudflare Workers デプロイ準備（#25）
- [x] バックエンドの Render デプロイ準備（#26）
- [x] Supabase のステージング用・本番用プロジェクトを作成
- [x] ステージングの接続設定テンプレートと手順を追加（#27）

## 1. Supabase：ステージング

- [ ] `backend/.env.staging.example` をコピーして `backend/.env.staging` を作り、接続情報を入れる
- [ ] `backend` で `uv run --env-file .env.staging alembic upgrade head` を実行する
- [ ] SQL Editor で `alter role reading_app_api password '...'` を実行し、同じ値を `.env.staging` の `DATABASE_URL` に入れる
- [ ] `uv run python scripts/check_db.py .env.staging` で2つの接続がどちらも OK になる
- [ ] ユーザーを作成する（Auto Confirm User にチェック）
- [ ] サインアップを無効にする
- [ ] JWT の非対称鍵（Signing Keys）が有効なことを確認する

## 2. Supabase：本番

ステージングで問題がないことを確認してから行う。

- [ ] `backend/.env.production.example` をコピーして `backend/.env.production` を作り、接続情報を入れる
- [ ] `backend` で `uv run --env-file .env.production alembic upgrade head` を実行する
- [ ] SQL Editor で `reading_app_api` のパスワードを設定し、`.env.production` の `DATABASE_URL` に入れる
- [ ] `uv run python scripts/check_db.py .env.production` で2つの接続がどちらも OK になる
- [ ] ユーザーを作成する（Auto Confirm User にチェック）
- [ ] サインアップを無効にする
- [ ] JWT の非対称鍵（Signing Keys）が有効なことを確認する

## 3. Render（バックエンド）

- [ ] Web Service を作成し、GitHub リポジトリを連携する（設定値は Design.md 11.2）
- [ ] 環境変数を設定する（本番の値）
  - `DATABASE_URL`
  - `SUPABASE_URL`
  - `CORS_ORIGINS`（`https://reading-app.<サブドメイン>.workers.dev`）
  - `PYTHON_VERSION=3.12.12`
- [ ] `https://<Render の URL>/api/health` が `{"status":"ok"}` を返す

## 4. Cloudflare Workers（フロントエンド）

- [ ] Workers Builds で GitHub リポジトリを連携する
  - プロジェクト名：`reading-app`
  - ルートディレクトリ：`frontend`
  - ビルドコマンド：`npm run build`
  - デプロイコマンド：`npx wrangler deploy`
  - プロダクションブランチ：`main`
- [ ] **ビルド変数**を設定する（実行時の変数では反映されない）
  - `VITE_SUPABASE_URL`
  - `VITE_SUPABASE_PUBLISHABLE_KEY`
  - `VITE_API_BASE_URL`（Render の URL。末尾の `/` は付けない）
- [ ] 初回のデプロイが成功する

## 5. つなぎ込み

- [ ] Render の `CORS_ORIGINS` が実際の Workers の URL と一致している
- [ ] 必要に応じて、本番 Supabase の Site URL を Workers の URL にする

## 6. 本番の動作確認

- [ ] ログインとログアウトができる
- [ ] 一覧・詳細・登録・編集・削除ができる
- [ ] 詳細ページを直接開いても、再読み込みしても表示される
- [ ] 外部リンクが新しいタブで開く
- [ ] 未ログインで API を呼ぶと 401 が返る
- [ ] ブラウザのコンソールに CORS や環境変数のエラーが出ない
- [ ] `main` への push で自動デプロイされる

## 7. 後片付け

- [ ] Design.md の URL を実際の値に更新する
