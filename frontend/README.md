# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend enabling type-aware lint rules by installing `oxlint-tsgolint` and editing `.oxlintrc.json`:

```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "options": {
    "typeAware": true
  },
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```

See the [Oxlint rules documentation](https://oxc.rs/docs/guide/usage/linter/rules) for the full list of rules and categories.

## Cloudflare Workers へのデプロイ

Workers の静的アセット配信で `dist/` を配信する（詳細は `docs/Design.md` の 11.1）。設定は `wrangler.jsonc` にあり、SPA のため未知のパスにも `index.html` を返す。

ダッシュボードで Workers Builds を GitHub リポジトリに連携し、次のように設定する。main への push で自動デプロイされる。

| 設定 | 値 |
| --- | --- |
| ルートディレクトリ | `frontend` |
| ビルドコマンド | `npm run build` |
| デプロイコマンド | `npx wrangler deploy` |
| 本番ブランチ | `main` |

`VITE_SUPABASE_URL` / `VITE_SUPABASE_PUBLISHABLE_KEY` / `VITE_API_BASE_URL` は **ビルド変数**（Build variables）に設定する。`VITE_*` はビルド時にコードへ埋め込まれるため、Worker の実行時変数（Variables and Secrets）に入れても反映されない。`VITE_API_BASE_URL` には Render のバックエンド URL を入れる。

Node のバージョンは `.node-version` で指定しており、Workers Builds と CI の両方がこれを使う。

ローカルで本番相当の配信を確認するには：

```sh
npm run build
npx wrangler dev
```
