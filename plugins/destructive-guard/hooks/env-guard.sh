#!/usr/bin/env bash
# PreToolUse guard for Read/Edit/Write: blocks env files (exit 2): `.env`,
# `.env.*` and `*.env`, except `.env.example`. Matches the file name only, so
# `config.environment.ts` or a path through a `.env` directory are not blocked.
# Read is covered here because a plugin cannot ship permissions.deny entries.
# Opt-in, independent of the classifiers: on only with GATE_ENV_GUARD=1 (or true, yes, on), and never
# with the plugin off (DESTRUCTIVE_GATE_ENABLED=0).
case "$(printf '%s' "${DESTRUCTIVE_GATE_ENABLED:-}" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]')" in
  0|false|no|off) exit 0 ;;
esac
case "$(printf '%s' "${GATE_ENV_GUARD:-}" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]')" in
  1|true|yes|on) ;;
  *) exit 0 ;;
esac
input="$(cat)"
if command -v jq >/dev/null 2>&1; then
  file="$(printf '%s' "$input" | jq -r '.tool_input.file_path // empty' 2>/dev/null)"
else
  file="$(printf '%s' "$input" | sed -n 's/.*"file_path"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n1)"
fi
name="${file##*/}"
[[ "$name" == .env.example ]] && exit 0
if [[ "$name" == .env || "$name" == .env.* || "$name" == *.env ]]; then
  echo "destructive-guard: access to .env files is blocked ($file)" >&2
  exit 2
fi
exit 0
