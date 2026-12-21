#!/usr/bin/env bash
# Hook launcher: scripts/run.sh (same interpreter lookup: GATE_INFRA_PYTHON, <main checkout>/.gep-sw-venv/bin/python,
# python3.14, python3; older than 3.14 is skipped), but silent and always exit 0, so a hook never blocks the session.
"$BASH" "${0%/*}/../scripts/run.sh" "$@" >/dev/null 2>&1
exit 0
