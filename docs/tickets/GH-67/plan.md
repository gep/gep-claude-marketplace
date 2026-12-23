# Plan GH-67: ticket-flow watches the ticket source for new ready tickets

Paths are relative to `plugins/gated-dev-simple-workflow/` (`GD`) unless they start with `<repo>/`. "AC n" is acceptance criterion n of `spec.md`.

Conventions for every step: Python as classes with instance methods, one class per file named after it (test files hold at most one helper class; shared helpers go to `tests/gd_testkit/`), no version numbers, no named MCP servers, made-up keys (`PROJ-1`, `T-9`) and repos (`acme/web`). Write the tests first. Each step ends green on its `Check:` and on `uv run ruff check .`, and is one commit.

## Mode

keep

## Steps

### Step 1: Read ticket files from `origin/<base>`

New class `OriginTickets`: the ticket files of the base branch as last fetched, read from git objects only.

- `scripts/gated_dev/launch/origin_tickets.py`, `OriginTickets(project: TicketProject, config: Mapping)`. It builds a `BaseBranch(project.root, project.run, name)` (`gated_dev/maint/base_branch.py`, reused) with `name = project.resolve_base(ticket={}, config=config)` (config `baseBranch`, else the remote default branch, else `main`). To avoid an import cycle, `ticket_project.py` does not import this module.
  - `ref -> str`: `origin/<base>`.
  - `fetch() -> None`: does nothing when `git remote get-url origin` fails (no `origin`); otherwise `git -C <root> fetch origin <base>`; a failure raises `LaunchError`.
  - `keys() -> list[str]`: sorted directory names `<KEY>` with exactly `<ticketsDir>/<KEY>/ticket.md` in the tree of the head, filtered with `LaunchNaming.is_safe_key` and `config["keyPattern"].search`, as in `TicketProject.list_ticket_keys`. A missing ref gives `[]`.
  - `read(key) -> str | None`: the text, or None (no ref, no file).
  - `location(key) -> str`: `origin/<base>:<ticketsDir>/<KEY>/ticket.md`.
  - `MaintError` and `LaunchError` of a missing ref mean "nothing there" in `keys` and `read`. Normalise `ticketsDir` (`docs/tickets/`, `./docs/tickets`) before it is used as a git path.
- `TicketProject`: move the title and `base:` checks of `read_ticket` to a public `parse_ticket(*, key, text) -> {"title", "base"}`; `read_ticket` calls it and returns the same as today. `list_ticket_keys` does not change (`/launch --all` stays on the main checkout).
- Tests in a new `tests/test_origin_tickets.py` with real git (`GitRepo.init_repo(path, origin=...)`; push the ticket from a second clone): `keys`/`read` see a ticket only after `fetch`; config `baseBranch` is respected; unsafe keys and nested files are left out; no `origin` remote gives `[]`, None and a silent `fetch`; an unknown base makes `fetch` raise; HEAD, `git status --porcelain` and the files of the main checkout are the same before and after.

