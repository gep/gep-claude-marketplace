## Task T1

- Step 1, shared locked state file: `03f7a1a`. `LockedStateFile` (atomic write, pid lock) and `GitCommonDir` extracted from `FlowState`, which keeps its API and messages. Check: `test_locked_state_file`, `test_flow_units`, `test_flow_files`, `test_flow_skill`, `test_one_class_per_file` pass (91 tests).
- Step 2, kinds table and config keys: `369ee14`. `MaintError`, `MaintKinds`, `MaintSettings`; `TicketProject` reads `retro`, `claudeMd`, `models.retro`, `models.claudeMd` (haiku refused); `templates/config.json` updated. Check: `test_maint_config`, `test_launch_units`, `test_launch_cli` pass. The whole plugin suite (without `test_flow_wait.py`, #41) passes: 918 tests; `ruff check .` and `claude plugin validate .` are clean.

Deviations from the plan:

- `LockedStateFile.__init__` takes `is_alive` as `None` by default (the default liveness check is used) and an extra optional `label` that prefixes the "cannot take the lock" message, so `FlowState` keeps its `<PARENT>: cannot take the lock ...` text. `FlowState.is_alive` is passed as a late-bound lambda because `test_flow_wait.py` replaces it after construction.
- `LockedStateFile.lock_holder` is public (`FlowState._lock_holder` stays and delegates).
- `MaintKinds.MODEL_DEFAULTS` is the single source of the two model defaults; `TicketProject.MODEL_DEFAULTS` spreads it.

## Task T2

- Step 3, committed log and local state: `715e8ab`. `MaintLog` (parse, check, append, `next_number`, `text`; keys it does not know are kept) and `MaintState` (launch, finish, PR, running and stale launches on top of `LockedStateFile`). Check: `test_maint_units` passes (60 tests).
- Step 4, base branch reader and ticket corpus: `dbf0a6c`. `BaseBranch`, `TicketCorpus` and the testkit repository `MaintRepo`. Check: `test_maint_corpus` passes (25 tests); `ruff check .`, `test_one_class_per_file` and `test_no_named_mcp` are clean.

Deviations from the plan:

- `MaintLog.__init__` takes `kinds` as optional (default `MaintKinds()`).
- `MaintState`: a launch counts as finished when a run finishes at or after its `launchedAt` (the launch stays in the file for `status`).
- `BaseBranch` adds `resolve(rev)` (head, or a commit hash that exists) and `added_files` / `tree_files` as the log and ls-tree reads; `show` and every read go through the head commit of `origin/<base>`.
- `MaintRepo.git` returns stripped output and takes an optional `at=` date; `change_file` was added next to `add_ticket`.

## Task T3

- Step 5, due check: `08a8cb4`. `DueCheck` (count window for `id: number` kinds, day window for `id: date` kinds, running and open-PR blocks, `enabled`, `window`). Check: `test_maint_due` passes (24 tests).
- Step 6, `maint.py` command line: `58550d2`. `MaintCli`, stub `scripts/maint.py`, `EntryStubs`, `Entrypoints.maint()`, ruff entry. Check: `test_maint_cli` (61 tests), `test_entry_stubs`, `test_one_class_per_file`, `test_no_named_mcp`, `test_run_sh` pass; `ruff check .` is clean.

Deviations from the plan:

- `DueCheck` picks the kind's rule from the table field `id` (`number` counts tickets, `date` counts days) instead of a new table field, so `MaintKinds` is unchanged. It adds `running(kind)` and `pr_open(kind)` (used by `status`) and reports a `staleLaunch` time when a launch is older than 48 hours. Blocked kinds report `reason` `running` or `pr-open` without counting tickets. The window start of a count kind is the descendant of the two commits (log and state); commits on different lines of history are a `MaintError`.
- `MaintCli.main` is a classmethod like `FlowCli.main` and takes an optional `kinds`. `record` takes the entry's `baseCommit` from `--base-commit`, else the launch whose branch is the current one, else the head of `origin/<base>`; `finish` uses the running launch's commit, else the head. `record` for `claude-md` requires `--changed`. `record` and `finish` and `pr` run `ensure_config`; `due`, `corpus` and `status` do not.
- `LockedStateFile.write` writes the log (atomic) without taking a lock; the working-tree log has no lock file.
- The helper class of the CLI tests (`Harness`) lives in `test_maint_cli.py` (one helper per test file), not in the testkit.

## Task T4

- Step 7, session command with a prompt other than `/ticket`: `90f5a4f`. `TerminalCommands.build_shell_command` and `TicketLauncher.launch_tab` take `prompt` (one slash command, `/` + `[a-z][a-z0-9-]*`); an unsafe prompt or a prompt with `/ticket` arguments raises `LaunchError`; without `prompt` every command is unchanged. Check: `test_launch_units`, `test_launch_cli` pass (436 tests).
- Step 8, `launch.py --maint KIND`: `7ee5da7`. `MaintLauncher` and the `--maint` option of `LaunchCli` (parse, usage text, dispatch, `describe_maint`). Check: `test_maint_launch` (24 tests), `test_launch_cli`, `test_launch_units`, `test_one_class_per_file`, `test_no_named_mcp` pass (466 tests); `ruff check .` is clean. The whole plugin suite (without `test_flow_wait.py`, #41) passes: 1132 tests.

Deviations from the plan:

- The launch result also has `mode` (`orca-worktree` or `git-worktree`); a dry run on a registered Orca repo shows the worktree as `<new Orca worktree maint-<kind>-<id>>`, the session command with that placeholder in its `cd`, and the planned `orca worktree create` as `worktreeCommand` (printed as `creates:`).
- The free id also skips an id whose worktree directory `<root>/.claude/worktrees/maint-<kind>-<id>` exists (a leftover directory without a branch), not only an existing branch.
- `MaintLauncher` has its own `_pr_state` (the same `gh pr view <url> --json state` rule as `MaintCli._pr_state`) instead of sharing one, because `maint_cli.py` is not among the planned files of step 8. `DueCheck.blocked` is reached through a `DueCheck` built with an empty log, since `blocked` reads only the state and the PR.
- When opening the tab fails after the worktree was created, the error says the worktree is left in place; no launch is recorded.
- `LaunchCli.parse_args` adds the `maint` key to its options only when `--maint` is given, so the pinned option dict of `test_parse_args_keys_or_all_flags_errors` stays as it is. `LaunchCli.main` takes the optional `gh_run`, `now` and `is_alive` it passes to `MaintLauncher`.
- A `stale` launch (older than 48 hours, unfinished) does not block; the launch result's `note` mentions it.

## Task T5

- Step 9, documentation: `a4d52c3`. New `skills/ticket/references/maintenance.md` (kinds, committed log, local state, due rules, corpus, every `maint.py` command, launch, cleanup, scheduling options of D4); `config.md` (example, table rows, `models.retro`/`models.claudeMd` with haiku refused, a Maintenance section, note that the sub-keys of `retro` and `claudeMd` are added with their defaults); `README.md` (components row, configuration paragraph, "Maintenance sessions" section in the launching part, design entry "Maintenance base (1.4.0, December 2026)"); `CLAUDE.md` (plugin table and one bullet). Check: `test_run_sh`, `test_no_named_mcp`, `test_agent_guidance`, `test_run_record_skill` pass (63 tests); no real project, ticket key, branch or MCP server in the new text.
- Step 10, version bump: `015b42b`. Base branch held plugin 1.3.0 and metadata 1.4.0; now plugin 1.4.0 (`plugin.json` and catalog entry, identical description with one added sentence) and `metadata.version` 1.5.0. Check: `claude plugin validate .` and `jq .` succeed; versions and descriptions are equal in both files.

Deviations from the plan:

- The README design entry lists interpretations 1-8 as numbered in the plan, except that nothing there names ticket keys; item 8 states the `retro.autoApply` default (the 48-hour stale limit is documented in `maintenance.md`).

## Verification

Run from the worktree root:

- `uv sync`: ok.
- `env -u TYPESAFE_API_KEY uv run pytest --deselect plugins/gated-dev-simple-workflow/tests/test_flow_wait.py`: 1799 passed, 1 skipped, 125 deselected.
- `uv run ruff check .`: all checks passed.
- `claude plugin validate .`: validation passed.
- `jq . .claude-plugin/marketplace.json`: ok.
- `test_flow_wait.py` on its own in a fresh clone of the ticket branch outside the repo (scratch space): 61 passed.

## Warnings

- Known issue #41: `plugins/gated-dev-simple-workflow/tests/test_flow_wait.py` fails in a linked worktree (test helper bug, not fixed here). It was deselected in the worktree run and passes in a fresh clone (61 passed). List it under the PR's skipped checks with #41.

## Steps done

Steps 1 to 10 are committed: step 1 `03f7a1a`, 2 `369ee14`, 3 `715e8ab`, 4 `dbf0a6c`, 5 `08a8cb4`, 6 `58550d2`, 7 `90f5a4f`, 8 `7ee5da7`, 9 `a4d52c3`, 10 `015b42b`.

## Deviations from the plan

The deviations of tasks T1 to T4 are listed in their sections above. T5: none beyond the note under Task T5.
