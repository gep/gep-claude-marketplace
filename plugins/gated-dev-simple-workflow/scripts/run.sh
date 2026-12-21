#!/usr/bin/env bash
# Runs a Python script of this plugin: run.sh <script> [args...].
# Interpreter, the first usable one of:
#   1. GATE_INFRA_PYTHON, when set: then the only candidate (unusable: exit 3, no fall-through);
#   2. <main checkout>/.gep-sw-venv/bin/python (main checkout = parent of `git rev-parse --git-common-dir`,
#      so linked worktrees share it; skipped outside a non-bare git checkout or without git);
#   3. python3.14;
#   4. python3.
# Usable = runs `-I -B -c` and reports Python >= 3.14 (an older one is probed, never run).
# The script runs with -I; GATED_DEV_PYTHON_SOURCE names the step that won. Output and exit code pass through.
# Nothing usable: one line on stderr naming bootstrap.sh (which creates .gep-sw-venv), exit 3.
# Bash only, plus git.
case ${BASH_SOURCE[0]} in
  */*) here=${BASH_SOURCE[0]%/*} ;;
  *) here=. ;;
esac
here="$(CDPATH='' cd -- "$here" && pwd)"

usable() {
  "$1" -I -B -c 'import sys; sys.exit(sys.version_info < (3, 14))' >/dev/null 2>&1
}

py=
source=
if [ -n "${GATE_INFRA_PYTHON:-}" ]; then
  if ! usable "$GATE_INFRA_PYTHON"; then
    echo "Requires Python 3.14+, GATE_INFRA_PYTHON=$GATE_INFRA_PYTHON is not one. Fix: point GATE_INFRA_PYTHON at a Python 3.14+, or unset it and run: bash $here/bootstrap.sh" >&2
    exit 3
  fi
  py=$GATE_INFRA_PYTHON
  source=GATE_INFRA_PYTHON
else
  folder=
  if command -v git >/dev/null 2>&1; then
    common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || common=
    case $common in
      /*/.git) folder="${common%/.git}/.gep-sw-venv" ;;
    esac
  fi
  tried=.gep-sw-venv
  if [ -n "$folder" ]; then
    tried=$folder
    if [ -e "$folder" ] || [ -L "$folder" ]; then
      if usable "$folder/bin/python"; then
        py="$folder/bin/python"
        source=.gep-sw-venv
      else
        tried="$folder is broken"
      fi
    fi
  fi
  if [ -z "$py" ]; then
    for name in python3.14 python3; do
      candidate="$(command -v "$name")" || continue
      if usable "$candidate"; then
        py=$candidate
        source=$name
        break
      fi
    done
  fi
  if [ -z "$py" ]; then
    fix="bash $here/bootstrap.sh"
    case $tried in
      *" is broken") fix="$fix --force" ;;
    esac
    echo "Requires Python 3.14+, none found ($tried, python3.14, python3). Fix: $fix" >&2
    exit 3
  fi
fi
export GATED_DEV_PYTHON_SOURCE="$source"
exec "$py" -I "$@"