Files: `scripts/gated_dev/launch/origin_tickets.py` (new), `scripts/gated_dev/launch/ticket_project.py`, `tests/test_origin_tickets.py` (new)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_origin_tickets.py plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py`

### Step 2: `flow.py candidates` lists tickets that exist only on `origin/<base>`

- `FileCandidates(project, *, auto_merged, origin: OriginTickets | None = None)`. `list(...)` takes the union of `project.list_ticket_keys` and `origin.keys()`. A key whose file is in the main checkout is read there, also when origin differs (AC 18); any other key is parsed from `origin.read(key)`. Rank, `blockedBy`, `status`, `parent`, runs and branches apply to both alike, and a blocker on origin counts as a ticket file.
- Entries get a new field `originFile`: `origin.location(key)` for an origin-only ticket (its `file` is then null), otherwise null.
- A file that is not UTF-8 is "unreadable" like an `OSError` (catch `ValueError` too), so one bad file cannot end the wait of step 6.
- Add `ready_keys(*, parent, config, state) -> list[str]` (keys with `ready` true, in pick order); step 6 uses it.
- `FlowCli._candidates`: build `OriginTickets`, call `fetch()`, and turn a `LaunchError` into one stderr line `warning: git fetch origin <base> failed (<message on one line>); using the last fetched origin/<base>` (as in `MaintCli._fetch`), then list. It still writes no flow state.
- Tests: move the helper class `Repo` of `tests/test_flow_files.py` to `tests/gd_testkit/file_flow_repo.py` as `FileFlowRepo`. Add `origin_ticket(key, ...)` (visible only after the fake `fetch`), a `fetch_fails` flag, a list of git calls, a kept `err` list, and answers for `remote get-url`, `fetch`, `rev-parse`, `ls-tree` and `show`. Its `cli` takes an optional `FlowClock` for `sleep`/`now` (step 6 needs it). New cases: origin-only ticket listed with rank, parent, `blockedBy`, `status: done` and an existing `<KEY>/*` branch; main checkout copy wins; failed fetch is a warning and the last fetched refs are used; no `origin` gives today's result.

Files: `scripts/gated_dev/flow/file_candidates.py`, `scripts/gated_dev/flow/flow_cli.py`, `tests/gd_testkit/file_flow_repo.py` (new), `tests/test_flow_files.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_files.py plugins/gated-dev-simple-workflow/tests/test_flow_wait.py plugins/gated-dev-simple-workflow/tests/test_github_flow.py`

### Step 3: The launcher starts a ticket from `origin/<base>`

- `TicketLauncher.launch_ticket`: when the main checkout has no `ticket.md` and no `tracker` is configured, read `OriginTickets(...).read(key)` first, before the `orchestratorRules` intake branch. When found, the ticket is `{"file": None, "text": text, **project.parse_ticket(key=key, text=text)}` and goes the normal way (title, `base:`, Orca worktree or main checkout). The launcher does not fetch for this read: `candidates` has fetched, and a dry run must stay read-only. Not found: today's behaviour and the error `no ticket file at <path>`, extended with ` (nor on origin/<base> as last fetched)`. Update the docstring (the read-only git commands of a dry run) and the comment above that block. With a tracker nothing changes.
- `OrcaWorktrees.create_orca_worktree`: when the worktree has no `ticket.md` and the ticket has `text`, write it there (same `OSError` handling as `copy`). This covers a ticket whose `base:` names another branch.
- `LaunchCli.USAGE` and the docstring: `KEY...` tickets are read from the main checkout, else from `origin/<base>` as last fetched; `--all` still lists the main checkout only. One sentence in `skills/launch/SKILL.md` says the same.
- Tests in `tests/test_launch_cli.py` (real git, fake `orca`): origin-only ticket launched on Orca (title in branch and tab, `base:` in `--base-branch`, `ticket.md` written to the worktree, main checkout's `git status` and HEAD unchanged); the same with `--dry-run`; iTerm opens the main checkout with the title; `orchestratorRules` set and the ticket on origin goes the normal way; `--all` does not list it. One `flow.py launch --dry-run` case in `tests/test_flow_files.py`.

Files: `scripts/gated_dev/launch/ticket_launcher.py`, `scripts/gated_dev/launch/orca_worktrees.py`, `scripts/gated_dev/launch/launch_cli.py`, `skills/launch/SKILL.md`, `tests/test_launch_cli.py`, `tests/test_flow_files.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_launch_cli.py plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_flow_files.py`

### Step 4: Config keys `flow.sourcePollSeconds` and `flow.watchNew`

- `TicketProject.FLOW_KEYS` and `FLOW_DEFAULTS`: `sourcePollSeconds` 300, `watchNew` False. In `_read_flow`, after the `pollSeconds` check:
  - key left out: `max(300, pollSeconds)`;
  - otherwise an integer (no bool) from 60 to 3600, else `flow.sourcePollSeconds must be an integer from 60 to 3600`;
  - below `pollSeconds`: `flow.sourcePollSeconds must not be below flow.pollSeconds (<n>)`;
  - `watchNew` not a boolean: `flow.watchNew must be true or false`. An explicit null is an error for both, as for `max`.
- `templates/config.json` keeps `"flow": null`, so the template test needs no change.
- Tests in `tests/test_launch_units.py`: `FLOW_DEFAULTS`, the full override, the raised default (`pollSeconds: 600` gives 600), and invalid values (59, 3601, 60.5, true, "300", null, 60 with `pollSeconds` 120, `watchNew` "yes", 1).
- `references/config.md`, "Flow": both keys in the JSON example and the table, with bounds, default, the "raised to `pollSeconds`" rule, that the check runs only while a slot is free, that each check costs a driver turn in a Jira flow, and that `--watch` turns `watchNew` on for one run.

Files: `scripts/gated_dev/launch/ticket_project.py`, `skills/ticket/references/config.md`, `tests/test_launch_units.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_github_docs.py`

### Step 5: Flow state remembers seen keys and idleness; new command `flow.py pass`

- `FlowState` gets two fields, both in `to_dict`; `VERSION` stays 1:
  - `seen: dict[str, dict]`, key → `{"at", "by": "reported" | "passed", "reason"}`. Missing in an old file: `{}`. Not an object of objects: `FlowError`, like invalid `tickets`.
  - `idle_reported: bool` (JSON `idleReported`): no change to "nothing running or in review" is waiting to be reported. New flow: True. Missing in an old file: True unless a ticket is `launched`. `add_launched` sets it to False.
  - `mark_seen(key, *, by, reason="")`; a later `passed` replaces a `reported`, never the other way round.
  - `retry(key)`: False for a `launched` or `merged` ticket (nothing changes); otherwise forgets the key in `tickets` and in `seen`, and is True when it was in either.
- `FlowCli`: command `pass --parent P KEY... [--reason TEXT]` (one or more keys). It refuses a key that is in `tickets` (`FlowError`, nothing saved), marks each key `passed` in one transaction (creates the state file when there is none) and prints `{"command": "pass", "parent", "keys", "ok": true}`. The key checks of `skip` apply (GitHub: `GH-<n>` only). `status` prints `seen`. The error text of `retry` becomes `<KEY> is not skipped, aborted or passed over in the flow of <PARENT>`; update the assertion `not skipped or aborted` in `tests/test_flow_wait.py` with it.
- `seen` is never read by `candidates` or `launch`: it suppresses wake-ups only (AC 6).
- `skills/ticket-flow/SKILL.md`, only what the command needs (the doc tests compare the documented commands with `COMMANDS`): add `pass` to the "Only the commands ... exist" rule, and to section 2 step 2: record each ready ticket the judgement step dropped with `bash ".../run.sh" ".../flow.py" pass --parent 'PARENT' KEY --reason '<why>'` (not with `--dry-run`). It only stops wake-ups for that ticket; the next pick considers it again. Section 2 step 5: a failed launch is recorded the same way (`--reason 'launch failed: ...'`), so a timer never retries it.
- Tests: `tests/test_flow_units.py` (round trip, old file with and without a launched ticket, invalid `seen`, `retry` per status and for a seen key), `tests/test_flow_wait.py` (CLI `pass`, `status`, usage errors), `tests/test_flow_files.py` (a passed key is still ready in `candidates`), `tests/test_flow_skill.py` (`pass` takes a key).

Files: `scripts/gated_dev/flow/flow_state.py`, `scripts/gated_dev/flow/flow_cli.py`, `skills/ticket-flow/SKILL.md`, `tests/test_flow_units.py`, `tests/test_flow_wait.py`, `tests/test_flow_files.py`, `tests/test_flow_skill.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_units.py plugins/gated-dev-simple-workflow/tests/test_flow_wait.py plugins/gated-dev-simple-workflow/tests/test_flow_files.py plugins/gated-dev-simple-workflow/tests/test_flow_skill.py plugins/gated-dev-simple-workflow/tests/test_github_skill.py`

### Step 6: Source check in the wait: `new-ready` and `idle-check`

- New `scripts/gated_dev/flow/source_watch.py`, `SourceWatch(ready: Callable[[FlowState], list[str]] | None, *, seconds, started: datetime, log)`. `ready` None means the source cannot be read from Python (Jira). `check(state) -> dict | None`:
  1. None when `FlowObserver.free_slots(state)` is 0 (no source call, timer untouched) or fewer than `seconds` have passed since the last check (`started` at first). Otherwise the timer restarts now, also when the check then fails.
  2. Jira: `{"outcome": "idle-check", "tickets": []}`.
  3. Otherwise call `ready(state)`, without the state lock because it uses the network. Then in `state.transaction()` keep the keys that are in neither `state.tickets` nor `state.seen` of the reloaded state, `mark_seen(by="reported")`, save, and return `{"outcome": "new-ready", "tickets": [{"key": ...}, ...]}`; None when no key is left. Only keys go out, never a title.
  4. `FlowError`, `LaunchError`, `MaintError`, `RuntimeError`, `OSError` and `ValueError` count as a failed check: log `source check failed (n/5): <message>`; `MAX_FAILURES = 5` in a row give `{"outcome": "error", "message": ...}`. A good check resets this counter; run polls never touch it.
- `FlowWaiter(observer, *, sleep, log, source: SourceWatch | None = None)`; None keeps today's behaviour, so existing waiter tests need no source. In `wait`, after `_poll` found no outcome, the state lock is released and the poll-failure limit is checked, call `source.check(state)` and return its outcome through `_done`. So `slot-free`, `lost-watch`, `merged-orphan` and `stale` win, and a due source check that they pre-empt starts over with the next wait.
- `FlowCli._wait` builds the `SourceWatch` with `seconds = max(sourcePollSeconds, pollSeconds)` (a `--poll-seconds` flag can exceed the config) and `ready`:
  - file flow: `OriginTickets.fetch()` (a failure is a failed check, unlike in `candidates`), then `FileCandidates.ready_keys`;
  - GitHub flow: `GithubCandidates.ready_keys(flow_set=, config=, state=)` (new, same meaning as in step 2) on a fresh `self._github(project)` per check, so a renamed label or milestone is not served from a cache;
  - Jira: None.
  `_wait` needs `project` and `flow_set` as arguments. `DEFAULTS` gets `sourcePollSeconds: 300`; `EXIT` gets `new-ready` and `idle-check` (0).
- Tests in a new `tests/test_flow_source.py`; give `GithubFlowRepo.cli` an optional `FlowClock`. Cases: AC 1 (the fetch precedes the read), AC 2 (blocker merged from review, `Ticket-Merge:` on origin, GitHub blocker closed), AC 3 (untrusted author and foreign issue absent from stdout and stderr; the fake `gh` asserts GET), AC 4 (full slots make no call; state, run, branch and seen keys are not reported), AC 5 (restart; `pass` before the first wait), AC 6, AC 7, AC 8 (counts of fetches and run polls), AC 9 (`idle-check` time, no `gh` call; none with full slots), AC 10 (five failures with good run polls between them; one failure goes on), a held lock while recording is a failed check and the key is reported later.

Files: `scripts/gated_dev/flow/source_watch.py` (new), `scripts/gated_dev/flow/flow_waiter.py`, `scripts/gated_dev/flow/github_candidates.py`, `scripts/gated_dev/flow/flow_cli.py`, `tests/gd_testkit/github_flow_repo.py`, `tests/test_flow_source.py` (new), `tests/test_flow_wait.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_source.py plugins/gated-dev-simple-workflow/tests/test_flow_wait.py plugins/gated-dev-simple-workflow/tests/test_github_flow.py`

### Step 7: Outcome `idle` and `wait --watch`

- `FlowObserver.active(state) -> bool`: a ticket is `launched` (it holds a slot or is in review), or is `merged` with a pending `orphan` and no `relaunchCapReported` (so a due `merged-orphan` is not lost to `idle`).
- `FlowWaiter.wait(..., watch_new: bool = False)`. After the source check, when `active` is false:
  - watching off: return `idle` (`tickets: []`), also at the first poll;
  - watching on: return `idle` only while `state.idle_reported` is False.
  Before returning, set `idle_reported = True` and save in `state.transaction()`, after checking `active` again on the reloaded state. A `FlowError` there is logged and the next poll tries again. With watching on and `idle_reported` True the waiter keeps polling. Because the flag is saved, a change that another outcome hid (`slot-free`, `new-ready`) is still returned once by the next wait (AC 15).
- `FlowCli`: boolean option `--watch`, for `wait` only. Watching is `--watch` or config `flow.watchNew`. `_wait` refuses a missing flow state only when watching is off; the poll loop works without a state file and creates none until something is recorded. `EXIT["idle"] = 0`. Update the module docstring, `USAGE` and the class docstring of `FlowWaiter` with all outcomes and their order.
- Tests in a new `tests/test_flow_idle.py`: AC 13 (no state file; empty set; then `new-ready`, and `idle-check` for Jira), AC 14 (last run in review merges and is cleaned up), AC 15 (one `idle` across restarts; again after another launch; after a `slot-free` that hid it), AC 12 (flag or config), AC 7 (`new-ready` before `idle`), pending orphan before `idle`, `active` per status.
- Existing tests that change on purpose, because the flow now ends instead of polling forever: `test_merged_with_a_live_watch_is_left_to_the_ticket_session`, `test_merged_pr_whose_run_is_gone_had_its_cleanup_and_is_not_an_orphan` and the second wait of `test_auto_merged_run_gone_frees_its_slot_and_is_never_relaunched` expect `idle` instead of `FlowWaitStop`; `test_constants` and the settings test get the new values. No other existing expectation may change.

Files: `scripts/gated_dev/flow/flow_observer.py`, `scripts/gated_dev/flow/flow_waiter.py`, `scripts/gated_dev/flow/flow_cli.py`, `tests/test_flow_idle.py` (new), `tests/test_flow_wait.py`, `tests/test_flow_skill.py` (`--watch` in `BOOLEAN`)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_idle.py plugins/gated-dev-simple-workflow/tests/test_flow_source.py plugins/gated-dev-simple-workflow/tests/test_flow_wait.py plugins/gated-dev-simple-workflow/tests/test_flow_units.py`

### Step 8: Driver and `/ticket` instructions

Tests first, in a new `tests/test_flow_watch_docs.py` (section and list-item checks in the style of `tests/test_retro_triggers.py`).

`skills/ticket-flow/SKILL.md`:

- Frontmatter description and `Usage`: `--watch`. Define once: "watching is on" means `--watch` or `flow.watchNew: true`; the flag is for this run only and is not stored. No `: ` inside the description (existing test).
- Files source: tickets are the files of the main checkout, plus those only on `origin/<base>`; the checkout is never updated (`git fetch` only).
- Section 1 step 3: an empty set (file or GitHub) stops only with watching off or with `--once`/`--dry-run`; an error still stops. Section 4 says the same.
- Section 1 step 8 (still starts with "End condition"): `--once` reports and ends. Nothing launched, in a slot or in review: watching off → final report and end; watching on → notify (section 6), then wait. Otherwise wait.
- Section 2 step 1, file flow: read `file`, or when it is null `git -C <root> show '<originFile>'` (single-quoted). `candidates` fetches first; a fetch warning is shown, not fatal.
- Section 3: start `wait` with `--watch` when the flag was given. Bullets:
  - `new-ready`: the listed keys are ready and not seen before; run the pick of section 2 as for `slot-free`, then go on as in section 1 step 8;
  - `idle-check` (Jira): run the candidate query, call `status` with `--candidate` for every key, apply the hard filter, judge only keys that are not in the flow state, `foreign` or `seen`, launch while slots are free, record those passed over with `pass`, then go on as in section 1 step 8. A ticket the hard filter drops is not recorded, so it is found once it is unblocked. Print nothing when nothing changed;
  - `idle`: nothing runs or is in review any more. Run one pick. Something launched: go on. Nothing: watching off → final report and end; watching on → notify and wait again.
  Keep the wording of the `slot-free` bullet that `tests/test_retro_triggers.py` checks. Name the outcome order.
- Section 6: with watching on, one notification `waiting for new tickets` when the flow goes idle (at the start or on `idle`) and one when it next launches a ticket. Once per idle period: after the first, none before the next launch, and none per source check. "Nothing ready while nothing runs" stays for watching off.
- `--status`, `--skip` and `--retry` text stays, except that `--retry` also makes a passed-over or reported ticket reportable again.

`skills/ticket/SKILL.md` section 3:

- Step 1, no tracker: when `<session-root>/<ticketsDir>/<KEY>/ticket.md` is missing, look on `origin/<tickets-base>` before the pasted-text and `intake` cases. `<tickets-base>` is config `baseBranch`, else the remote default branch, else `main`. Run `git -C <root> fetch origin <tickets-base>` (a failure is one warning; the last fetched ref is used; without an `origin` skip this), then `git -C <root> show 'origin/<tickets-base>:<ticketsDir>/<KEY>/ticket.md'`. Found: that is the ticket file (a pasted description gets the same question as for an existing file). Write nothing to the main checkout. The ticket's own `base:` still decides only where the run starts (step 2).
- Step 6: when the worktree lacks `ticket.md`, copy the file of step 1, or write the text read from `origin/<tickets-base>` there.

Files: `skills/ticket-flow/SKILL.md`, `skills/ticket/SKILL.md`, `tests/test_flow_watch_docs.py` (new)
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_watch_docs.py plugins/gated-dev-simple-workflow/tests/test_flow_skill.py plugins/gated-dev-simple-workflow/tests/test_retro_triggers.py plugins/gated-dev-simple-workflow/tests/test_github_skill.py plugins/gated-dev-simple-workflow/tests/test_proposals_skill.py plugins/gated-dev-simple-workflow/tests/test_ticket_init_triggers.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py`

### Step 9: Reference, README and history

- `skills/ticket/references/flow.md`: "Pick: files" (origin-only tickets, main checkout wins, `originFile`, the fetch); judgement step (`pass`); "Flow state" (`seen`, `idleReported`, both in the JSON example, old files load); "Wait outcomes" (rows `new-ready`, `idle-check`, `idle`; the order; source interval, failure count, seen keys); the notification paragraph; "Known limits": a changed text does not wake the flow again, a change on origin to a file the main checkout has is not seen, no maximum idle time.
- `README.md`: "Running many tickets" (diagram edges for `new-ready` and for waiting while idle) and "Running a whole parent" (`--watch`, `flow.watchNew`, origin-only tickets, the cost for Jira). Correct "file of the main checkout".
- `docs/history.md`: a section "Watching the ticket source (December 2026)" with the three decisions of `decisions.md` and why wake-ups are suppressed but picks are not. Heading without a version.
- `plugin.json` and `<repo>/.claude-plugin/marketplace.json`: the same short addition to both descriptions ("can keep waiting for new tickets"); no version change. `<repo>/CLAUDE.md`: one sentence in the `/ticket-flow` bullet.
- Extend `tests/test_flow_watch_docs.py` with these checks (every key of `FlowCli.EXIT` has a row in the outcomes table; both config keys are in `config.md`; `--watch` is in the README).

Files: `skills/ticket/references/flow.md`, `README.md`, `docs/history.md`, `.claude-plugin/plugin.json`, `<repo>/.claude-plugin/marketplace.json`, `<repo>/CLAUDE.md`, `tests/test_flow_watch_docs.py`
Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_watch_docs.py plugins/gated-dev-simple-workflow/tests/test_doc_links.py plugins/gated-dev-simple-workflow/tests/test_github_docs.py plugins/gated-dev-simple-workflow/tests/test_github_skill.py plugins/gated-dev-simple-workflow/tests/test_flow_skill.py` and `claude plugin validate .`

## Tasks

### Task T1: Tickets that exist only on origin

Steps: 1, 2, 3
Read first: `scripts/gated_dev/maint/base_branch.py`, `scripts/gated_dev/maint/maint_cli.py` (`_fetch`), `tests/gd_testkit/git_repo.py`, `tests/gd_testkit/launch_project.py`, `tests/gd_testkit/flow_clock.py`
Provides:
- `gated_dev.launch.origin_tickets.OriginTickets(project, config)` with `ref`, `fetch()` (raises `LaunchError`; silent without an `origin`), `keys() -> list[str]`, `read(key) -> str | None`, `location(key) -> str`
- `FileCandidates(project, *, auto_merged, origin=None)` with `list(*, parent, config, state)` and `ready_keys(*, parent, config, state) -> list[str]`
- `candidates` output (file flow): each ticket has `file` (null when only on origin) and `originFile` (`origin/<base>:<path>` or null)
- `gd_testkit.file_flow_repo.FileFlowRepo`: `ticket(...)`, `origin_ticket(...)`, `fetch_fails`, recorded git calls, `err`, `state(parent)`, `cli(*argv, clock=None)`
Tier: workhorse - three well-bounded steps on existing patterns; the launcher branch order needs care

### Task T2: Settings, flow state and `flow.py pass`

Steps: 4, 5
Read first: `scripts/gated_dev/locked_state_file.py`, `tests/gd_testkit/flow_cli_runner.py`, `tests/gd_testkit/flow_wait_repo.py`, `tests/gd_testkit/file_flow_repo.py`
Provides:
- `read_config()["flow"]` has `sourcePollSeconds` (int, at least `pollSeconds`) and `watchNew` (bool); `flow` is still None when unset
- `FlowState.seen: dict[str, dict]`, `FlowState.idle_reported: bool` (JSON `seen`, `idleReported`), `mark_seen(key, *, by, reason="")`, `retry(key) -> bool` that also forgets a seen key; `add_launched` sets `idle_reported = False`
- `flow.py pass --parent P KEY... [--reason TEXT]`; `flow.py status` prints `seen`
Tier: workhorse - additive state and config changes with a clear contract; old state files must load

### Task T3: The waiter: `new-ready`, `idle-check`, `idle`

Steps: 6, 7
Read first: `scripts/gated_dev/flow/flow_state.py`, `scripts/gated_dev/flow/file_candidates.py`, `scripts/gated_dev/launch/origin_tickets.py`, `scripts/gated_dev/flow/github_issues.py`, `tests/gd_testkit/flow_wait_repo.py`, `tests/gd_testkit/flow_clock.py`, `tests/gd_testkit/flow_cli_runner.py`, `tests/gd_testkit/file_flow_repo.py`
Provides:
- `flow.py wait --parent P [--watch] ...` with the outcomes, in this order: `slot-free`, `lost-watch`, `merged-orphan`, `stale`, `new-ready` (`tickets: [{"key"}]`) or `idle-check` (`tickets: []`, Jira only), `idle` (`tickets: []`), all exit 0; `error` exit 1
- `idle`: watching off, whenever nothing runs or is in review; watching on, once per change to that
- `FlowCli.EXIT` lists every outcome
Tier: godzilla - outcome order, two failure counters, network calls outside the lock and once-only reports across restarts

### Task T4: Skills, reference and README

Steps: 8, 9
Read first: `scripts/gated_dev/flow/flow_cli.py` (docstring and `USAGE`), `tests/test_retro_triggers.py`, `tests/test_github_skill.py`, `tests/test_github_docs.py`, `docs/tickets/GH-67/decisions.md` (repo root)
Provides: None
Tier: workhorse - two steps of prose that steers an agent, bound by many text tests

## Gated operations

None

## Verification

```bash
uv run ruff check .
env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow
claude plugin validate .
jq . .claude-plugin/marketplace.json
git diff origin/main -- plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json .claude-plugin/marketplace.json   # descriptions only, no version
```

The plugin suite ran for more than eight minutes here without finishing while planning, so there is no baseline result: run it in the background, and compare a failure with `origin/main` before treating it as caused by this ticket.

## Risks

- **Several outcomes in one poll, or a change hidden by another outcome.** The order is fixed in one place (`FlowWaiter.wait`), and the saved `idleReported` flag returns a hidden change to idle with the next wait. Tests cover each pair.
- **Lock.** The source check runs without the state lock, so `--skip` from another session does not fail during a slow fetch. The result is filtered again against the reloaded state before it is recorded.
- **Watching off now ends waits that used to run forever.** That is AC 14; three existing tests change for it (step 7). Any other changed expectation is a regression.
- **More picks than the spec text names.** On `idle` with watching on, the driver runs one pick before it notifies and waits again (the spec asks for it only with watching off). It costs one turn and picks up a ticket that was passed over because of a dependency that has just merged. A failed launch is recorded with `pass`, so the timer does not retry it.
- **Check timing.** The first source check comes one interval after the wait starts, and at the first run poll at or after that moment. When `sourcePollSeconds` is not a multiple of `pollSeconds`, it can be up to one run poll late.
- **`git fetch` without a timeout** can hang on a credential prompt, as the launcher's and `maint.py`'s fetches can today. No new runner is added for it.
- **Base branch.** A clone without `origin/HEAD` and without `baseBranch` falls back to `main`. If that branch does not exist, the wait ends with `error` after five checks; the message names the branch. The launcher and `/ticket` already need the same base.
- **Tickets finished elsewhere** without `status: done` can be launched from origin (the open question of the spec). The hard filter does not change; the docs name `status: done`.
- **Outside text.** `new-ready` prints keys only. GitHub titles stay behind the author rule of `GithubCandidates`. `originFile` is single-quoted in the shell, and keys from origin pass the same safe-key check as local ones.
- **Jira cost.** Each `idle-check` is a driver turn while a slot is free, also with watching off while a run is in review. Accepted in `DECISIONS`; `config.md` says how to lengthen the interval.

## Dev tier

godzilla - 9 steps in 4 tasks, about 30 files; most steps are spelled out, but the waiter (T3) combines ordering, locking and once-only state, and the same tier runs the final verification and the fix rounds

## Guidance applied

- G-plan-1
