#!/usr/bin/env bash
# Runs a Python script of this plugin: run.sh <script> [args...].
# Interpreter: GATE_INFRA_PYTHON if set, else python3.14, else python3; always -I.
# Output and exit code pass through. No Python: one line on stderr, exit 3.
py="${GATE_INFRA_PYTHON:-}"
[ -n "$py" ] || py="$(command -v python3.14 || command -v python3)"
if [ -z "$py" ]; then
  echo "Requires Python 3.14+, none found. Fix: uv venv --python 3.14 ~/.venvs/gated-dev && export GATE_INFRA_PYTHON=~/.venvs/gated-dev/bin/python" >&2
  exit 3
fi
exec "$py" -I "$@"
