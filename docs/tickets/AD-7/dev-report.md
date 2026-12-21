# Dev report: AD-7

## Task T1

### Steps

- Step 1, `run.sh` and `run-python.sh`: new lookup order, version check, shared folder: `00cd84a`
- Step 2, `scripts/bootstrap.sh`: `622159b`

### Checks

- Step 1: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_sh.py plugins/gated-dev-simple-workflow/tests/test_run_python.py plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py`: 51 passed (old-Python tests ran, none skipped).
- Step 2: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_bootstrap.py`: 19 passed.
- `uv run ruff check plugins/gated-dev-simple-workflow`: passed. `test_one_class_per_file.py`: passed.
- Whole plugin suite, `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 1699 passed and 1 failed. The failure is `test_notify.py::test_silent_without_ticket_flow_key`, which comes from the environment and not from this task: this session was started by the launcher, so `TICKET_FLOW_KEY=AD-7` is set, and `IsolatedEnv.clean` does not drop it. With `env -u TICKET_FLOW_KEY`, `test_notify.py` passes (16 passed). The final verification needs the same `env -u TICKET_FLOW_KEY` when it runs in a launcher-started session.
- By hand, with the real `uv 0.12.17` in a scratch repository (private `UV_CACHE_DIR`, removed afterwards): first run `"created": true` in about 3 s, second run `"created": false`; `bin/python` resolves to `.gep-sw-venv/python/cpython-3.14.7-…/bin/python3.14`; `git status --porcelain` empty; `run.sh` reports `GATED_DEV_PYTHON_SOURCE=.gep-sw-venv` and `launch.py --ensure-config` exits 0 with it; nothing new in `~/.local/bin`.

### Deviations from the plan

- `run.sh`: when no folder location is known (no git, outside a repository), the exit-3 line lists `.gep-sw-venv` instead of `<root>/.gep-sw-venv`. The main-checkout check accepts only an absolute common dir ending in `/.git` (`case $common in /*/.git)`), so the output of an old git that does not know `--path-format` is skipped as well.
- `run.sh` and `bootstrap.sh`: `here` falls back to `.` when the script is started without a directory part (`bash run.sh`), since `${BASH_SOURCE[0]%/*}` would then be the file name.
- `bootstrap.sh` health probe: the Python probe compares its `realpath` with the `realpath` of the folder (exit 5 when outside) instead of a bash prefix check on `$dir/`, so a folder path with a symlinked component does not count as broken. The probe is one line; the reasons it reports are `not a directory`, `bin/python is missing`, `bin/python is a dangling link`, `bin/python resolves outside the folder (<path>)` and `bin/python does not run as Python 3.14+`.
- `bootstrap.sh` broken-folder line ends in `Fix: bash <here>/bootstrap.sh --force --cwd <root>` (the plan has no `--cwd`), so the fix works from any directory.
- `bootstrap.sh` failure messages: `uv python install` failing adds the hint that uv 0.8 or newer is needed (`--no-bin`). A failing `info/exclude` write after a build also removes the folder that run created.
- `FakePython` writes newlines in arguments as spaces, so each call stays one log line. It also has `probes(path)` and `runs(path)`. `FakeUv` has `call(*command)`. `install` and `venv` of the fake `uv` print a line on stdout, so the tests check that `bootstrap.sh` keeps uv's stdout off its own.

## Task T2

### Steps

- Step 3, entry stubs name `bootstrap.sh`: `75a3b4e`
- Step 4, health report in `launch.py --ensure-config`: `9ec3858`

### Checks

- Step 3: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py`: 20 passed (old-Python tests ran).
- Step 4: `test_project_python.py`, `test_launch_cli.py`, `test_one_class_per_file.py` passed; `uv run ruff check .` passed.
- Whole plugin suite, `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 1729 passed.

### Deviations from the plan

- `hooks/notify.py` wraps the path in `os.path.normpath`, so the message shows `<plugin>/scripts/bootstrap.sh` without `hooks/../`.
- `ProjectPython.problem()` reports a dangling link as `bin/python is a dangling link` (the plan lists no text for it; same as `bootstrap.sh`). The probe prints `X.Y` and always exits 0, because the injected `run` raises on a non-zero exit and so cannot tell a too-old Python from a broken one otherwise. Constants `MINIMUM` and `PROBE` were added.
- `ensure_config` adds the exclude line before the config checks (also when the config file already exists), so it works on every path.

## Task T3

### Steps

- Step 5, first use in `/ticket`, `/ticket-flow`, `/launch`; interpreter in `/ticket --status`: `b198aa7`
- Step 6, headless `/ticket-retro --force` and the retro triggers: `39e2669`

### Checks

- Step 5: `test_first_use_python.py` and `test_run_sh.py` passed (34 passed).
- Step 6: `test_retro_skill.py`, `test_retro_triggers.py`, `test_claude_md_review_skill.py` passed (also with `test_no_named_mcp.py`, `test_first_use_python.py`, `test_run_sh.py`: 131 passed).
- `uv run ruff check .` passed.
- Whole plugin suite, `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 1752 passed.

### Deviations from the plan

- The first-use rule is a bullet in the rules of `/ticket` and `/ticket-flow` (a paragraph in `/launch`, before its step 1), and the old "show that line and stop" sentences now point to it. In `/ticket` section 0 step 2 the question is asked after the `--ensure-config` exit 3 and the step is run again after a successful bootstrap.
- In `/ticket-flow` the read-only modes that never ask are `--status` and `--dry-run`; in `/ticket` it is `--status`.
- The trigger step of `/ticket` 9d and `/ticket-flow` 1 gets the host from section 0 step 3 of `/ticket`, and from the environment rule of `/ticket-retro` section 0 in the flow. The in-session run starts the retrospective with the `ticket-retro` skill and `--force`.
- `/ticket-retro` section 3 mirrors `/claude-md-review` section 5 step 3 with `maint.py status`, plus 1 for `<n>`, and `maint-retro-<id>` ids.

## Task T4

### Steps

- Step 7, headless launch and a tested CI cron example in `maintenance.md`: `ee4d725`
- Step 8, docs sync and release 1.8.0 / 1.9.0: `712bbb8`

### Checks

- Step 7: `test_scheduling_example.py`, `test_no_named_mcp.py`, `test_retro_docs.py`: 20 passed.
- Step 8: `jq .`, `claude plugin validate .` and `uv run ruff check .` passed; whole plugin suite passed.

### Deviations from the plan

- The CI example installs Claude Code with `npm install -g @anthropic-ai/claude-code` (current Claude Code docs); `--allowedTools` is `"Bash Read Edit Write Glob Grep Agent Skill"`, checked against `claude --help` (`-p`, `--plugin-dir`, `--permission-mode`, `--allowedTools` exist).
- The headless description is a new `### Headless runs` subsection under `## Launch` (the plan only said to change `## Launch`), so the Scheduling and Retrospective sections can link to it.
- The README Requirements paragraph was restructured (lookup order, `bootstrap.sh`, then the manual alternatives); the "One Python launcher" history section is kept as it was.

## Steps done

- Step 1 `00cd84a`, step 2 `622159b`, step 3 `75a3b4e`, step 4 `9ec3858`, step 5 `b198aa7`, step 6 `39e2669`, step 7 `ee4d725`, step 8 `712bbb8` (details in the task sections above).

## Verification

Run from `<WORKTREE>` in a launcher-started session, so with `env -u TICKET_FLOW_KEY` (see T1: `test_notify.py::test_silent_without_ticket_flow_key` fails on the session's own `TICKET_FLOW_KEY=AD-7`, not on the change):

- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `uv run ruff check .`: passed.
- `uv run pytest plugins/gated-dev-simple-workflow`: 1763 passed, 1 failed (`test_notify.py::test_silent_without_ticket_flow_key`, the environment effect above); the same run with `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY` is part of the next line.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 2431 passed, 1 skipped, 64 deselected (live markers).
- The optional by-hand check with the real `uv` ran in task T1 (see above).

## Deviations from the plan

Small deviations are listed per task above (T1: `run.sh`/`bootstrap.sh` details; T2: stub message path and probe; T3: see its section; T4: install command, a `### Headless runs` subsection). No decision outside the plan was needed.

## Review fixes round 1

Fixed (the `## Important` finding; `## Critical` was empty, `## Minor` left alone):

- `plugins/gated-dev-simple-workflow/skills/ticket/references/maintenance.md` (the `## Scheduling` yaml example, workflow-level `env:` block, `PLUGIN: ${{ runner.temp }}/...`): `de1c109`. The workflow-level `PLUGIN` entry is gone. The install step now writes `PLUGIN` to `$GITHUB_ENV` right after the clone (`echo "PLUGIN=$RUNNER_TEMP/gep-claude-marketplace/plugins/gated-dev-simple-workflow" >> "$GITHUB_ENV"`). A sentence under the example says why. In `tests/test_scheduling_example.py`, the `runner.temp` assertion in `test_the_example_grants_what_the_sessions_need` is removed. A new test, `test_plugin_is_set_in_a_step_before_its_first_use`, checks three things: the example has no `${{ runner.` and no `PLUGIN:` env key; the `$GITHUB_ENV` line is present; and that line comes after the clone and before the first use of `$PLUGIN`. Before the fix, this new test failed.

Verification (from `<WORKTREE>`, launcher-started session, so with `env -u TICKET_FLOW_KEY` as in the earlier runs):

- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `uv run ruff check .`: passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 1765 passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 2432 passed, 1 skipped, 64 deselected (live markers).
