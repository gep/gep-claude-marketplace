## Goal

Make `gated-dev-simple-workflow` work after install in any project: a project-local Python 3.14 in `.gep-sw-venv/` (interpreter and venv both physically inside the folder) that every script and hook finds first, created by `scripts/bootstrap.sh`; and maintenance (`/ticket-retro`, the due-check triggers) that also runs headless, outside Orca and iTerm2.

## Context

- `scripts/run.sh` looks up `GATE_INFRA_PYTHON`, then `python3.14`, then `python3`, runs it with `-I`, and exits 3 with a one-line `Requires Python 3.14+ ... Fix: uv venv ...` message when none is found. It does not check the version of the interpreter it finds. `hooks/run-python.sh` delegates to it, silent, exit 0.
- Skills (`ticket`, `ticket-flow`, `launch`, `ticket-retro`, `claude-md-review`) show that line and stop on exit 3. `/ticket` section 3a and the retro triggers treat it as a warning only.
- `launch.py --ensure-config` (`launch_cli.py`, `TicketProject.ensure_config`) creates or completes the per-clone config in the main checkout and adds it to `.git/info/exclude`. `/ticket --status` reports a run.
- `/claude-md-review --force` already has a host `plain` path (SKILL.md section 5, step 3): it creates a `maint/claude-md-<id>` worktree under `<root>/.claude/worktrees/` and runs in the same session. `/ticket-retro` (SKILL.md section 3) only launches a tab via `launch.py --maint retro`, which outside Orca and iTerm2 works only with `--dry-run` (`maint_launcher.py`, `references/maintenance.md` "Launch"). The "Scheduling" section of `references/maintenance.md` documents the CI cron option without an example.
- Tests: `tests/test_run_sh.py`, `tests/test_run_python.py` (fake binaries via `gd_testkit`). `destructive-guard` is out of scope and keeps its own lookup.
- CLAUDE.md rules: Python as classes, one class per file, neutral placeholders, no named MCP server; README, `references/*.md` and CLAUDE.md in sync; version bump in `plugin.json`, catalog and `metadata.version`.

## In scope

A. Project-local Python
1. Folder `.gep-sw-venv/` in the main checkout, git-ignored via `.git/info/exclude`; interpreter installed into `.gep-sw-venv/python/`, venv in `.gep-sw-venv/` created from it, so `.gep-sw-venv/bin/python` resolves to a file inside the folder.
2. `scripts/bootstrap.sh` (bash only): creates the folder with `uv` (managed 3.14 interpreter into the folder, then the venv; exact `uv` options confirmed by the planner against current `uv` docs), idempotent, prints one JSON line `{"python": "<abs>", "created": true|false}`; without `uv` prints one line with the install hint and exits 3; never installs `uv`, never touches `PATH` or shell profiles; `--force` rebuilds a broken folder.
3. New lookup order in `scripts/run.sh` and `hooks/run-python.sh`: `GATE_INFRA_PYTHON`, `<main checkout>/.gep-sw-venv/bin/python`, `python3.14`, `python3`. The main checkout comes from `git rev-parse --git-common-dir`, so linked worktrees share the one folder.
4. Version check: an interpreter older than 3.14 is skipped, not run; when nothing fits, the one-line message names `bootstrap.sh` (exit 3).
5. First use: `/ticket`, `/ticket-flow` and `/launch`, on exit 3, offer "Create `.gep-sw-venv` now" / "Abort", run `bootstrap.sh` on yes and continue. `--auto-approve` does not answer it.
6. Health: `launch.py --ensure-config` output and `/ticket --status` show which interpreter is used; a broken folder (missing binary) is reported with the fix `bootstrap.sh --force`.

B. Headless maintenance
7. `/ticket-retro --force` outside Orca and iTerm2 creates its worktree itself (branch `maint/retro-<n>`) and runs in the same session, as `/claude-md-review --force` does; the due-check triggers of `/ticket` and `/ticket-flow` use this path instead of skipping.
8. The scheduling section of `references/maintenance.md` gets a tested example for a CI cron job (both kinds), including the bootstrap step.

Also: tests for all of the above, README / `references/*.md` / CLAUDE.md / `references/config.md` where relevant kept in sync, version bump in `plugin.json`, catalog entry and `metadata.version`.

## Out of scope

- Windows.
- The `destructive-guard` plugin (own lookup; can be pointed at the folder with `GATE_INFRA_PYTHON`).
- Installing `uv`, or changing `PATH` or shell profiles.
- Changing the headless path of `/claude-md-review`, beyond what the shared maintenance reference needs.
- Self-hosting a Python fallback when `uv` is absent.

