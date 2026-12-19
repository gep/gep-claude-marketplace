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
