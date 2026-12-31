#!/usr/bin/env bash
set -uo pipefail

export LC_ALL=C
unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE CDPATH
export GIT_NO_REPLACE_OBJECTS=1

PR_LIMIT=100

usage() {
  echo "usage: cleanup-worktrees.sh [--repo PATH] [--apply] [--delete-branch]" >&2
}

die() {
  echo "ERROR: $*" >&2
  exit 2
}

repo=.
apply=0
delete_branch=0
while [ $# -gt 0 ]; do
  case $1 in
    --repo)
      [ $# -ge 2 ] || { usage; exit 2; }
      repo=$2
      shift 2
      ;;
    --apply) apply=1; shift ;;
    --delete-branch) delete_branch=1; shift ;;
    -h | --help) usage; exit 0 ;;
    *) usage; exit 2 ;;
  esac
done

for cmd in git gh jq claude mktemp find grep; do
  command -v "${cmd}" >/dev/null 2>&1 || die "${cmd} が見つかりません"
done
if [ ! -e /proc/self/cwd ]; then
  command -v lsof >/dev/null 2>&1 || die "lsof が見つかりません"
fi

version=$(git version) || die "git version を実行できません"
[[ ${version} =~ ([0-9]+)\.([0-9]+) ]] || die "git のバージョンを解析できません: ${version}"
if ((BASH_REMATCH[1] < 2 || (BASH_REMATCH[1] == 2 && BASH_REMATCH[2] < 36))); then
  die "git 2.36 以上が必要です: ${version}"
fi

