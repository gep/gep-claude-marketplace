#!/usr/bin/env bash
# Hook launcher: scripts/run.sh (same interpreter lookup), but silent and always
# exit 0, so a hook never blocks the session.
"$BASH" "${0%/*}/../scripts/run.sh" "$@" >/dev/null 2>&1
exit 0
