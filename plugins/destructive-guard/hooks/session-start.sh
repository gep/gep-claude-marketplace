#!/usr/bin/env bash
# SessionStart: adds the default settings that are missing to the settings file the plugin is installed in
# (lib/settings_main.py), so new variables of a plugin update show up there. Prints a systemMessage or
# nothing and never decides anything. Runs whether or not a classifier is enabled. With the plugin off
# (DESTRUCTIVE_GATE_ENABLED=0) or GATE_WRITE_DEFAULTS=0 it exits at once, without starting Python. Without a suitable Python it stays silent (the gate itself reports
# that when a classifier is enabled).
dir="$(dirname "$0")"
for flag in "${DESTRUCTIVE_GATE_ENABLED:-}" "${GATE_WRITE_DEFAULTS:-}"; do
  case "$(printf '%s' "$flag" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]')" in
    0|false|no|off) exit 0 ;;
  esac
done
py="${GATE_INFRA_PYTHON:-}"
[ -n "$py" ] || py="$(command -v python3.14 || command -v python3)"
[ -n "$py" ] || exit 0
out="$("$py" -I "$dir/../lib/settings_main.py" 2>/dev/null)"
rc=$?
[ "$rc" -eq 0 ] && [ -n "$out" ] && printf '%s' "$out"
exit 0
