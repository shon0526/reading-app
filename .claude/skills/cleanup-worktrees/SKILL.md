---
name: cleanup-worktrees
description: PRがマージ済みで不要になったgit worktreeを、dry-runで確認しユーザーの承認を得てから削除する。worktreeの掃除・整理・削除を頼まれたときに使う。
---

# 不要なworktreeの削除

## 手順

1. 必ず先にdry-runする（何も削除されない）。

   ```bash
   bash .claude/skills/cleanup-worktrees/scripts/cleanup-worktrees.sh
   ```

2. 結果をユーザーに示す。
   - `TARGET`（削除候補）は全件。「ignore 対象も消えます」のファイル名は省略しない。
   - `SKIP` と `ERROR` は全件を理由つきで示す。
3. 削除してよいかを尋ねて、返事を待つ。ブランチも消す（`--delete-branch`）かどうかも確認する。
   最初の依頼が「削除して」でも、候補を見せる前の依頼は承認にならない。
4. 承認されたら、直前にもう一度dry-runする。候補が承認時から増えるか変わっていたら、手順2に戻る。
5. 同じ引数に `--apply` を付けて実行し、`REMOVED` / `SKIP` / `ERROR` を報告する。

## やってはいけないこと

スキップされたworktreeを、削除できる状態に変えない。次のことはしない。

- `git worktree remove --force`、`rm -rf`、`git worktree unlock`
- セッションやプロセスを終了させる
- ディレクトリの権限を変える、シンボリックリンクを置き換える
- 未コミット・未追跡のファイルを、commit・stash・削除・移動する
- PRを作成・マージ・クローズする、ブランチを巻き戻す

`SKIP` は結果として伝えるだけにする。どうするかはユーザーが決める。
`ERROR` は確認や削除に失敗したという意味で、削除してよいという意味ではない。原因を報告する。
`git worktree remove` に失敗した場合は、部分的に削除され登録が外れた可能性がある。
残ったファイルと `git worktree list` の状態を確認して伝え、自分で後始末はしない。

## オプション

`cleanup-worktrees.sh [--repo PATH] [--apply] [--delete-branch]`

## 削除候補になる条件（すべて満たすもの）

- メインのworktreeではなく、ロックされておらず、detached HEADでもない
- 未コミット・未追跡のファイルがない（サブモジュール内を含む）
- ブランチにオープンなPRがなく、マージ済みPRがあり、HEADがそのPRのheadと同じか祖先
- Claude Codeのセッションも、実行中のプロセスも、その中をcwdにしていない

次のものも、安全のためスキップする。
assume-unchanged / skip-worktreeのファイルがある（sparse checkoutを含む）、
初期化済みサブモジュール・入れ子のリポジトリ・別のworktreeが中にある、
worktreeのパスがシンボリックリンク、削除できないディレクトリ（書き込み権限がないなど）がある。

状態はworktreeごとに読み直し、`git worktree remove` の前にロック・detached HEAD・HEAD・ブランチ・
未コミットの変更を再確認する。判定中に変わったworktreeは `SKIP` になる。

## 検出できないもの

dry-runの結果を示すときに、該当しそうならユーザーに伝える。

- cwdがworktreeの外にあるまま、中のファイルを開いているエディタやセッション（`--add-dir` を含む）
- 他のユーザーが所有するプロセス
- IDE拡張で待機中のセッション（実機で未確認）
- コンテナやリモートで動くセッション

## テスト

```bash
bash .claude/skills/cleanup-worktrees/tests/test.sh
```
