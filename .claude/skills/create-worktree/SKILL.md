---
name: create-worktree
description: このリポジトリでworktreeを作成し、.envファイルが必ずコピーされた状態にする。worktreeを作る・新しい機能や修正の作業を始める・既存のworktreeに.envがないときに使う。
---

# worktreeの作成

1. worktreeを作る。EnterWorktreeを使う。使えない場合は `git worktree add -b <branch> .claude/worktrees/<name> origin/main`。
   ブランチ名はCLAUDE.mdの規則（`feature/` `fix/` `refactor/`）に合わせる。EnterWorktreeで作った場合は `git branch -m <branch>` で変える。
2. worktreeの中で次を実行する（コピー済みなら何もしない）。

   ```bash
   sh .claude/skills/create-worktree/scripts/copy-env.sh
   ```

3. `find . -name .env -not -path '*/node_modules/*'` でファイルがあることを確認する。中身は読まない。
   メインのcheckoutにあるのにworktreeにない場合は、作業を進めずユーザーに伝える。

## コピー対象

リポジトリ直下の `.worktreeinclude` が唯一の一覧。対象を増やすときはここに追記する。

## 仕組み

`.githooks/post-checkout` も同じスクリプトを呼ぶので、`git worktree add` を直接実行してもコピーされる
（クローンごとに1回 `git config core.hooksPath .githooks` が必要）。
