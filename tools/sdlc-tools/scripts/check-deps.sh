#!/usr/bin/env bash
# The deps gate: checks the command-line tools the SDLC skills run, before
# any of them is needed. Bash builtins only, apart from the tools it checks,
# so it runs on macOS's bash 3.2 and on a host without coreutils on PATH.

usage() {
  local text
  IFS= read -r -d '' text <<'EOF'
Usage:
  bash <dir>/scripts/check-deps.sh [--github]

Check the command-line tools the SDLC skills run: uv, at or above the floor
in this package's pyproject.toml (`required-version`), Python 3.12 or later
as `uv python find` sees it, and git. With --github, also gh, signed in.

Arguments:
  --github  The run uses GitHub, for the ticket or the pull request: check gh
            and `gh auth status`.

Output:
  Every tool present: one line, `ok: <the tools checked>`.
  Otherwise one line per missing tool, `<tool>: <problem>. <how to fix>`,
  and no ok line. Python is checked only when uv is present.

Exit codes:
  0  Every tool is present.
  1  A tool is missing, too old, or (gh) signed out.
  2  Wrong call: an unknown argument. `error:` and `hint:` lines on stderr.

Example:
  bash "$T/scripts/check-deps.sh" --github
  $T is the tools/sdlc-tools directory beside the calling skill's SKILL.md.
EOF
  printf '%s' "$text"
}

github=0
for arg in "$@"; do
  case "$arg" in
    --github) github=1 ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      printf 'error: unknown argument: %s\n' "$arg" >&2
      printf 'hint: the only argument is --github; run with --help for usage\n' >&2
      exit 2
      ;;
  esac
done

here=${BASH_SOURCE[0]%/*}
[ "$here" = "${BASH_SOURCE[0]}" ] && here=.
pyproject="$here/../pyproject.toml"

floor=
floor_re='^required-version[[:space:]]*=[[:space:]]*">=([0-9.]+)"'
while IFS= read -r line || [ -n "$line" ]; do
  if [[ $line =~ $floor_re ]]; then
    floor=${BASH_REMATCH[1]}
    break
  fi
done <"$pyproject"
if [ -z "$floor" ]; then
  printf '%s has no required-version line\n' "$pyproject" >&2
  exit 1
fi

# version_ge A B: A >= B, comparing dot-separated numbers field by field.
version_ge() {
  local a=$1 b=$2 x y
  while [ -n "$a" ] || [ -n "$b" ]; do
    x=${a%%.*}
    y=${b%%.*}
    x=$((10#${x:-0}))
    y=$((10#${y:-0}))
    [ "$x" -gt "$y" ] && return 0
    [ "$x" -lt "$y" ] && return 1
    [ "$a" = "${a#*.}" ] && a= || a=${a#*.}
    [ "$b" = "${b#*.}" ] && b= || b=${b#*.}
  done
  return 0
}

install_uv=https://docs.astral.sh/uv/getting-started/installation/
problems=0
found=

problem() {
  printf '%s\n' "$1"
  problems=$((problems + 1))
}

if ! command -v uv >/dev/null 2>&1; then
  problem "uv: missing. Install uv $floor or later: $install_uv"
else
  uv_version=$(uv --version 2>/dev/null)
  uv_version=${uv_version#uv }
  uv_version=${uv_version%% *}
  version_re='^[0-9]+(\.[0-9]+)*$'
  if [[ ! $uv_version =~ $version_re ]]; then
    problem "uv: cannot read its version from \`uv --version\`. Reinstall it: $install_uv"
  elif ! version_ge "$uv_version" "$floor"; then
    problem "uv: $uv_version is older than $floor. Upgrade it: $install_uv"
  else
    found="uv $uv_version"
    if uv python find '>=3.12' >/dev/null 2>&1; then
      found="$found, Python >=3.12"
    else
      problem "python: no Python 3.12 or later. Install one: uv python install 3.12"
    fi
  fi
fi

if command -v git >/dev/null 2>&1; then
  found="${found:+$found, }git"
else
  problem "git: missing. Install it: https://git-scm.com/downloads"
fi

if [ "$github" = 1 ]; then
  if ! command -v gh >/dev/null 2>&1; then
    problem "gh: missing. Install it: https://cli.github.com"
  elif ! gh auth status >/dev/null 2>&1; then
    problem "gh: not signed in. Sign in: gh auth login"
  else
    found="$found, gh"
  fi
fi

if [ "$problems" -gt 0 ]; then
  exit 1
fi
printf 'ok: %s\n' "$found"
