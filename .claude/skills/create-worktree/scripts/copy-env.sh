#!/bin/sh
# メインのcheckoutから、.worktreeincludeに書かれたgitignore済みファイルを指定のworktreeへコピーする。
# 使い方: copy-env.sh [コピー先worktree]（省略時はカレントのworktree）
# 既にあるファイルは上書きしない。中身は表示しない。
set -eu
dest=$(git -C "${1:-.}" rev-parse --show-toplevel)
main=$(git -C "$dest" worktree list --porcelain | sed -n '1s/^worktree //p')
[ "$main" != "$dest" ] || exit 0
[ -f "$main/.worktreeinclude" ] || exit 0

cd "$main"
git ls-files --others --ignored --exclude-from=.worktreeinclude -- \
  . ':(exclude).claude/worktrees' ':(exclude,glob)**/node_modules/**' |
while IFS= read -r f; do
  # .worktreeincludeに書かれていても、gitignoreされていないファイルはコピーしない
  git check-ignore -q "$f" || continue
  [ ! -e "$dest/$f" ] || continue
  mkdir -p "$(dirname "$dest/$f")"
  cp -p "$f" "$dest/$f"
  echo "copied: $f"
done
