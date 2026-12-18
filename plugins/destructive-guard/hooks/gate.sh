#!/usr/bin/env bash
# PreToolUse gate wrapper: prints the engine's stdout. The plugin off (DESTRUCTIVE_GATE_ENABLED false)
# or both backends off (GATE_CLEF_ENABLED and GATE_JEV_ENABLED unset or false): exits silently without
# starting Python, so Claude Code behaves as without the plugin. On a plugin fault (no suitable Python, engine failed) it halts by itself:
# deny + stop Claude with the error, so it needs no Python for that.
dir="$(dirname "$0")"
off() {
  case "$(printf '%s' "${1:-}" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]')" in
    ''|0|false|no|off) return 0 ;;
  esac
  return 1
}
case "$(printf '%s' "${DESTRUCTIVE_GATE_ENABLED:-}" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]')" in
  0|false|no|off) exit 0 ;;
esac
# Any other value (on, or unreadable) is decided by the engine.
off "${GATE_CLEF_ENABLED:-}" && off "${GATE_JEV_ENABLED:-}" && exit 0
fault() {
  msg="destructive-guard: cannot check this call: $2. Claude was stopped. DESTRUCTIVE_GATE_ENABLED=0 turns the whole plugin off."
  printf '{"continue":false,"stopReason":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"plugin-fault: %s"},"systemMessage":"%s"}' "$msg" "$1" "$msg"
  exit 0
}
no_python() { fault "no Python >= 3.14 found (set GATE_INFRA_PYTHON)" "no Python >= 3.14 found (set GATE_INFRA_PYTHON)"; }
# Interpreter: GATE_INFRA_PYTHON if set (a broken one is a fault, no fallback), else python3.14, else
# python3. Always -I (isolated: ignores PYTHONPATH, user site and the current directory). A too-old
# Python exits 3 from the entry stub.
py="${GATE_INFRA_PYTHON:-}"
[ -n "$py" ] || py="$(command -v python3.14 || command -v python3)"
[ -n "$py" ] || no_python
out="$("$py" -I "$dir/../lib/gate_main.py" 2>/dev/null)"
rc=$?
{ [ "$rc" -eq 127 ] || [ "$rc" -eq 126 ] || [ "$rc" -eq 3 ]; } && no_python
# A partial stdout of a failed engine is discarded: the fault halt replaces it.
[ "$rc" -ne 0 ] && fault "internal error (engine exit $rc)" "internal error (engine exit $rc)"
[ -n "$out" ] && printf '%s' "$out"
exit 0