tmp=$(mktemp -d "${TMPDIR:-/tmp}/cleanup-worktrees.XXXXXX") || die "一時ディレクトリを作れません"
cleanup() {
  rm -f "${tmp}"/*
  rmdir "${tmp}"
}
trap cleanup EXIT

read_worktrees() {
  local field
  paths=()
  heads=()
  branches=()
  flags=()
  lock_reasons=()
  git -C "${main}" worktree list --porcelain -z >"${tmp}/worktrees" 2>/dev/null || return 1
  n=-1
  while IFS= read -r -d '' field; do
    case ${field} in
      "worktree "*)
        n=$((n + 1))
        paths[n]=${field#worktree }
        heads[n]=""
        branches[n]=""
        flags[n]=""
        lock_reasons[n]=""
        ;;
      "HEAD "*) heads[n]=${field#HEAD } ;;
      "branch refs/heads/"*) branches[n]=${field#branch refs/heads/} ;;
      bare) flags[n]="${flags[n]} bare" ;;
      detached) flags[n]="${flags[n]} detached" ;;
      locked) flags[n]="${flags[n]} locked" ;;
      "locked "*)
        flags[n]="${flags[n]} locked"
        lock_reasons[n]=${field#locked }
        ;;
    esac
  done <"${tmp}/worktrees"
  [ "${n}" -ge 0 ] || return 1
  flags[0]="${flags[0]} main"
}

find_worktree() {
  local k
  read_worktrees || return 2
  for ((k = 0; k <= n; k++)); do
    if [ "${paths[k]}" = "$1" ]; then
      WT_INDEX=${k}
      return 0
    fi
  done
  return 1
}

main=${repo}
read_worktrees || die "worktree の一覧を取得できません: ${repo}"
main=${paths[0]}
all_paths=("${paths[@]}")

resolve() {
  local p=$1 rest="" real
  [[ ${p} == /* ]] || return 1
  while [ ! -d "${p}" ]; do
    rest="/${p##*/}${rest}"
    p=${p%/*}
    [ -n "${p}" ] || p=/
  done
  real=$(cd -P -- "${p}" 2>/dev/null && pwd -P) || real=${p}
  [ "${real}" != / ] || real=""
  RESOLVED="${real}${rest}"
  [ -n "${RESOLVED}" ] || RESOLVED=/
}

is_inside() {
  local d
  resolve "$1" || return 2
  [[ ${RESOLVED} == "$3" || ${RESOLVED} == "$3"/* ]] && return 0
  d=${RESOLVED}
  while [ -n "${d}" ]; do
    [ "${d}" -ef "$2" ] && return 0
    d=${d%/*}
  done
  return 1
}

list_session_cwds() {
  claude agents --json >"${tmp}/agents.json" 2>/dev/null </dev/null || return 1
  jq -es 'length == 1 and (.[0] | type == "array" and all(.[];
      type == "object" and (.cwd | type == "string" and startswith("/"))))' \
    "${tmp}/agents.json" >/dev/null 2>&1 || return 1
  jq -j '.[] | .cwd + "\u0000"' "${tmp}/agents.json" >"${tmp}/sessions" 2>/dev/null || return 1
}

list_process_cwds() {
  local d pid cwd stat field saw_self=0
  : >"${tmp}/processes" || return 1
  if [ -e /proc/self/cwd ]; then
    for d in /proc/[0-9]*; do
      pid=${d#/proc/}
      if cwd=$(readlink "${d}/cwd" 2>/dev/null); then
        printf '%s\0' "${cwd}" >>"${tmp}/processes" || return 1
        [ "${pid}" != "$$" ] || saw_self=1
      elif [ -O "${d}" ]; then
        stat=""
        { read -r stat <"${d}/stat"; } 2>/dev/null
        [[ -z ${stat} || ${stat##*) } == [ZX]* ]] || return 1
      fi
    done
  else
    lsof -w -n -P -d cwd -F0pn >"${tmp}/lsof" 2>/dev/null </dev/null || return 1
    while IFS= read -r -d '' field; do
      field=${field#$'\n'}
      case ${field} in
        "p$$") saw_self=1 ;;
        n/*) printf '%b\0' "${field#n}" >>"${tmp}/processes" || return 1 ;;
      esac
    done <"${tmp}/lsof"
  fi
  [ "${saw_self}" -eq 1 ]
}

find_inside() {
  local cwd rc
  while IFS= read -r -d '' cwd; do
    is_inside "${cwd}" "$2" "$3"
    rc=$?
    case ${rc} in
      0) FOUND=${cwd}; return 0 ;;
      1) ;;
      *) return 2 ;;
    esac
  done <"$1"
  return 1
}

skip() { verdict=SKIP; reason=$1; }
fail() { verdict=ERROR; reason=$1; }

check_pr() {
  local wt=$1 branch=$2 head=$3 upstream rc name names open merged count number oid
  names=("${branch}")
  upstream=$(git -C "${wt}" config --get "branch.${branch}.merge")
  rc=$?
  [ "${rc}" -le 1 ] || { fail "upstream の設定を読めません"; return 1; }
  upstream=${upstream#refs/heads/}
  if [ -n "${upstream}" ] && [ "${upstream}" != "${branch}" ]; then
    names[1]=${upstream}
  fi

  : >"${tmp}/merged"
  for name in "${names[@]}"; do
    (cd "${main}" && gh pr list --head "${name}" --state all --limit "${PR_LIMIT}" \
      --json number,state,headRefOid,isCrossRepository) >"${tmp}/pr.json" 2>/dev/null </dev/null ||
      { fail "gh pr list に失敗しました"; return 1; }
    jq -es 'length == 1 and (.[0] | type == "array" and all(.[];
        (.number | type == "number")
        and (.state == "OPEN" or .state == "CLOSED" or .state == "MERGED")
        and (.headRefOid | type == "string" and test("^[0-9a-f]{40,64}$"))
        and (.isCrossRepository | type == "boolean")))' \
      "${tmp}/pr.json" >/dev/null 2>&1 || { fail "gh の出力を解析できません"; return 1; }
    count=$(jq 'length' "${tmp}/pr.json") || { fail "gh の出力を解析できません"; return 1; }
    [ "${count}" -lt "${PR_LIMIT}" ] || { skip "PR が多すぎて全件を確認できません"; return 1; }
    open=$(jq -r '[.[] | select(.state == "OPEN") | "#\(.number)"] | join(" ")' "${tmp}/pr.json") ||
      { fail "gh の出力を解析できません"; return 1; }
    [ -z "${open}" ] || { skip "オープンな PR があります: ${open}"; return 1; }
    if [ "${name}" = "${branch}" ]; then
      jq -r '.[] | select(.state == "MERGED" and (.isCrossRepository | not))
        | "\(.number) \(.headRefOid)"' "${tmp}/pr.json" >"${tmp}/merged" ||
        { fail "gh の出力を解析できません"; return 1; }
    fi
  done

  merged=0
  local unknown=0
  while read -r number oid; do
    merged=1
    if [ "${head}" = "${oid}" ]; then
      MERGED_PR=${number}
      return 0
    fi
    git -C "${wt}" merge-base --is-ancestor "${head}" "${oid}" >/dev/null 2>&1
    rc=$?
    case ${rc} in
      0) MERGED_PR=${number}; return 0 ;;
      1) ;;
      *) unknown=1 ;;
    esac
  done <"${tmp}/merged"

  if [ "${merged}" -eq 0 ]; then
    skip "マージ済みの PR がありません"
  elif [ "${unknown}" -eq 1 ]; then
    skip "PR の head コミットがローカルにないため確認できません"
  else
    skip "マージ後の追加コミットがあります"
  fi
  return 1
}

list_ignored() {
  local f s dir prefix best previous=""
  IGNORED=""
  git -C "$1" ls-files -z --others --ignored --exclude-standard >"${tmp}/ignored" 2>/dev/null ||
    return 1
  while IFS= read -r -d '' f; do
    s=/${f}
    best=""
    for dir in node_modules .venv __pycache__ .pytest_cache; do
      [[ ${s} == *"/${dir}/"* ]] || continue
      prefix="${s%%"/${dir}/"*}/${dir}/"
      if [ -z "${best}" ] || [ ${#prefix} -lt ${#best} ]; then
        best=${prefix}
      fi
    done
    [ -z "${best}" ] || f=${best#/}
    [ "${f}" != "${previous}" ] || continue
    previous=${f}
    IGNORED="${IGNORED}${IGNORED:+, }${f}"
  done <"${tmp}/ignored"
}

check_clean() {
  local status rc
  status=$(git -C "$1" -c status.showUntrackedFiles=all status --porcelain \
    --untracked-files=all --ignore-submodules=none 2>/dev/null) ||
    { fail "git status に失敗しました"; return 1; }
  [ -z "${status}" ] || { skip "未コミットまたは未追跡のファイルがあります"; return 1; }

  git -C "$1" ls-files -v >"${tmp}/index" 2>/dev/null || { fail "git ls-files に失敗しました"; return 1; }
  grep -q '^[a-zS] ' "${tmp}/index"
  rc=$?
  case ${rc} in
    0) skip "assume-unchanged か skip-worktree のファイルがあり、変更を確認できません"; return 1 ;;
    1) return 0 ;;
    *) fail "index の確認に失敗しました"; return 1 ;;
  esac
}

check_removable() {
  local d parent=${1%/*} rc
  [ -w "${parent:-/}" ] || { skip "削除できないディレクトリがあります: ${parent:-/}"; return 1; }
  find "$1" -type d -print0 >"${tmp}/dirs" 2>/dev/null
  rc=$?
  while IFS= read -r -d '' d; do
    if [ ! -r "${d}" ] || [ ! -w "${d}" ] || [ ! -x "${d}" ]; then
      skip "削除できないディレクトリがあります: ${d}"
      return 1
    fi
  done <"${tmp}/dirs"
  [ "${rc}" -eq 0 ] || { fail "ディレクトリを確認できません"; return 1; }
}

recheck() {
  local rc i
  [ ! -L "$1" ] || { skip "判定中にシンボリックリンクに変わりました"; return 1; }
  check_clean "$1" || return 1
  find_worktree "$1"
  rc=$?
  case ${rc} in
    0) i=${WT_INDEX} ;;
    1) skip "判定中に worktree の登録がなくなりました"; return 1 ;;
    *) fail "worktree の一覧を読み直せません"; return 1 ;;
  esac
  case " ${flags[i]} " in
    *" locked "*) skip "判定中にロックされました${lock_reasons[i]:+: ${lock_reasons[i]}}"; return 1 ;;
    *" detached "*) skip "判定中に detached HEAD になりました"; return 1 ;;
  esac
  [ "${branches[i]}" = "$3" ] || { skip "判定中にブランチが切り替わりました"; return 1; }
  [ "${heads[i]}" = "$2" ] || { skip "判定中に HEAD が変わりました"; return 1; }
}

evaluate() {
  local wt=$1 i real gitdir rc j
  verdict=""
  reason=""

  find_worktree "${wt}"
  rc=$?
  case ${rc} in
    0) i=${WT_INDEX} ;;
    1) skip "worktree の登録がなくなりました"; return ;;
    *) fail "worktree の一覧を読み直せません"; return ;;
  esac
  target_head=${heads[i]}
  target_branch=${branches[i]}

  case " ${flags[i]} " in
    *" main "*) skip "メインの worktree です"; return ;;
    *" bare "*) skip "bare リポジトリです"; return ;;
    *" locked "*) skip "ロックされています${lock_reasons[i]:+: ${lock_reasons[i]}}"; return ;;
    *" detached "*) skip "detached HEAD です"; return ;;
  esac
  [ ! -L "${wt}" ] || { skip "パスがシンボリックリンクです"; return; }
  [ -d "${wt}" ] || { skip "ディレクトリがありません"; return; }
  if [ -z "${target_branch}" ] || [ -z "${target_head}" ]; then
    fail "ブランチか HEAD が分かりません"
    return
  fi
  real=$(cd -P -- "${wt}" && pwd -P) || { fail "パスを解決できません"; return; }

  check_clean "${wt}" || return

  for ((j = 0; j <= n; j++)); do
    [ "${j}" -ne "${i}" ] || continue
    is_inside "${paths[j]}" "${wt}" "${real}"
    rc=$?
    case ${rc} in
      0) skip "中に別の worktree があります: ${paths[j]}"; return ;;
      1) ;;
      *) fail "他の worktree の位置を確認できません"; return ;;
    esac
  done

  check_removable "${wt}" || return

  gitdir=$(git -C "${wt}" rev-parse --absolute-git-dir) || { fail "git ディレクトリが分かりません"; return; }
  find "${wt}" -mindepth 2 -name .git >"${tmp}/nested" 2>/dev/null ||
    { fail "入れ子のリポジトリを確認できません"; return; }
  if [ -d "${gitdir}/modules" ] || [ -s "${tmp}/nested" ]; then
    skip "初期化済みサブモジュールか入れ子の Git リポジトリがあります"
    return
  fi

  check_pr "${wt}" "${target_branch}" "${target_head}" || return
  list_ignored "${wt}" || { fail "ignore 対象ファイルを確認できません"; return; }

  list_session_cwds || { fail "claude agents --json を確認できません"; return; }
  find_inside "${tmp}/sessions" "${wt}" "${real}"
  rc=$?
  case ${rc} in
    0) skip "Claude Code のセッションが開いています: ${FOUND}"; return ;;
    1) ;;
    *) fail "セッションの cwd を判定できません"; return ;;
  esac
  list_process_cwds || { fail "プロセスの作業ディレクトリを確認できません"; return; }
  find_inside "${tmp}/processes" "${wt}" "${real}"
  rc=$?
  case ${rc} in
    0) skip "実行中のプロセスが使用しています: ${FOUND}"; return ;;
    1) ;;
    *) fail "プロセスの cwd を判定できません"; return ;;
  esac

  recheck "${wt}" "${target_head}" "${target_branch}" || return

  verdict=TARGET
  reason="PR #${MERGED_PR} マージ済み (${target_branch})"
  [ -z "${IGNORED}" ] || reason="${reason}。ignore 対象も消えます: ${IGNORED}"
}

remove_branch() {
  local field
  git -C "${main}" worktree list --porcelain -z >"${tmp}/after" || return 1
  while IFS= read -r -d '' field; do
    [ "${field}" != "branch refs/heads/$1" ] || return 1
  done <"${tmp}/after"
  git -C "${main}" update-ref -d "refs/heads/$1" "$2" 2>/dev/null || return 1
  git -C "${main}" config --remove-section "branch.$1" 2>/dev/null
  return 0
}

remove_target() {
  local output
  if ! output=$(git -C "${main}" -c status.showUntrackedFiles=all worktree remove -- "$1" 2>&1); then
    fail "git worktree remove に失敗しました。部分的に削除され、登録が外れた可能性があります。中身と git worktree list を確認してください: ${output}"
    return
  fi
  verdict=REMOVED
  [ "${delete_branch}" -eq 1 ] || return 0
  if remove_branch "${target_branch}" "${target_head}"; then
    reason="${reason}。ブランチも削除しました"
  else
    fail "worktree は削除しましたが、ブランチ ${target_branch} は削除していません"
  fi
}

targets=0
removed=0
skipped=0
errors=0
for path in "${all_paths[@]}"; do
  evaluate "${path}"
  if [ "${verdict}" = TARGET ] && [ "${apply}" -eq 1 ]; then
    remove_target "${path}"
  fi
  case ${verdict} in
    TARGET) targets=$((targets + 1)) ;;
    REMOVED) removed=$((removed + 1)) ;;
    SKIP) skipped=$((skipped + 1)) ;;
    *) verdict=ERROR; errors=$((errors + 1)) ;;
  esac
  line="${path} — ${reason}"
  printf '%-7s %s\n' "${verdict}" "${line//[[:cntrl:]]/?}"
done

printf '件数: TARGET=%d REMOVED=%d SKIP=%d ERROR=%d\n' \
  "${targets}" "${removed}" "${skipped}" "${errors}"
if [ "${apply}" -eq 0 ]; then
  echo "dry-run のため何も削除していません。削除するには --apply を付けてください。"
fi
[ "${errors}" -eq 0 ]