## Acceptance criteria

1. With `uv` and no Python 3.14 on `PATH`: `bash scripts/bootstrap.sh` exits 0 and prints one JSON line with `"created": true`; afterwards `bash scripts/run.sh scripts/launch.py --ensure-config --cwd <root>` and `hooks/run-python.sh hooks/notify.py` run with that interpreter, from the main checkout and from a linked worktree (checked with a fake `uv` / fake Python in tests; real `uv` run by hand).
2. `realpath .gep-sw-venv/bin/python` lies inside `.gep-sw-venv/`; `.gep-sw-venv/python/` holds the interpreter.
3. `GATE_INFRA_PYTHON` wins over `.gep-sw-venv`; `.gep-sw-venv` wins over `python3.14` and `python3`.
4. A fake `python3` that reports 3.12 is skipped (never executed as the script's interpreter): `run.sh` prints the one-line message naming `bootstrap.sh` and exits 3; `run-python.sh` stays silent and exits 0.
5. After `bootstrap.sh`, `git status --porcelain` is empty in the main checkout and in a linked worktree (folder excluded via `.git/info/exclude`).
6. A second `bootstrap.sh` run prints `"created": false` and changes no file in the folder.
7. Without `uv`: `bootstrap.sh` prints one line with the install hint and exits 3, creating nothing and not modifying `PATH` or profiles.
8. With `.gep-sw-venv/bin/python` missing or broken: `launch.py --ensure-config` output and `/ticket --status` name the interpreter in use and the fix `bootstrap.sh --force`; `bootstrap.sh --force` rebuilds the folder.
9. The SKILL.md files of `ticket`, `ticket-flow` and `launch` contain the "Create `.gep-sw-venv` now" / "Abort" question on exit 3 and state that `--auto-approve` does not answer it (checked by a doc test).
10. `/ticket-retro --force` in a plain terminal (no Orca, no iTerm2 variables) documents and performs: status check (`running` / `prOpen` refuse), fetch, worktree creation on `maint/retro-<n>`, run in the same session; the `/ticket` and `/ticket-flow` triggers use it instead of the "skipped" line (checked by skill-doc tests like `test_retro_skill.py` / `test_retro_triggers.py`).
11. `references/maintenance.md` "Scheduling" has a CI cron example for `retro` and `claude-md` including the `bootstrap.sh` step; a test extracts and validates it (commands exist, flags valid, bootstrap precedes the first script).
12. `tests/test_run_sh.py` and `tests/test_run_python.py` cover the new order, the version skip and worktree sharing with fake binaries.
13. `uv run pytest plugins/gated-dev-simple-workflow` and `uv run ruff check .` pass; `claude plugin validate .` passes; versions bumped consistently.

## Assumptions

- Scripts are run with the project's checkout as cwd, so `git rev-parse --git-common-dir` in `run.sh` finds the main checkout; outside a git repository the folder step is skipped silently and the lookup continues.
- The main checkout is the parent of the git common dir (`<common-dir>/..`) for a non-bare repository.
- `uv python install --install-dir` plus `uv venv --python <that interpreter>` (or equivalent options) can produce a venv whose `bin/python` resolves inside the folder; the planner verifies this against current `uv` docs. If `uv` cannot, that is a blocking finding for the plan.
- Version check by running the candidate with `-c` on `sys.version_info`, or equivalent; a candidate that fails to run counts as unusable.
- The `.gep-sw-venv` folder is ignored through `.git/info/exclude` written by `bootstrap.sh` itself (and `ensure_config`), not by `.gitignore`.
- `bootstrap.sh` may be run in a clone outside the plugin cache and finds its own repository via cwd or `--cwd`.
- The headless retro uses the worktree layout of the `claude-md` plain path (`<root>/.claude/worktrees/maint-retro-<n>`), with `<n>` the next retro number as the launcher computes it.

## Design

needed: no - backend, scripts and docs only; the only user-facing text is a two-option question and one-line messages that the ticket already specifies.

## Open questions

1. [non-blocking] Should the headless retro path in `/ticket` and `/ticket-flow` triggers run the retro inline (blocking the ticket session) or only when the session is non-interactive? Working assumption: inline in the same session, as `/ticket ... --force` semantics in the ticket describe, since no tab can be opened.
2. [non-blocking] Should `bootstrap.sh` accept `--cwd DIR` for CI use? Working assumption: yes, defaulting to the current directory.
