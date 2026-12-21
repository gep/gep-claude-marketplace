#!/usr/bin/env bash
# Creates the project-local Python of this plugin: bootstrap.sh [--cwd DIR] [--force].
#
# The folder is <main checkout>/.gep-sw-venv (main checkout = parent of `git rev-parse --git-common-dir` of DIR,
# default `.`, so every linked worktree shares it). uv installs a managed CPython 3.14 into .gep-sw-venv/python/
# and creates the venv in .gep-sw-venv/ from it, so .gep-sw-venv/bin/python resolves to a file inside the folder.
# The folder is git-ignored through <common dir>/info/exclude (`/.gep-sw-venv/`). scripts/run.sh finds it.
#
# stdout is one JSON line: {"python": "<main checkout>/.gep-sw-venv/bin/python", "created": true|false}.
# A healthy folder is kept as it is ("created": false, no uv call); --force rebuilds it. uv's own output goes to
# stderr.
# Exit codes: 0 ok, 1 failure (one line; a broken folder without --force names --force), 2 usage, 3 no uv.
#
# Never installs uv, never runs `uv python install --default`, never writes PATH or a shell profile.
# Bash only, plus git, uv, mkdir and rm.
case ${BASH_SOURCE[0]} in
  */*) here=${BASH_SOURCE[0]%/*} ;;
  *) here=. ;;
esac
here="$(CDPATH='' cd -- "$here" && pwd)"
usage="Usage: bootstrap.sh [--cwd DIR] [--force]"

cwd=.
force=
while [ $# -gt 0 ]; do
  case $1 in
    --cwd)
      if [ $# -lt 2 ]; then
        echo "bootstrap.sh: --cwd needs a directory. $usage" >&2
        exit 2
      fi
      cwd=$2
      shift 2
      ;;
    --cwd=*)
      cwd=${1#--cwd=}
      shift
      ;;
    --force)
      force=1
      shift
      ;;
    -h | --help)
      echo "$usage"
      exit 0
      ;;
    *)
      echo "bootstrap.sh: unknown argument '$1'. $usage" >&2
      exit 2
      ;;
  esac
done

if ! command -v git >/dev/null 2>&1; then
  echo "bootstrap.sh: git not found; .gep-sw-venv belongs to a git checkout" >&2
  exit 1
fi
common="$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || common=
case $common in
  /*/.git) ;;
  *)
    echo "bootstrap.sh: $cwd is not inside a non-bare git checkout; .gep-sw-venv needs one (use --cwd <checkout>)" >&2
    exit 1
    ;;
esac
root=${common%/.git}
dir=$root/.gep-sw-venv
line=/.gep-sw-venv/
exclude=$common/info/exclude

# Health of $dir/bin/python: runs with -I -B (writes nothing), is Python 3.14+ and resolves inside $dir.
# Sets `why` when it is not healthy.
probe='import os, sys; path = os.path.realpath(sys.argv[1]); print(path); sys.exit(1 if sys.version_info < (3, 14) else 0 if path.startswith(os.path.realpath(sys.argv[2]) + os.sep) else 5)'
why=
healthy() {
  local python=$dir/bin/python out status
  why=
  if [ ! -d "$dir" ]; then
    why="not a directory"
    return 1
  fi
  if [ ! -e "$python" ]; then
    if [ -L "$python" ]; then why="bin/python is a dangling link"; else why="bin/python is missing"; fi
    return 1
  fi
  out="$("$python" -I -B -c "$probe" "$python" "$dir" 2>/dev/null)"
  status=$?
  case $status in
    0) return 0 ;;
    5) why="bin/python resolves outside the folder ($out)" ;;
    *) why="bin/python does not run as Python 3.14+" ;;
  esac
  return 1
}

# Adds $line to $exclude unless it is there; a file without a final newline gets one first.
add_exclude() {
  local text= missing_newline=
  if [ -f "$exclude" ]; then
    while :; do
      if ! IFS= read -r text; then
        [ -n "$text" ] || break
        missing_newline=1
      fi
      [ "$text" = "$line" ] && return 0
      [ -z "$missing_newline" ] || break
    done <"$exclude"
  fi
  mkdir -p -- "${exclude%/*}" || return 1
  {
    [ -z "$missing_newline" ] || printf '\n'
    printf '%s\n' "$line"
  } >>"$exclude"
}

result() {
  local path=$dir/bin/python
  path=${path//\\/\\\\}
  path=${path//\"/\\\"}
  printf '{"python": "%s", "created": %s}\n' "$path" "$1"
}

if [ -e "$dir" ] || [ -L "$dir" ]; then
  if healthy && [ -z "$force" ]; then
    if ! add_exclude; then
      echo "bootstrap.sh: could not add $line to $exclude" >&2
      exit 1
    fi
    result false
    exit 0
  fi
  if [ -z "$force" ]; then
    echo "$dir is broken ($why). Fix: bash $here/bootstrap.sh --force --cwd $root" >&2
    exit 1
  fi
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "bootstrap.sh: uv not found; install it (https://docs.astral.sh/uv/getting-started/installation/), then run bash $here/bootstrap.sh again" >&2
  exit 3
fi

# From here on the folder is this run's own: a failure removes it.
remove_dir() {
  if [[ $dir == */.gep-sw-venv && -n $root ]]; then
    rm -rf -- "$dir"
  fi
}
fail() {
  echo "bootstrap.sh: $1" >&2
  remove_dir
  exit 1
}

if [ -e "$dir" ] || [ -L "$dir" ]; then
  remove_dir
  if [ -e "$dir" ] || [ -L "$dir" ]; then
    echo "bootstrap.sh: could not remove $dir" >&2
    exit 1
  fi
fi

uv --no-config python install --no-bin --install-dir "$dir/python" 3.14 >&2 ||
  fail "uv python install failed; uv 0.8 or newer is needed (uv self update)"
interp="$(UV_PYTHON_INSTALL_DIR="$dir/python" uv --no-config python find --managed-python --no-project --no-python-downloads 3.14)" ||
  fail "uv python find did not find the Python 3.14 it installed into $dir/python"
uv --no-config venv --no-project --allow-existing --no-python-downloads --python "$interp" "$dir" >&2 ||
  fail "uv venv failed"
healthy || fail "the new $dir/bin/python is not usable ($why)"
add_exclude || fail "could not add $line to $exclude"
result true
