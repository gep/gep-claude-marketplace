# Plan: WF-3 Maintenance sessions: due check, ticket corpus, launch and log

All paths below are repo-relative. `GD` = `plugins/gated-dev-simple-workflow`. Python 3.14, standard
library only, classes with instance methods, one class per file named after the class, no nested
classes (CLAUDE.md, `tests/test_one_class_per_file.py`). Fictional names only in code, tests and docs
(`PROJ-1`, `my-app`). Base branch of this ticket: `WF-2/committed-run-record-run-json-per-ticket`.

Interpretations the steps rely on (each is the plan's best guess within the spec; none changes an
acceptance criterion):

- I1. `due`, `corpus` and `status` read the committed log from `origin/<base>` (`git show`), like the
  corpus, so they give the same answer from any worktree. `record` reads and writes the log file in
  the current worktree. A missing log is an empty log; an invalid one is an error.
- I2. Local state per kind keeps `launch`, `finished` (last finished run, any outcome), `covered`
  (last run with outcome `delivered` or `no-change`) and `prUrl`. Due windows start from `covered`:
  a `failed` run does not move the window.
- I3. The PR URL reaches the local state through a small extra command `maint.py pr --kind K --url URL`
  (the log entry has to be committed before the PR exists, so `record` cannot take it).
- I4. The "test kind" is not shipped: `MaintKinds` takes its table in the constructor, and tests pass
  the shipped table plus a `demo` kind.
- I5. `models.retro` and `models.claudeMd` are session models, so `haiku` is refused for them (as for
  `modes.*.session`; CLAUDE.md "haiku not allowed as a session model").
