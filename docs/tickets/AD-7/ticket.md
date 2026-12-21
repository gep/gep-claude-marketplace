---
parent: AD-0
rank: 1
blockedBy: []
status: todo
---

# Portability: project-local Python in `.gep-sw-venv` and headless maintenance

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/53 (overview: issue #52)

## Why

The goal is a plugin that works after install in any project. Two things stand in the way:

- Every script needs Python 3.14+, found today on `PATH` or through `GATE_INFRA_PYTHON`. Many machines have neither, and the fix is a manual, per-user step outside the project.
- The automatic maintenance launches need Orca or iTerm2; elsewhere the retrospective is skipped.

## What to build

### A. A project-local Python that is always there

1. **Folder `.gep-sw-venv/`** in the main checkout, git-ignored through `.git/info/exclude` (as the config and the worktrees are). It holds both the interpreter and the virtual environment, so the Python binaries are physically inside the folder: the interpreter is installed into `.gep-sw-venv/python/` and the venv in `.gep-sw-venv/` is created from it. A venv whose `bin/python` points to an interpreter outside the folder does not meet this ticket.
2. **`scripts/bootstrap.sh`** (bash, no Python needed): creates the folder with `uv` (a managed 3.14 interpreter installed into the folder, then the venv from it; the planner confirms the exact `uv` options against the current `uv` documentation), idempotent, prints one JSON line `{"python": "<abs>", "created": true|false}`. Without `uv`: one line with the install hint, exit 3. It never installs `uv` and never touches `PATH` or shell profiles.
3. **Lookup order** in `scripts/run.sh` and `hooks/run-python.sh`: `GATE_INFRA_PYTHON`, then `<main checkout>/.gep-sw-venv/bin/python`, then `python3.14`, then `python3`. The main checkout is found from `git rev-parse --git-common-dir`, so every linked worktree uses the same folder and none gets its own.
4. **Version check.** An interpreter older than 3.14 is skipped, not run; when nothing fits, the one-line message names `bootstrap.sh`.
5. **First use.** `/ticket`, `/ticket-flow` and `/launch`, on exit 3, offer **Create `.gep-sw-venv` now** · **Abort**, run `bootstrap.sh` on yes and continue. `--auto-approve` does not answer it.
6. **Health.** `launch.py --ensure-config` output and `/ticket --status` show which interpreter is used. A broken folder (missing binary) is reported with the fix `bootstrap.sh --force`, which rebuilds it.

### B. Headless maintenance

7. `/ticket-retro --force` outside Orca and iTerm2 creates its worktree itself and runs in the same session, as `/claude-md-review --force` already does; the due-check triggers of `/ticket` and `/ticket-flow` use it instead of skipping.
8. The scheduling section of `references/maintenance.md` gets a tested example for a CI cron job (both kinds), including the bootstrap step.

## Out of scope

Windows. The `destructive-guard` plugin (installed globally; it keeps its own lookup and can be pointed at the folder with `GATE_INFRA_PYTHON`). Installing `uv`.

## Acceptance criteria

- On a machine with `uv` and no Python 3.14 on `PATH`: `bootstrap.sh`, then every script and the notification hook run, from the main checkout and from a linked worktree.
- `.gep-sw-venv/bin/python` resolves to a file inside `.gep-sw-venv/`.
- `GATE_INFRA_PYTHON` still wins; a 3.12 `python3` on `PATH` is skipped with the message, not run.
- `git status` stays clean after the bootstrap.
- Running `bootstrap.sh` twice changes nothing the second time.
- `/ticket-retro --force` delivers a retrospective in a plain terminal.
- `tests/test_run_sh.py` and `tests/test_run_python.py` cover the new order with fake binaries.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
