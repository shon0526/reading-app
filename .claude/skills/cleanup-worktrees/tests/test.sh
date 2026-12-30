#!/usr/bin/env bash
# cleanup-worktrees.sh のテスト。一時ディレクトリのリポジトリだけを使い、gh と claude はスタブにする。
# 使い方: bash .claude/skills/cleanup-worktrees/tests/test.sh
set -uo pipefail

export LC_ALL=C
unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE CDPATH
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.invalid
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.invalid

script="$(cd "$(dirname "$0")/../scripts" && pwd -P)/cleanup-worktrees.sh"
root=$(mktemp -d "${TMPDIR:-/tmp}/cleanup-worktrees-test.XXXXXX") || exit 1
root=$(cd "${root}" && pwd -P) || exit 1
sleeper=""
finish() {
  if [ -n "${sleeper}" ]; then
    kill "${sleeper}" 2>/dev/null
    wait "${sleeper}" 2>/dev/null
  fi
  # テストで書き込み権限を外したディレクトリが残っていても消せるようにする
  find "${root}" -type d ! -perm -u+w -exec chmod u+w {} +
  find "${root}" -depth -delete
}
trap finish EXIT

failures=0
pass() { echo "ok   - $1"; }
ng() {
  echo "NG   - $1"
  failures=$((failures + 1))
}
check() { # 説明 コマンド...
  local label=$1
  shift
  if "$@"; then pass "${label}"; else ng "${label}"; fi
}
must() {
  "$@" >/dev/null 2>&1 || { echo "準備に失敗: $*" >&2; exit 1; }
}

# ---- スタブ --------------------------------------------------------------------

export STUB="${root}/stub"
mkdir -p "${root}/bin" "${STUB}/pr"