- I6. `record` refuses outside a worktree whose branch starts with `maint/<kind>-` ("written only inside
  a maintenance worktree").
- I7. `launch.py --maint` refuses (dry run too) while a launch of that kind is running or its PR is
  open; it does not refuse when the kind is merely not due (a manual launch stays possible).
- I8. `retro.autoApply` defaults to `true` (decision D2 overrides the issue body).

## Mode

keep

## Steps

### Step 1: Shared locked state file for flow and maintenance state

Test first: add `tests/test_locked_state_file.py` (read missing file is None, unreadable content raises
the given error type, atomic write leaves no temp file, lock written and released, live holder
refused with the busy message, dead pid and garbage lock taken over, `GitCommonDir` relative and
absolute output, empty output raises). Then extract the lock and atomic-write code of `FlowState`
into `LockedStateFile`, and the common-dir lookup of `FlowState.flow_dir` into `GitCommonDir`.
`FlowState` keeps its whole public API, attribute names (`_default_now`, `_default_is_alive`, `iso`,
`flow_dir`, `acquire`, `release`, `transaction`, `save`, `load`, `path`, `lock_path`,
`_lock_holder`) and every message ("another /ticket-flow driver is running (pid N, <lock>)",
"cannot read ...", "cannot write ...", "git printed no common dir") and delegates to the new
classes. No behaviour change for `/ticket-flow`.

Files: `GD/scripts/gated_dev/locked_state_file.py` (new), `GD/scripts/gated_dev/git_common_dir.py` (new), `GD/scripts/gated_dev/flow/flow_state.py`, `GD/tests/test_locked_state_file.py` (new)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_locked_state_file.py plugins/gated-dev-simple-workflow/tests/test_flow_units.py plugins/gated-dev-simple-workflow/tests/test_flow_files.py plugins/gated-dev-simple-workflow/tests/test_flow_skill.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py` passes unchanged.

### Step 2: Kinds table and the new config keys

Test first: add `tests/test_maint_config.py`:
- `MaintKinds().names() == ("retro", "claude-md")`; unknown kind raises `MaintError`; a table passed to
  the constructor adds a `demo` kind.
- `read_config` of `{}` gives `retro == {"enabled": True, "every": 10, "autoApply": True}`,
  `claudeMd == {"enabled": True, "everyDays": 7, "delivery": "pr", "files": None}`,
  `models["retro"] == "opus"`, `models["claudeMd"] == "sonnet"`; `retro: null` / `claudeMd: null` read
  as the defaults; a partial section is merged over the defaults.
- Config errors (LaunchError whose message names the key): section not an object, unknown sub-key,
  `enabled`/`autoApply` not boolean, `every`/`everyDays` not a positive integer (bool, 0, -1, 1.5,
  "7"), `delivery` not `pr`/`merge`, `files` not null and not a list of non-empty repo-relative
  strings (absolute or `..` refused), `models.retro: "haiku"`, `models.claudeMd: "claude-haiku-x"`.
- `ensure_config` on a config with `"retro": {"every": 5}` and no `claudeMd` adds `retro.enabled`,
  `retro.autoApply`, `claudeMd`, `models.retro`, `models.claudeMd` with their defaults and keeps
  `every: 5`; `"retro": null` stays null.
Then implement:
- `MaintError(Exception)`.
- `MaintKinds` (the one class holding the kind list and each kind's settings, see `Provides:` of T1).
- `MaintSettings`: validates and normalises the `retro` and `claudeMd` sections from the defaults in
  `MaintKinds`; must not import `TicketProject` (avoid an import cycle).
- `TicketProject`: `CONFIG_KEYS` gains `retro`, `claudeMd`; `MODEL_DEFAULTS` gains `retro: opus`,
  `claudeMd: sonnet`; `_read_models` refuses haiku for those two keys
  (`models.retro must not be haiku: it is a session model; use sonnet, opus or a claude-... id`);
  `read_config` returns `retro` and `claudeMd` from `MaintSettings`.
- `templates/config.json`: `models.retro`, `models.claudeMd`, then top-level `retro` and `claudeMd`
  after `flow`, with the defaults above.
`ConfigFill` already fills nested objects key by key; change it only if a test shows a gap.
Existing tests `test_config_template_lists_every_key_with_the_defaults` and
`test_ensure_config_fills_missing_keys_without_changing_set_values_or_meaning` must pass unchanged.

Files: `GD/scripts/gated_dev/maint/__init__.py` (new, empty docstring like `flow/__init__.py`), `GD/scripts/gated_dev/maint/maint_error.py` (new), `GD/scripts/gated_dev/maint/maint_kinds.py` (new), `GD/scripts/gated_dev/maint/maint_settings.py` (new), `GD/scripts/gated_dev/launch/ticket_project.py`, `GD/templates/config.json`, `GD/tests/test_maint_config.py` (new)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_maint_config.py plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_launch_cli.py` passes.

### Step 3: Committed log and local state

Test first: add `tests/test_maint_units.py`:
- `MaintLog`: `None` text is an empty log; a valid log round-trips through `text()`; invalid JSON, a
  non-object, `version` missing or not 1, a list key that is not a list, an entry missing a field or
  with a wrong type each raise `MaintError` naming `source`; `next_number("retro")` is 1 on an empty
  log and max `n` + 1 otherwise; `append` then `last` returns the entry.
- `MaintState` (injected clock from `gd_testkit/flow_clock.py`, injected `is_alive`): new state has
  nothing; `record_launch` then `running` returns the launch; `record_finish` after the launch ends
  "running"; a launch older than 48 hours is not running and is reported by `stale_launch`;
  `no-change` and `delivered` set `covered`, `failed` sets only `finished`; `set_pr` stores the URL and
  a new `record_launch` clears it; unknown outcome raises; save is atomic (no temp file left);
  `transaction` takes the lock, a live holder raises `MaintError`, a dead-pid lock is taken over;
  unreadable or wrong-version state raises.
Then implement `MaintLog` and `MaintState` on top of `LockedStateFile`.

Files: `GD/scripts/gated_dev/maint/maint_log.py` (new), `GD/scripts/gated_dev/maint/maint_state.py` (new), `GD/tests/test_maint_units.py` (new)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_maint_units.py` passes.

### Step 4: Base branch reader and ticket corpus

Test first: add the testkit helper `MaintRepo` and `tests/test_maint_corpus.py` on a real repository
with a bare origin:
- tickets `PROJ-1`..`PROJ-3` each committed (with `run.json` and some of `ticket.md`, `spec.md`,
  `plan.md`, `review.md`, `pr-feedback-1.md`, plus a stray `notes.txt` that must not be listed) and
  pushed; `PROJ-9` has a ticket directory without `run.json` and is never listed.
- `tickets()` lists all three, oldest first, with key, the adding commit, `committedAt` and the
  existing files (repo-relative, sorted); `tickets(from_commit=<commit after PROJ-1>)` lists only
  `PROJ-2`, `PROJ-3`; `to=` caps the range; a later change to a `run.json` does not list the ticket
  twice or move it.
- `since=` (commits made with `GIT_COMMITTER_DATE`/`GIT_AUTHOR_DATE` set) keeps only additions at or
  after that time.
- The result is identical when the working tree is checked out on another branch without the ticket
  files, and when the local `main` lags behind `origin/main`.
- An unknown `from_commit` or one that is not an ancestor of `to` raises `MaintError`; a missing
  `origin/<base>` raises `MaintError` naming `git fetch origin <base>`.
- `BaseBranch.show(path)` returns the text at `origin/<base>` and None for a path not in the tree.
Then implement `BaseBranch` (all reads through the injected `run`, only `git rev-parse`,
`git log`, `git ls-tree`, `git show`, `git cat-file`, `git merge-base --is-ancestor`,
`git for-each-ref`; never the working tree) and `TicketCorpus`.

Files: `GD/scripts/gated_dev/maint/base_branch.py` (new), `GD/scripts/gated_dev/maint/ticket_corpus.py` (new), `GD/tests/gd_testkit/maint_repo.py` (new), `GD/tests/test_maint_corpus.py` (new)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_maint_corpus.py` passes.

### Step 5: Due check

Test first: add `tests/test_maint_due.py` (units with `MaintRepo`, `FlowClock`, a fake `pr_state`):
- retro: 9 run records since the log's last `baseCommit` → `due: false`; 10 → `due: true`; a ticket
  directory without `run.json` does not count; no log and no state → every record on the base
  branch counts; the later of the log's last `baseCommit` and the state's `covered.baseCommit` is
  the window start; output has `kind`, `due`, `reason`, `tickets`, `every`, `since`.
- claude-md: no entry → due; 6 days after the log's last `at` → not due; 7 days → due; a state
  `no-change` run whose `finishedAt` is later than the log's `at` is the last run; output has
  `lastAt`, `ageDays`, `everyDays`.
- blocking for both kinds: an unfinished launch younger than 48 hours → not due with reason
  `running`; 49 hours old → no longer blocks; `prUrl` that the fake reports `OPEN` → not due,
  `MERGED`/`CLOSED` → no block; `pr_state` returning None (gh failed) → no block and one warning
  line through `err`; `enabled: false` → not due, reason says disabled, and neither git nor gh is
  asked.
- `window(kind)`: retro `{"from": <sha or None>}`; claude-md `{"since": <iso>}` = the earlier of
  `now - everyDays` and the last run's time.
Then implement `DueCheck`.

Files: `GD/scripts/gated_dev/maint/due_check.py` (new), `GD/tests/test_maint_due.py` (new)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_maint_due.py` passes.

### Step 6: `maint.py` command line

Test first: add `tests/test_maint_cli.py` (in-process `MaintCli.main` against `MaintRepo`, injected
clock, `is_alive`, fake `gh_run`; plus one subprocess run of the stub through `Entrypoints.maint()`):
- `due` prints one JSON line per kind (`due --kind retro` one line); `corpus --kind retro` prints one
  JSON document with `baseRef`, `from`, `to`, `tickets`; `corpus --kind claude-md` has `since`.
- `record --kind retro --tickets PROJ-1,PROJ-2 --report retro/retro-1.md` inside a worktree on
  `maint/retro-1` creates `<workflowDir>/maint/log.json` with `version: 1` and the entry (`n` 1, `at`
  from the clock, `baseCommit` = the running launch's `baseCommit`, else `origin/<base>` head) and
  sets the state's `finished`/`covered` (`delivered`); after committing that file and pushing it to
  `origin/main`, `due --kind retro` counts from that `baseCommit`. `record` outside a `maint/retro-`
  branch exits 1.
- `record --kind claude-md --report claude-md/2026-11-22.md --changed CLAUDE.md` writes a `claudeMd`
  entry.
- `finish --kind claude-md --outcome no-change` changes only the state (log file bytes unchanged);
  `--outcome delivered` is a usage error.
- `pr --kind retro --url https://example.com/acme/my-app/pull/7` stores `prUrl`.
- An invalid log (bad JSON, `[]`, `{"version": 2}`) on `origin/<base>` makes `due`, `corpus` and
  `status` exit 1 with `{"outcome": "error", ...}`; in the working tree it makes `record` exit 1 and
  the file is left byte for byte.
- `status` prints one line per kind with `log` (last entry), `state` (`launch`, `finished`,
  `prUrl`), `running`, `prOpen`.
- Usage errors exit 2 with `{"outcome": "usage", ...}`: no command, unknown command, unknown kind,
  missing `--kind` where required, option that does not apply to the command, `record --kind retro`
  without `--tickets` or `--report`, `--n` not a positive integer, report path absolute or with `..`.
Then implement `MaintCli` (pattern of `FlowCli`: `parse_args` raising `LaunchError` → usage exit 2;
`execute`; `main` catching `MaintError`, `FlowError`, `LaunchError`, `OSError` → exit 1; root via
`TicketProject.find_root`, config via `read_config` (no `ensure_config` on read-only commands
`due`, `corpus`, `status`), base via `TicketProject.resolve_base(ticket={}, config=config)`, state
dir via `GitCommonDir(...).join("gated-dev", "maint")`, `pr_state` via
`gh_run("gh", ["pr", "view", url, "--json", "state"], cwd=root)`), the entry stub
`scripts/maint.py` (copy of `scripts/flow.py` importing `gated_dev.maint.maint_cli`), register the
stub in `EntryStubs.STUBS` and `Entrypoints.maint()`, and add `scripts/maint` to the ruff
per-file-ignores list of entry stubs in `pyproject.toml`.

Files: `GD/scripts/gated_dev/maint/maint_cli.py` (new), `GD/scripts/maint.py` (new), `GD/tests/gd_testkit/entry_stubs.py`, `GD/tests/gd_testkit/entrypoints.py`, `GD/tests/test_maint_cli.py` (new), `pyproject.toml`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_maint_cli.py plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py` passes; `uv run ruff check .` clean.

### Step 7: Session command with a prompt other than `/ticket`

Test first (in `tests/test_launch_units.py`): `TerminalCommands.build_shell_command(cwd=..., key="maint-retro", prompt="/ticket-retro", summary="retro 3", model="opus")` gives
`cd '<cwd>' && TICKET_FLOW_KEY=maint-retro claude --model opus --name "maint-retro · retro 3" "/ticket-retro"`
(with `--remote-control "<title>"` when asked); a prompt that is not `/` + `[a-z][a-z0-9-]*`
(spaces, quotes, `$`, no slash) raises `LaunchError`; a prompt together with non-empty `args` raises;
without `prompt` every existing command is unchanged. `TicketLauncher.launch_tab(..., prompt=...)`
puts that command into the Orca `terminal create` and the iTerm2 AppleScript.
Then add the keyword `prompt: str | None = None` to `TerminalCommands.build_shell_command` and
`TicketLauncher.launch_tab` (passed through).

Files: `GD/scripts/gated_dev/launch/terminal_commands.py`, `GD/scripts/gated_dev/launch/ticket_launcher.py`, `GD/tests/test_launch_units.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_launch_cli.py` passes.

### Step 8: `launch.py --maint KIND`

Test first: add `tests/test_maint_launch.py` (subprocess through `LaunchProject`, real git with a
bare origin, fake `orca` and `osascript`; no `gh` on PATH):
- `--maint retro --dry-run` outside Orca and iTerm2: exit 0, prints worktree
  `<root>/.claude/worktrees/maint-retro-1`, branch `maint/retro-1`, model `opus`, command containing
  `TICKET_FLOW_KEY=maint-retro` and `"/ticket-retro"`; no worktree added, no state file under
  `.git/gated-dev/maint/`, no `FETCH_HEAD`, no `orca`/`osascript` call. `--maint claude-md --dry-run`
  gives `maint/claude-md-<YYYY-MM-DD>` and model `sonnet`; `models.claudeMd` in the config is used.
- without `--dry-run` outside Orca and iTerm2: exit 1 with the ticket message
  ("open sessions from Orca or iTerm2 ...").
- Orca, repo registered: fetches `origin <base>`, `orca worktree create` with `--branch maint/retro-1`,
  `--base-branch origin/main`, terminal created in that worktree with the command; state records
  `launchedAt`, `branch`, `worktree`, `baseCommit` (= `origin/main` head).
- iTerm2 (or Orca with an unregistered repo): `git worktree add --no-track -b maint/retro-1
  <root>/.claude/worktrees/maint-retro-1 origin/main` really creates the worktree,
  `/.claude/worktrees/` is in `.git/info/exclude`, one `osascript` call with the command.
- a second `--maint retro` while the first is recorded running exits 1 and calls no `orca`/`osascript`
  and adds no worktree; a `claude-md` launch is not blocked by it.
- an existing branch `maint/retro-1` (local or on origin) gives `maint/retro-1-2`.
- `remoteControl` from the config and `--no-remote-control` reach the command.
- usage (exit 2): `--maint` without a value, unknown kind, `--maint` with a ticket key, `--all`,
  `--mode`, `--resume`, `--auto-approve`, `--auto-merge` or `--ensure-config`.
Then implement `MaintLauncher` and wire `--maint KIND` into `LaunchCli` (parse, usage text,
dispatch, a short text description of the result like `describe`). Real launch order: refuse if
blocked (`DueCheck.blocked`) → `git fetch origin <base>` → `baseCommit` → id (`retro`: next
number of the log on `origin/<base>`; `claude-md`: UTC date of the clock) with `-2`, `-3`... when the
branch exists → worktree (Orca: `OrcaWorktrees.create_orca_worktree(key="maint",
ticket={"title": f"{kind}-{id}", "file": None}, ...)`; otherwise `git worktree add` as above after
adding `/.claude/worktrees/` to the exclude file through `TicketProject._exclude`, and copy
`.claude/settings.local.json` when present) → `TicketLauncher.launch_tab(key=f"maint-{kind}",
prompt=<kind command>, summary=f"{kind} {id}", model=<models key>, ...)` → `record_launch` and save,
all under the state lock. A dry run takes no lock, runs only read-only git/orca commands
(`rev-parse`, `for-each-ref`, `show`, `ls-tree`, `symbolic-ref`, `worktree list`, `orca repo show`)
and writes nothing.

Files: `GD/scripts/gated_dev/maint/maint_launcher.py` (new), `GD/scripts/gated_dev/launch/launch_cli.py`, `GD/tests/test_maint_launch.py` (new)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_maint_launch.py plugins/gated-dev-simple-workflow/tests/test_launch_cli.py plugins/gated-dev-simple-workflow/tests/test_launch_units.py` passes.

### Step 9: Documentation

- New `GD/skills/ticket/references/maintenance.md`: purpose (shared base of the retrospective and the
  CLAUDE.md review, no scheduler), kinds table (`retro` → `/ticket-retro`, `models.retro`; `claude-md`
  → `/claude-md-review`, `models.claudeMd`; commands arrive with later releases), the committed log
  (path, shape, written only by `record` in a maintenance worktree, read from `origin/<base>`), the
  local state (path in the git common dir, fields, lock, 48-hour stale limit, `failed` does not move
  the window), due rules, the corpus (what counts as a completed ticket, files listed, windows; the
  caller runs `git fetch origin <base>` first), every `maint.py` command with options and output, the
  launch (`launch.py --maint KIND`, branch `maint/<kind>-<id>`, worktree, `TICKET_FLOW_KEY`,
  remote control, refusal while running or PR open), cleanup (the session removes its own worktree
  after delivery, only when clean; `maint.py` never does), and scheduling (D4: default is the local
  due check when `/ticket` or `/ticket-flow` starts, wired by later tickets; a cloud schedule or a CI
  cron job are documented options that run `maint.py due` and launch on `due: true`). Start
  scripts only as `bash scripts/run.sh ...` (`tests/test_run_sh.py`).
- `GD/skills/ticket/references/config.md`: example and table rows for `retro`, `claudeMd`,
  `models.retro`, `models.claudeMd` (haiku refused); note that unlike `tracker` and `flow` the
  sub-keys of `retro` and `claudeMd` are added with their defaults; link `maintenance.md`.
- `GD/README.md`: components table row for `scripts/maint.py`; a short "Maintenance sessions"
  section with `launch.py --maint` examples in the launching section; the configuration paragraph
  for the new keys; a "Design decisions and history" entry "Maintenance base (1.4.0, December 2026)"
  (why a deterministic due check, committed log plus local state, read from `origin/<base>`,
  D1-D4 as answered, interpretations I1-I8).
- Repo `CLAUDE.md`: in the plugin table and the `gated-dev-simple-workflow` bullets, mention the
  maintenance CLI (`scripts/maint.py` + `scripts/gated_dev/maint/`, `launch.py --maint`, reference
  `skills/ticket/references/maintenance.md`), one line each.

Files: `GD/skills/ticket/references/maintenance.md` (new), `GD/skills/ticket/references/config.md`, `GD/README.md`, `CLAUDE.md`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_run_sh.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py plugins/gated-dev-simple-workflow/tests/test_agent_guidance.py plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py` passes; the new and changed docs name no real project, ticket key, branch or MCP server (public repo hygiene in CLAUDE.md).

### Step 10: Version bump

Read the current values from the base branch first
(`git show origin/WF-2/committed-run-record-run-json-per-ticket:plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json`
and `...:.claude-plugin/marketplace.json`; expected 1.3.0 and metadata 1.4.0) and bump the minor
version from there: plugin `1.4.0` in `plugin.json` and the catalog entry, `metadata.version` `1.5.0`.
Add one sentence on maintenance sessions (due check, ticket corpus, launch and log for the
retrospective and the CLAUDE.md review) to the description, identical in both files.

Files: `GD/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`
Check: `claude plugin validate .` and `jq . .claude-plugin/marketplace.json` succeed; the two descriptions and versions are equal (`jq -r '.plugins[] | select(.name=="gated-dev-simple-workflow") | .version, .description' .claude-plugin/marketplace.json` vs `jq -r '.version, .description' plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json`).

## Tasks

### Task T1: Shared state file, kinds and config

Steps: 1, 2
Read first: `GD/scripts/gated_dev/flow/flow_cli.py` (how `FlowState` is used), `GD/tests/test_flow_units.py` (lock and state tests that must stay green), `GD/scripts/gated_dev/launch/config_fill.py`, `GD/tests/test_launch_units.py` (config tests around `test_config_template_lists_every_key_with_the_defaults`), `GD/scripts/gated_dev/launch/launch_naming.py`
Provides:
- `gated_dev/locked_state_file.py`: `class LockedStateFile` with `__init__(self, path: Path, *, lock_path: Path, error: type[Exception], busy: str, is_alive: Callable[[int], bool] = LockedStateFile._default_is_alive)`; `busy` is a format string with `{pid}` and `{lock}`. Methods: `read(self) -> Any | None` (None when the file is missing; raises `error("cannot read <path>: ...")`), `write(self, data: Mapping) -> None` (mkdir parents, `json.dumps(indent=2)` + newline to `<name>.<pid>.tmp`, `os.replace`; raises `error("cannot write ...")`), `acquire(self, pid: int | None = None) -> None`, `release(self) -> None`, `locked(self)` context manager (acquire/release). Static helpers moved here, still reachable on `FlowState` under the same names: `_default_now() -> datetime` (UTC), `_default_is_alive(pid: int) -> bool`, `iso(moment: datetime) -> str` (`2026-11-22T09:00:00Z`).
- `gated_dev/git_common_dir.py`: `class GitCommonDir` with `__init__(self, root: str | Path, run: ProcessRunner.Run, error: type[Exception])` and `join(self, *parts: str) -> Path` (absolute `<git common dir>/<parts>`).
- `gated_dev/maint/maint_error.py`: `class MaintError(Exception)`.
- `gated_dev/maint/maint_kinds.py`: `class MaintKinds`; `TABLE: ClassVar[dict[str, dict]]` = `{"retro": {"configKey": "retro", "logKey": "retro", "modelKey": "retro", "command": "/ticket-retro", "id": "number", "defaults": {"enabled": True, "every": 10, "autoApply": True}}, "claude-md": {"configKey": "claudeMd", "logKey": "claudeMd", "modelKey": "claudeMd", "command": "/claude-md-review", "id": "date", "defaults": {"enabled": True, "everyDays": 7, "delivery": "pr", "files": None}}}`; `MODEL_DEFAULTS = {"retro": "opus", "claudeMd": "sonnet"}`; `__init__(self, table: Mapping[str, Mapping] | None = None)`; `names(self) -> tuple[str, ...]`; `spec(self, kind: str) -> dict` (raises `MaintError("unknown kind ...; use retro or claude-md")`); `config_key`, `log_key`, `model_key`, `command` (each `(self, kind) -> str`); `settings(self, kind, config: Mapping) -> dict` (the kind's normalised config section).
- `gated_dev/maint/maint_settings.py`: `class MaintSettings` with `__init__(self, file: Path)` and `read(self, raw: Mapping) -> dict` returning `{"retro": {...}, "claudeMd": {...}}` merged over the defaults; raises `LaunchError("<file>: retro.every must be a positive integer")` style messages.
- `TicketProject.read_config()` returns also `"retro"` and `"claudeMd"` (normalised dicts); `config["models"]` has `"retro"` and `"claudeMd"`; `TicketProject.MODEL_DEFAULTS` includes them; `templates/config.json` holds both sections.
Tier: workhorse - two commit-sized steps with exact contracts; the `FlowState` refactor is guarded by the existing flow tests.

### Task T2: Log, local state and ticket corpus

Steps: 3, 4
Read first: `GD/scripts/gated_dev/locked_state_file.py`, `GD/scripts/gated_dev/maint/maint_kinds.py`, `GD/scripts/gated_dev/process_runner.py`, `GD/tests/gd_testkit/git_repo.py`, `GD/tests/gd_testkit/flow_clock.py`, `GD/tests/gd_testkit/run_record_repo.py` (helper style)
Provides:
- `gated_dev/maint/maint_log.py`: `class MaintLog`; `VERSION = 1`; `RELATIVE_PATH = "maint/log.json"` (under `workflowDir`); `__init__(self, text: str | None, *, source: str, kinds: MaintKinds)` (None = no file = empty log; raises `MaintError("<source>: ...")`); `entries(self, kind) -> list[dict]`; `last(self, kind) -> dict | None`; `next_number(self, kind) -> int`; `append(self, kind, entry: Mapping) -> None` (validated); `text(self) -> str`. Entry fields: every kind `at` (ISO string), `baseCommit` (hex 7-40), `report` (relative path); `retro` also `n` (int >= 1) and `tickets` (list of str); `claudeMd` also `changed` (list of str).
- `gated_dev/maint/maint_state.py`: `class MaintState`; `VERSION = 1`, `STALE_HOURS = 48`, `OUTCOMES = ("delivered", "no-change", "failed")`; `__init__(self, *, directory: Path, now: Callable[[], datetime] = LockedStateFile._default_now, is_alive: Callable[[int], bool] = LockedStateFile._default_is_alive)`; `path` (`<directory>/state.json`), `lock_path` (`<directory>/state.lock`); `load(self) -> bool`; `save(self) -> None`; `transaction(self)` context manager yielding `load()`; `kind(self, kind) -> dict` with keys `launch` (`{launchedAt, branch, worktree, baseCommit}` or None), `finished` (`{finishedAt, baseCommit, outcome}` or None), `covered` (`{finishedAt, baseCommit}` or None), `prUrl` (str or None); `record_launch(self, kind, *, branch: str, worktree: str, base_commit: str) -> None` (clears `prUrl`); `record_finish(self, kind, *, outcome: str, base_commit: str) -> None`; `set_pr(self, kind, url: str) -> None`; `running(self, kind) -> dict | None`; `stale_launch(self, kind) -> dict | None`. File: `{"version": 1, "updatedAt": ..., "kinds": {<kind>: {...}}}`. Directory in callers: `GitCommonDir(root, run, MaintError).join("gated-dev", "maint")`.
- `gated_dev/maint/base_branch.py`: `class BaseBranch` with `__init__(self, root: str | Path, run: ProcessRunner.Run, name: str)`; `ref` property (`origin/<name>`); `head(self) -> str`; `show(self, path: str) -> str | None`; `commit_exists(self, sha: str) -> bool`; `is_ancestor(self, commit: str, of: str) -> bool`; `branch_exists(self, branch: str) -> bool` (local `refs/heads/` or `refs/remotes/origin/`); plus the `git log`/`ls-tree` reads `TicketCorpus` needs.
- `gated_dev/maint/ticket_corpus.py`: `class TicketCorpus`; `FILES = ("ticket.md", "spec.md", "design.md", "plan.md", "decisions.md", "dev-report.md", "review.md", "run.json")` plus `pr-feedback-*.md`; `__init__(self, base: BaseBranch, tickets_dir: str)`; `tickets(self, *, from_commit: str | None = None, to: str | None = None, since: datetime | None = None) -> list[dict]`, each `{"key": str, "commit": str, "committedAt": str, "files": [repo-relative paths]}`, oldest first, one entry per key (the newest commit in the range that added its `run.json`); files from `git ls-tree` of `to` (default `origin/<base>`).
- `gd_testkit/maint_repo.py`: `class MaintRepo` with `__init__(self, tmp: Path, *, config: dict | None = None)` (repo `root` with bare origin, branch `main`, optional config file), `run(self, file: str, argv: list[str]) -> CompletedRun` (real process with `GitRepo.git_env`, raises `LaunchError` on failure like `ProcessRunner.default_run`), `add_ticket(self, key: str, files: Sequence[str] = ("ticket.md", "run.json"), *, at: datetime | None = None, push: bool = True) -> str` (commit sha), `head(self) -> str` (`origin/main`), `git(self, *args) -> str`.
Tier: workhorse - self-contained classes with tests; git range and date handling is specified in detail.

### Task T3: Due check and `maint.py`

Steps: 5, 6
Read first: `GD/scripts/gated_dev/flow/flow_cli.py` (CLI pattern to follow), `GD/scripts/flow.py` (stub to copy), `GD/scripts/gated_dev/maint/maint_kinds.py`, `GD/scripts/gated_dev/maint/maint_log.py`, `GD/scripts/gated_dev/maint/maint_state.py`, `GD/scripts/gated_dev/maint/ticket_corpus.py`, `GD/scripts/gated_dev/maint/base_branch.py`, `GD/tests/gd_testkit/maint_repo.py`, `GD/tests/gd_testkit/entry_stubs.py`, `GD/tests/gd_testkit/entrypoints.py`
Provides:
- `gated_dev/maint/due_check.py`: `class DueCheck` with `__init__(self, *, kinds: MaintKinds, config: Mapping, log: MaintLog, state: MaintState, corpus: TicketCorpus, now: Callable[[], datetime], pr_state: Callable[[str], str | None], err: Callable[[str], None])`; `check(self, kind) -> dict` (`{"kind", "due", "reason", "enabled", "running", "prOpen", ...}` plus `tickets`, `every`, `since` for retro, `lastAt`, `ageDays`, `everyDays` for claude-md); `blocked(self, kind) -> str | None` (reason when a launch is running or its PR is open; uses only state and `pr_state`); `window(self, kind) -> dict` (`{"from": sha | None}` or `{"since": iso}`).
- `gated_dev/maint/maint_cli.py`: `class MaintCli` with `main(argv=None, *, env=None, run=ProcessRunner.default_run, gh_run=PrClient.default_run, now=LockedStateFile._default_now, is_alive=LockedStateFile._default_is_alive, out=None, err=None) -> int`, and module-level `main()`. Commands: `due [--kind K]`, `corpus --kind K [--from SHA] [--to SHA]`, `record --kind K --report PATH [--tickets K1,K2] [--n N] [--changed P1,P2] [--base-commit SHA]`, `finish --kind K --outcome no-change|failed [--base-commit SHA]`, `pr --kind K --url URL`, `status`; all take `--cwd DIR`. JSON lines on stdout, diagnostics on stderr, exit 0 / 1 (`{"outcome": "error", "message": ...}`) / 2 (`{"outcome": "usage", "message": ...}`).
- `scripts/maint.py` started as `bash scripts/run.sh scripts/maint.py <command> ...`; `Entrypoints.maint() -> list[str]`.
Tier: workhorse - the due rules and CLI shape are fully specified and follow `FlowCli`.

### Task T4: Maintenance launch

Steps: 7, 8
Read first: `GD/scripts/gated_dev/launch/launch_cli.py`, `GD/scripts/gated_dev/launch/ticket_launcher.py`, `GD/scripts/gated_dev/launch/orca_worktrees.py`, `GD/scripts/gated_dev/launch/terminal_commands.py`, `GD/scripts/gated_dev/launch/ticket_project.py` (`resolve_base`, `_exclude`, `find_root`), `GD/scripts/gated_dev/maint/due_check.py`, `GD/scripts/gated_dev/maint/maint_cli.py` (how it builds `DueCheck`), `GD/tests/gd_testkit/launch_project.py`, `GD/tests/test_launch_cli.py` (fixtures `demo`, `ORCA`, `ITERM`)
Provides:
- `TerminalCommands.build_shell_command(..., prompt: str | None = None)` and `TicketLauncher.launch_tab(..., prompt: str | None = None)`: with `prompt` the session runs that slash command instead of `/ticket KEY args`.
- `gated_dev/maint/maint_launcher.py`: `class MaintLauncher` with `__init__(self, *, root: str, config: Mapping, env: Mapping[str, str], run: ProcessRunner.Run, gh_run: Callable[..., str], now: Callable[[], datetime], is_alive: Callable[[int], bool], log: Callable[[str], None], kinds: MaintKinds | None = None)` and `launch(self, kind: str, *, remote_control: bool, dry_run: bool) -> dict` returning `{kind, host, base, baseCommit, branch, worktree, model, command, title, flowKey, launched, note}`.
- `launch.py --maint KIND [--dry-run] [--[no-]remote-control] [--cwd DIR]`.
Tier: godzilla - cross-cutting launcher change (Orca, iTerm2, git worktrees, state lock, refusal rules) with subprocess tests against fake hosts.

### Task T5: Docs and release

Steps: 9, 10
Read first: `GD/skills/ticket/references/flow.md` (style of a reference doc), `GD/scripts/gated_dev/maint/maint_cli.py` (USAGE text), `GD/scripts/gated_dev/launch/launch_cli.py` (USAGE text), `GD/skills/ticket/references/config.md`, `GD/README.md` sections "Configuration", "Launching several tickets", "Design decisions and history", `CLAUDE.md`
Provides: None
Tier: workhorse - documentation and version bump; heavy mode sets the floor.

## Gated operations

None

## Verification

Run from the worktree root:

```bash
uv sync
env -u TYPESAFE_API_KEY uv run pytest --deselect plugins/gated-dev-simple-workflow/tests/test_flow_wait.py
uv run ruff check .
claude plugin validate .
jq . .claude-plugin/marketplace.json
```

Known issue #41: `plugins/gated-dev-simple-workflow/tests/test_flow_wait.py` fails in any linked
worktree (test helper bug, not this ticket's; do not fix it). After the commits, run it on its own in
a fresh clone of the ticket branch in a temp dir outside the repo (the scratch space of the harness):

```bash
git clone --quiet --branch WF-3/maintenance-sessions-due-check-ticket-co <worktree root> <scratch>/wf3-clone
cd <scratch>/wf3-clone && uv sync && env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_wait.py
```

Passing there: record it in `dev-report.md` as a warning with #41 (it goes under the PR's skipped
checks). Failing there: stop and report it (`NEEDS_DECISION`). Do not delete the clone directory
with a shell command.

## Risks

- `FlowState` refactor (step 1) could change `/ticket-flow` behaviour or messages: public API and
  messages stay; the existing flow unit, file and skill tests run in step 1's check before anything
  builds on it.
- Import cycle `ticket_project` → `maint_settings` → launch modules: `MaintSettings` imports only
  `MaintKinds`, `LaunchError` and the standard library; `maint_launcher` imports the launch modules,
  not the other way round (`launch_cli` imports `maint_launcher` only).
- A stale local `origin/<base>` makes `due`/`corpus` lag: documented (callers fetch first); the
  launcher fetches before it records `baseCommit`.
- Date-window tests can be flaky with real clocks: commit dates are set through
  `GIT_COMMITTER_DATE`/`GIT_AUTHOR_DATE` and the clock is injected; subprocess launch tests assert
  only the date pattern for `claude-md`.
- Tests touching the developer's repo or real tools: every test uses `tmp_path` repositories,
  `GitRepo.git_env` and fake `orca`/`osascript`/`gh`; `gh` is injected in-process and absent from
  the subprocess PATH (only called when a `prUrl` is set).
- Interpretations I1-I8 may not be what WF-5/WF-6 expect: they are documented in `maintenance.md`
  and the README design-decisions entry, and the kind table, `window` and `blocked` give those
  tickets one place to adjust.
- Public repo hygiene: fictional keys (`PROJ-1`), hosts (`example.com`) and names only; step 9's check
  reviews the docs for leaks; `tests/test_no_named_mcp.py` runs in the full suite.
- Version drift with the base branch: step 10 reads the values from `origin/<base>` before bumping.
- #41 in linked worktrees: handled as described under Verification, never fixed here.

## Dev tier

godzilla - 10 steps over 5 tasks touching shared flow state code, config validation, a new CLI with git range and date logic, and the launcher for Orca and iTerm2 with state locking; T4 needs godzilla, the others workhorse, and the final verification spans the whole plugin.
