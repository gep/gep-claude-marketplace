## Goal

Give the retrospective (WF-5) and the CLAUDE.md review (WF-6) the shared base they both need, with no retrospective or CLAUDE.md logic in it: a deterministic due check, a ticket corpus for a window, a committed log plus a local state of past runs, a launcher for a maintenance session in its own worktree, and the config keys. Entry point `scripts/maint.py`, class code in `scripts/gated_dev/maint/`, launch through `launch.py --maint KIND`.

## Context

- Stacked on `WF-2/committed-run-record-run-json-per-ticket` (WF-1 and WF-2, PRs #42 and #44). WF-2 puts `<ticketsDir>/<KEY>/run.json` into the base branch for each completed ticket; that file is what "completed ticket" means here.
- Plugin `plugins/gated-dev-simple-workflow` (version 1.3.0 on this base; bump the minor version from what the base branch holds, in `plugin.json`, the catalog entry and `metadata.version`). Python 3.14, standard library only, classes with instance methods, one class per file (`tests/test_one_class_per_file.py`), scripts started through `bash scripts/run.sh <script>`.
- Patterns to reuse, not copy: `scripts/flow.py` + `gated_dev/flow/flow_cli.py` (JSON lines on stdout, diagnostics on stderr, exit 2 usage, exit 1 `{"outcome": "error", "message": ...}`), `gated_dev/flow/flow_state.py` (state under `git rev-parse --git-common-dir`, atomic temp-file + `os.replace`, pid lock with dead-pid takeover, injectable clock and `is_alive`), `gated_dev/watch/pr_client.py` (`gh` calls), `gated_dev/process_runner.py` (injectable `run`), `tests/gd_testkit/flow_clock.py`.
- Launcher: `gated_dev/launch/{launch_cli.py, ticket_launcher.py, terminal_commands.py, orca_worktrees.py}`. `TicketLauncher.launch_tab` already opens an Orca or iTerm2 tab; `TicketProject.read_config` validates the config; `ConfigFill` already adds missing nested keys of objects (`models`, `modes`) with their defaults, and `TicketProject.ensure_config` applies it. `templates/config.json` is kept in sync with the defaults by `test_config_template_lists_every_key_with_the_defaults`.
- Base branch resolution already exists in `TicketProject.resolve_base`: config `baseBranch`, else the remote default branch, else `main`.
- Config today has `workflowDir` (default `docs/workflow`, committed) and `ticketsDir`; `models` has fixed keys (`spec`, `plan`, `review`, ...). New keys: `retro`, `claudeMd`, `models.retro`, `models.claudeMd`.
- Binding decisions (from the ticket): D2 `retro.autoApply` defaults to `true` (the issue body says `false`; the decision wins, see Assumptions). D3 `claudeMd.delivery` default `"pr"`. D4 build the local due check as the default (checked when `/ticket` or `/ticket-flow` starts); cloud schedule and CI cron are documented as options only.
- Public repo hygiene: no real project names, ticket keys or branch names in shipped files; fictional placeholders (`PROJ-1`).

## In scope

1. `scripts/maint.py` and classes under `scripts/gated_dev/maint/` (kinds table, committed log, local state, ticket corpus, due check, CLI), one class per file. Kinds: `retro`, `claude-md`, kept in one class that holds each kind's settings (command, config key, branch id rule, window rule, model key) so WF-5 and WF-6 add only behaviour. A test kind for tests.
2. Committed log `<workflowDir>/maint/log.json` (`version: 1`, `retro` and `claudeMd` lists, entry shape as in the ticket), written only by `record` inside a maintenance worktree. Invalid JSON, wrong shape or an unknown `version` is an error, never an empty log; a missing file is an empty log.
3. Local state `$(git rev-parse --git-common-dir)/gated-dev/maint/state.json` (never committed): per kind `launchedAt`, `branch`, `worktree`, `baseCommit`, `finishedAt`, `outcome` (`delivered`, `no-change`, `failed`), `prUrl`. Atomic writes under a lock; a lock of a dead pid is taken over. Reuse the flow code's mechanism (shared helper class or the same class generalised) instead of a second copy.
4. `TicketCorpus`: tickets whose `<ticketsDir>/<KEY>/run.json` was added in `<from>..origin/<base>` (all history when `<from>` is absent), each with key, bringing commit and the existing files among `ticket.md`, `spec.md`, `design.md`, `plan.md`, `decisions.md`, `dev-report.md`, `review.md`, `pr-feedback-*.md`, `run.json`. Reads git objects of `origin/<base>` (`git log --diff-filter=A --name-only`, `git ls-tree`), never the working tree.
5. `maint.py due [--kind KIND]`, `corpus --kind KIND`, `record --kind KIND ...`, `finish --kind KIND --outcome no-change|failed`, `status`, each printing JSON lines; due rules exactly as in the ticket (retro: at least `retro.every` tickets since the later of the log's and the state's last `baseCommit`; claude-md: the later of the log's last `at` and the state's last `finishedAt` at least `claudeMd.everyDays` old or no entry; never due while an unfinished launch younger than 48 hours exists or `gh` reports the kind's PR open; `enabled: false` means never due).
6. `launch.py --maint KIND [--dry-run] [--[no-]remote-control]`: new worktree on `maint/<kind>-<id>` from `origin/<base>` (`<id>` = next retro number, or the date `YYYY-MM-DD`), new Orca or iTerm2 tab running the kind's command, `TICKET_FLOW_KEY=maint-<kind>`, `--model` from `models.retro` or `models.claudeMd`, refuses while `due` reports a running launch, records the launch in the local state. `--dry-run` prints worktree, branch, model and command and changes nothing.
7. Config: `retro: {enabled: true, every: 10, autoApply: true}`, `claudeMd: {enabled: true, everyDays: 7, delivery: "pr", files: null}`, `models.retro` (`opus`), `models.claudeMd` (`sonnet`); validated in `TicketProject.read_config` (wrong types, unknown sub-keys, `delivery` not `pr` or `merge`, `every`/`everyDays` not positive integers, `files` null or list of repo-relative strings), present in `templates/config.json`, added to an existing config with their defaults (sub-keys too).
8. Docs: new `skills/ticket/references/maintenance.md` (log, local state, due rules, launch, the three scheduling options of D4), `references/config.md`, `README.md` (including its design-decisions section and the CLAUDE.md file table where it lists scripts, if present); version bump in `plugin.json`, catalog entry and `metadata.version`.
9. Tests: `tests/test_maint_*.py` plus testkit helpers (one helper class per file) covering every acceptance criterion; existing tests stay green.

## Out of scope

- The retrospective and the CLAUDE.md review themselves, the commands `/ticket-retro` and `/claude-md-review`, and the places in `/ticket` and `/ticket-flow` that call `due` (WF-5, WF-6). This ticket ships only a kind table with those command names and a test kind.
- Any scheduler: nothing here runs by itself; cloud schedule and CI cron are documented only.
- Removing a maintenance worktree (the session itself does it after delivery, when clean).
- Editing the ticket skills or agents beyond docs.
- Fixing known test issue #41 (`test_flow_wait.py` fails in linked worktrees; test helper bug).

## Acceptance criteria

1. Retro due, in a test repository with a base branch: `maint.py due --kind retro` reports `due: false` with 9 `run.json` records added since the last log entry's `baseCommit`, `due: true` with 10; a ticket directory without `run.json` does not count; with no log and no state, every record on the base branch counts. The output has `kind`, `due`, `reason` and the numbers (`tickets`, `every`, `since`).
2. Claude-md due: `due: true` with no entry; `false` 6 days after the last entry's `at`; `true` after 7 days (injected clock); a local state `no-change` run with a later `finishedAt` than the log's last `at` counts as the last run.
3. Neither kind is due while the local state holds an unfinished launch of that kind younger than 48 hours, or a `prUrl` that `gh` (faked in tests) reports open; a launch older than 48 hours no longer blocks; `enabled: false` makes the kind never due, with a reason saying so.
4. `maint.py corpus --kind KIND` prints one JSON document listing exactly the tickets whose `run.json` came into `origin/<base>` in the window, with commit and existing files; the result is the same when the working tree is on another branch or the working tree lacks the files. For `claude-md` the window is the last `everyDays` days, or since the last run when that is longer.
5. `maint.py record --kind KIND ...` appends the entry to `<workflowDir>/maint/log.json` in the current worktree (creating it with `version: 1`) and updates the local state (`finishedAt`, `baseCommit`, `outcome: delivered`); `due` then reads that log. An invalid JSON file, a non-object, or a `version` other than 1 makes `due`, `corpus`, `record` and `status` exit 1 with `{"outcome": "error", "message": ...}`, and the file is not overwritten. `maint.py finish --kind KIND --outcome no-change|failed` changes only the local state and never the log.
6. `maint.py status` prints one line per kind with last run (log and state), whether a launch is running, and the open PR.
7. `launch.py --maint <kind> --dry-run` prints worktree path, branch `maint/<kind>-<id>`, model, command and `TICKET_FLOW_KEY=maint-<kind>`, runs only read-only commands, and writes neither state nor worktree; without `--dry-run` outside Orca and iTerm2 it fails with the same message as for tickets (exit 1). A real launch (with fake `orca`/`git` in tests) creates the worktree from `origin/<base>`, opens the tab, records `launchedAt`, `branch`, `worktree`, `baseCommit`; a second launch while one is running exits 1 without opening anything. `--maint` combined with ticket keys, `--all`, `--mode`, `--resume`, `--auto-approve` or `--auto-merge` is a usage error (exit 2).
8. Local state writes are atomic (temp file + replace) and under a lock; a lock file with a dead pid is taken over, a live one raises an error; tests inject the pid check.
9. Config: `templates/config.json` lists the new keys with their defaults (test `test_config_template_lists_every_key_with_the_defaults` passes); wrong types or unknown sub-keys are config errors naming the key; `ensure_config` adds `retro`, `claudeMd`, their sub-keys and `models.retro`/`models.claudeMd` to an existing config, including a config that has `retro` with only some sub-keys, without changing set values.
10. Usage errors exit 2 with `{"outcome": "usage"}`; unknown kind is a usage error.
11. `uv run pytest plugins/gated-dev-simple-workflow` (with `test_flow_wait.py` handled as the ticket says for #41), `uv run ruff check .`, `claude plugin validate .` and `jq . .claude-plugin/marketplace.json` pass; `tests/test_one_class_per_file.py` and `tests/test_no_named_mcp.py` pass; versions bumped consistently in `plugin.json`, the catalog entry and `metadata.version`.
12. `maintenance.md`, `config.md` and `README.md` document the log, state, due rules, launch, config keys and the D4 scheduling options; no real project names or ticket keys appear in shipped files.

## Assumptions

- D2: the ticket's decisions block overrides the issue text, so `retro.autoApply` defaults to `true` (the issue body says `false`). WF-3 only validates and stores it.
- "Completed ticket" means a `run.json` added on `origin/<base>`; a later modification of `run.json` does not recount the ticket. Window `<from>` is a commit; the corpus counts additions in `<from>..origin/<base>`.
- `record` takes the entry data as options: `--kind retro` needs `--tickets KEY,KEY` (or `--from-corpus`), `--report PATH` and optionally `--n`; `--kind claude-md` needs `--report PATH` and `--changed PATH,...`. `n` defaults to last `n` + 1. `baseCommit` is the current `origin/<base>` commit (`git rev-parse`), `at` the clock. Exact option names are the planner's choice and documented.
- The state's PR check uses `gh pr view <prUrl> --json state` through the existing `PrClient`; when `gh` fails, the kind is treated as not blocked by the PR and a warning goes to stderr (a missing `gh` must not make the check fail forever).
- The retro window since a missing `baseCommit` (unknown to git, for example after a force push) is an error, not a silent full count.
- The stale limit is 48 hours, a constant on the state class (not configurable in this ticket).
- `launch.py --maint` reuses `TicketLauncher.launch_tab` for the tab and creates the worktree itself (`git worktree add` for iTerm2, the Orca worktree helper on Orca), then the session works in it; `retro` id is the next retro number from the log and state, `claude-md` id is the UTC date, with a numeric suffix if the branch exists.
- `workflowDir` of the config is where the log lives; the maintenance worktree has it checked out from `origin/<base>`.
- Tests use fictional keys (`PROJ-1`) and tools; the kinds' commands are strings in the kind table that WF-5 and WF-6 may adjust.

## Open questions

- [non-blocking] D4 is unanswered; the default (local due check at `/ticket` and `/ticket-flow` start, scheduler options documented only) is built as the ticket instructs. WF-5 and WF-6 wire the check into the skills.
- [non-blocking] Exact option names of `record` (see Assumptions) are left to the plan.