cat >"${root}/bin/gh" <<'EOF'
#!/usr/bin/env bash
[ ! -e "$STUB/gh-fail" ] || exit 1
if [ -e "$STUB/gh-garbage" ]; then echo 'not json'; exit 0; fi
head=""
while [ $# -gt 0 ]; do
  [ "$1" != --head ] || head=$2
  shift
done
file="$STUB/pr/${head//\//_}"
if [ -e "$file" ]; then cat "$file"; else echo '[]'; fi
EOF

cat >"${root}/bin/claude" <<'EOF'
#!/usr/bin/env bash
[ ! -e "$STUB/claude-fail" ] || exit 1
[ ! -e "$STUB/claude-hook" ] || bash "$STUB/claude-hook" >/dev/null 2>&1
cat "$STUB/agents.json"
EOF
chmod +x "${root}/bin/gh" "${root}/bin/claude"
real_git=$(command -v git) || exit 1
export PATH="${root}/bin:${PATH}"
echo '[]' >"${STUB}/agents.json"

# ---- リポジトリ ----------------------------------------------------------------

repo="${root}/リポジトリ main"
wts="${root}/work trees 作業"

new_repo() {
  must git init -q -b main "${repo}"
  printf '.env\nnode_modules/\n' >"${repo}/.gitignore"
  echo base >"${repo}/file.txt"
  must git -C "${repo}" add .
  must git -C "${repo}" commit -qm base
}

# add_wt 名前: ブランチ feature/名前(空白は - に置換)の worktree を作り、1コミット積む
branch_of() { echo "feature/${1// /-}"; }
add_wt() {
  must git -C "${repo}" worktree add -q -b "$(branch_of "$1")" "${wts}/$1"
  echo "$1" >"${wts}/$1/$1.txt"
  must git -C "${wts}/$1" add .
  must git -C "${wts}/$1" commit -qm "$1"
}

head_of() { git -C "${wts}/$1" rev-parse HEAD; }

# set_pr ブランチ 状態 oid [番号] [fork]
set_pr() {
  printf '[{"number":%s,"state":"%s","headRefOid":"%s","isCrossRepository":%s}]\n' \
    "${4:-1}" "$2" "$3" "${5:-false}" >"${STUB}/pr/${1//\//_}"
}

merged_wt() {
  add_wt "$1"
  set_pr "$(branch_of "$1")" MERGED "$(head_of "$1")"
}

out=""
rc=0
run() {
  out=$(bash "${script}" --repo "${repo}" "$@" 2>&1)
  rc=$?
}

# 状態 名前 理由の一部
expect() {
  local line
  line=$(printf '%s\n' "${out}" | grep -F "/$2 — ")
  if [[ ${line} == "$1 "*"$3"* ]]; then
    pass "$2: $1 $3"
  else
    ng "$2: 期待 [$1 $3] 実際 [${line}]"
  fi
}
summary_has() { [[ ${out} == *"$1"* ]]; }
exists() { [ -d "${wts}/$1" ]; }
gone() { [ ! -e "${wts}/$1" ]; }
has_branch() { git -C "${repo}" show-ref --verify -q "refs/heads/$1"; }
no_branch() { ! has_branch "$1"; }

# ---- 判定と削除 ----------------------------------------------------------------

new_repo

merged_wt "削除できる wt"
printf 'X=1\n' >"${wts}/削除できる wt/.env"
mkdir -p "${wts}/削除できる wt/node_modules/pkg"
echo 1 >"${wts}/削除できる wt/node_modules/pkg/index.js"
mkdir -p "${wts}/削除できる wt/node_modules/pkg/node_modules/dep/__pycache__"
echo 1 >"${wts}/削除できる wt/node_modules/pkg/node_modules/dep/__pycache__/a.pyc"
echo 1 >"${wts}/削除できる wt/node_modules/z.js"

# HEAD が PR の head の祖先
add_wt behind
echo more >>"${wts}/behind/behind.txt"
must git -C "${wts}/behind" commit -qam more
set_pr feature/behind MERGED "$(head_of behind)"
must git -C "${wts}/behind" reset -q --hard HEAD~1

merged_wt dirty
echo change >>"${wts}/dirty/file.txt"
merged_wt untracked
echo new >"${wts}/untracked/new.txt"
merged_wt hidden-untracked
echo new >"${wts}/hidden-untracked/new.txt"
merged_wt assumed
must git -C "${wts}/assumed" update-index --assume-unchanged file.txt
echo change >>"${wts}/assumed/file.txt"

add_wt no-pr
add_wt open-pr
set_pr feature/open-pr OPEN "$(head_of open-pr)" 7
add_wt fork-merged
set_pr feature/fork-merged MERGED "$(head_of fork-merged)" 8 true
merged_wt other-name
must git -C "${repo}" config branch.feature/other-name.remote origin
must git -C "${repo}" config branch.feature/other-name.merge refs/heads/pushed-name
set_pr pushed-name OPEN "$(head_of other-name)" 9

merged_wt extra-commit
echo after >>"${wts}/extra-commit/extra-commit.txt"
must git -C "${wts}/extra-commit" commit -qam after
add_wt missing-oid
set_pr feature/missing-oid MERGED 0123456789012345678901234567890123456789

merged_wt locked
must git -C "${repo}" worktree lock --reason "作業中" "${wts}/locked"
merged_wt detached
must git -C "${wts}/detached" checkout -q --detach

merged_wt in-session
merged_wt "symlink session"
merged_wt in-process
mkdir "${wts}/in-process/サブ dir"
merged_wt session
must git -C "${repo}" worktree add -q -b feature/session-2 "${wts}/session-2"
set_pr feature/session-2 MERGED "$(head_of session-2)"

merged_wt nested-repo
must git init -q "${wts}/nested-repo/node_modules/inner"
merged_wt parent
must git -C "${repo}" worktree add -q -b feature/child "${wts}/parent/node_modules/child"
merged_wt submodule
must git -C "${wts}/submodule" -c protocol.file.allow=always submodule add -q "${repo}" sub
must git -C "${wts}/submodule" commit -qm submodule
set_pr feature/submodule MERGED "$(head_of submodule)"

# 未追跡ファイルを隠す設定があっても検出できること
must git -C "${repo}" config status.showUntrackedFiles no

# session-2 のセッションが session(前方一致の別名)に影響しないこと、
# 存在しない cwd が無視されること、シンボリックリンク経由の cwd が解決されること
ln -s "${wts}/symlink session" "${root}/link"
jq -n --arg a "${wts}/in-session" --arg b "${root}/link/not yet" \
  --arg c "${wts}/session-2" --arg d "${root}/gone/dir" \
  '[{cwd:$a},{cwd:$b},{cwd:$c},{cwd:$d}]' >"${STUB}/agents.json"

(cd "${wts}/in-process/サブ dir" && exec sleep 300) &
sleeper=$!
sleep 1

echo "# dry-run"
run
check "終了コードは 0" test "${rc}" -eq 0
expect SKIP "リポジトリ main" "メインの worktree"
expect TARGET "削除できる wt" "ignore 対象も消えます: .env, node_modules/"
check "入れ子の依存ディレクトリはまとめる" summary_has $'.env, node_modules/\n'
expect TARGET behind "マージ済み"
expect SKIP dirty "未コミット"
expect SKIP untracked "未追跡"
expect SKIP hidden-untracked "未追跡"
expect SKIP assumed "assume-unchanged"
expect SKIP no-pr "マージ済みの PR がありません"
expect SKIP open-pr "オープンな PR があります: #7"
expect SKIP fork-merged "マージ済みの PR がありません"
expect SKIP other-name "オープンな PR があります: #9"
expect SKIP extra-commit "マージ後の追加コミット"
expect SKIP missing-oid "ローカルにない"
expect SKIP locked "ロックされています: 作業中"
expect SKIP detached "detached HEAD"
expect SKIP in-session "セッション"
expect SKIP "symlink session" "セッション"
expect SKIP in-process "プロセス"
expect TARGET session "マージ済み"
expect SKIP session-2 "セッション"
expect SKIP nested-repo "入れ子の Git リポジトリ"
expect SKIP parent "中に別の worktree"
expect SKIP submodule "サブモジュール"
check "dry-run の件数" summary_has "TARGET=3 REMOVED=0"
check "dry-run では消えない" exists "削除できる wt"

echo "# 確認コマンドの失敗"
for failure in claude-fail gh-fail gh-garbage; do
  : >"${STUB}/${failure}"
  run --apply --delete-branch
  check "${failure}: 終了コードは 1" test "${rc}" -eq 1
  check "${failure}: 何も削除しない" summary_has "REMOVED=0"
  check "${failure}: worktree が残る" exists "削除できる wt"
  rm "${STUB}/${failure}"
done

cp "${STUB}/agents.json" "${root}/agents.good"
for bad in '' '{}' '[{}]' '[{"cwd":null}]' '[{"cwd":"relative"}]' '[] []' 'oops'; do
  printf '%s' "${bad}" >"${STUB}/agents.json"
  run --apply
  check "claude の出力 [${bad}]: 何も削除しない" summary_has "REMOVED=0 "
  check "claude の出力 [${bad}]: ERROR になる" test "${rc}" -eq 1
done
cp "${root}/agents.good" "${STUB}/agents.json"

if [ ! -e /proc/self/cwd ]; then
  printf '#!/bin/sh\nexit 1\n' >"${root}/bin/lsof"
  chmod +x "${root}/bin/lsof"
  run --apply
  check "lsof の失敗: 何も削除しない" summary_has "REMOVED=0 "
  printf '#!/bin/sh\nexit 0\n' >"${root}/bin/lsof"
  run --apply
  check "lsof の出力が空: 何も削除しない" summary_has "REMOVED=0 "
  rm "${root}/bin/lsof"
fi

echo "# --apply(ブランチは残す)"
run --apply
check "終了コードは 0" test "${rc}" -eq 0
expect REMOVED "削除できる wt" "マージ済み"
expect REMOVED behind "マージ済み"
expect REMOVED session "マージ済み"
check "削除の件数" summary_has "TARGET=0 REMOVED=3"
check "削除できる wt が消えた" gone "削除できる wt"
check "ブランチは残る" has_branch "feature/削除できる-wt"
for name in dirty untracked hidden-untracked assumed no-pr open-pr fork-merged other-name \
  extra-commit missing-oid locked detached in-session "symlink session" in-process session-2 \
  nested-repo parent submodule; do
  check "${name} は残る" exists "${name}"
done

echo "# --delete-branch"
merged_wt with-branch
run --apply --delete-branch
expect REMOVED with-branch "ブランチも削除しました"
check "ブランチが消えた" no_branch feature/with-branch

merged_wt moved
# --apply の途中(削除より前)で HEAD が進んだ場合
cat >"${STUB}/claude-hook" <<EOF
git -C "${wts}/moved" commit -q --allow-empty -m late
EOF
run --apply --delete-branch
expect SKIP moved ""
check "HEAD が動いた worktree は残る" exists moved
check "HEAD が動いたブランチは残る" has_branch feature/moved
rm "${STUB}/claude-hook"

# 最後の再確認の後(削除の実行中)に HEAD が進んでも、ブランチは消さない
merged_wt moved-late
cat >"${root}/bin/git" <<EOF
#!/usr/bin/env bash
if [[ " \$* " == *" worktree remove "* ]]; then
  "${real_git}" -C "${wts}/moved-late" commit -q --allow-empty -m late
fi
exec "${real_git}" "\$@"
EOF
chmod +x "${root}/bin/git"
run --apply --delete-branch
rm "${root}/bin/git"
hash -r
expect ERROR moved-late "ブランチ feature/moved-late は削除していません"
check "削除中に HEAD が動いたブランチは残る" has_branch feature/moved-late

# ---- 判定中や削除の直前の状態変化 ----------------------------------------------

# 1回だけ実行される claude スタブのフックを置く
# shellcheck disable=SC2016  # $STUB はフックの実行時に展開する
set_hook() { printf 'rm "$STUB/claude-hook"\n%s\n' "$1" >"${STUB}/claude-hook"; }
# 変化の種類ごとに、worktree $2 へ加える操作を出力する
change_of() {
  local q="git -C \"${wts}/$2\""
  case $1 in
    detach) echo "${q} checkout -q --detach && ${q} commit -q --allow-empty -m late" ;;
    commit) echo "${q} commit -q --allow-empty -m late" ;;
    switch) echo "${q} checkout -q -b feature/switched-$2" ;;
    lock) echo "git -C \"${repo}\" worktree lock \"${wts}/$2\"" ;;
    edit) echo "echo late >\"${wts}/$2/late.txt\"" ;;
  esac
}
fresh_repo() {
  repo="${root}/$1/repo main"
  wts="${root}/$1/work trees"
  mkdir -p "${root}/$1"
  rm -f "${STUB}/pr"/*
  echo '[]' >"${STUB}/agents.json"
  new_repo
}

# a の判定中に、後で判定する b の状態が変わる
for change in detach:"detached HEAD" commit:"マージ後の追加コミット" \
  switch:"マージ済みの PR がありません" lock:"ロックされています"; do
  kind=${change%%:*}
  fresh_repo "other-${kind}"
  merged_wt a
  merged_wt b
  set_hook "$(change_of "${kind}" b)"
  run --apply --delete-branch
  expect REMOVED a "マージ済み"
  expect SKIP b "${change#*:}"
  check "他の worktree の ${kind}: b は残る" exists b
done

# 判定中の worktree 自身の状態が変わる
for change in detach:"detached HEAD" commit:"HEAD が変わりました" \
  switch:"ブランチが切り替わりました" lock:"ロックされました" edit:"未コミット"; do
  kind=${change%%:*}
  fresh_repo "self-${kind}"
  merged_wt a
  set_hook "$(change_of "${kind}" a)"
  run --apply --delete-branch
  expect SKIP a "${change#*:}"
  check "自身の ${kind}: worktree が残る" exists a
  check "自身の ${kind}: ブランチが残る" has_branch feature/a
done

# ---- 削除が途中で失敗する条件 --------------------------------------------------

registered() { git -C "${repo}" worktree list --porcelain | grep -qxF "worktree ${wts}/$1"; }

fresh_repo readonly
merged_wt a
mkdir -p "${wts}/a/node_modules/x"
echo 1 >"${wts}/a/node_modules/x/index.js"
must chmod 555 "${wts}/a/node_modules/x"
if [ -w "${wts}/a/node_modules/x" ]; then
  echo "skip - 権限を無視できるユーザーのため、書き込み不可のテストは省略"
else
  run
  expect SKIP a "削除できないディレクトリがあります"
  run --apply
  expect SKIP a "削除できないディレクトリがあります"
  check "書き込み不可: ファイルが残る" test -f "${wts}/a/a.txt"
  check "書き込み不可: 登録が残る" registered a
  must chmod 755 "${wts}/a/node_modules/x"

  # 判定の後で削除できなくなった場合
  set_hook "chmod 555 \"${wts}/a/node_modules/x\""
  run --apply
  expect ERROR a "部分的に削除され、登録が外れた可能性があります"
  [ ! -d "${wts}/a/node_modules/x" ] || must chmod 755 "${wts}/a/node_modules/x"
fi

fresh_repo symlink
merged_wt a
must mv "${wts}/a" "${root}/symlink/moved"
must ln -s "${root}/symlink/moved" "${wts}/a"
run
expect SKIP a "シンボリックリンク"
run --apply
expect SKIP a "シンボリックリンク"
check "シンボリックリンク: ファイルが残る" test -f "${root}/symlink/moved/a.txt"
check "シンボリックリンク: 登録が残る" registered a

echo "# 引数"
run --unknown
check "不明な引数は終了コード 2" test "${rc}" -eq 2
out=$(bash "${script}" --repo "${root}/nowhere" --apply 2>&1)
check "リポジトリでなければ終了コード 2" test $? -eq 2

echo
if [ "${failures}" -eq 0 ]; then
  echo "すべて成功"
else
  echo "失敗: ${failures} 件"
  exit 1
fi
