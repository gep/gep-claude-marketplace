# Plan: watch the open PR for merge conflicts and resolve them

Paths are repo-relative. `P/` stands for `plugins/gated-dev-simple-workflow/` in prose; `Files:` lines give full paths.

Shape of the change:

- The **watcher** detects a conflict and ends with a new outcome, `conflict`. It still runs only `gh` and writes only `watch`.
- The **session** resolves it by a new SKILL.md section 9f and records it in a new `state.json` field, `prConflicts`.
- The merge is built on a **detached HEAD** in the ticket worktree, as section 9e does. Dropping an unpushed merge is then `git switch <branch>` (no `reset --hard`), and a merge on the ticket branch itself is always the developer's.
- The watcher learns the config value through a flag: the session passes `--no-conflicts` when `resolvePrConflicts` is `false`.

`prConflicts` in `state.json` (written only by the session, read by the watcher and the flow; absent means nothing handled, no rounds, nothing open):

```json
"prConflicts": {
  "handledBaseHead": "sha | null",
  "rounds": [{ "base": "main", "baseHead": "sha", "commit": "sha", "paths": ["docs/index.md"], "at": "ISO-8601" }],
  "current": { "status": "resolving | asking | manual", "baseHead": "sha", "commit": "sha (set just before the push)", "at": "ISO-8601" }
}
```

`current` is `null` when nothing is open. The number of rounds used is the length of `rounds`.

Conventions for every step:

- One class per file, module named after the class, instance methods, constants as class attributes, no loose functions.
- Never change a version number. Neutral placeholders (`PROJ-1`), no named MCP server.
- Run `uv sync` once in the worktree before the first test run.
- Tests first; one commit per step.

## Mode

keep

## Steps

### Step 1: config keys `resolvePrConflicts` and `maxConflictRounds`

- New class `PrConflictConfig(raw: Mapping, file: Path)` with `checked() -> dict`, in the style of `DesignConfig`. `raw` is the whole config object; the result has exactly the two keys. `DEFAULTS = {"resolvePrConflicts": True, "maxConflictRounds": 5}`; a missing key or `null` gives the default.
- Errors (`LaunchError`): `<file>: resolvePrConflicts must be true or false`; `<file>: maxConflictRounds must be a positive integer`. Reject booleans, floats, strings, `0` and negative numbers.
- `TicketProject`: add both keys to `CONFIG_KEYS`, and merge the checked values into the result of `read_config`.
- `templates/config.json`: `"resolvePrConflicts": true` and `"maxConflictRounds": 5` right after `autoResolveConflicts`.
- Unit tests: defaults, `null`, `false`, `2`, a non-boolean `resolvePrConflicts`, and each of `0`, `-1`, `1.5`, `"5"`, `true` for `maxConflictRounds`; the template values.
- CLI tests with `launch.py --ensure-config`:
  - a config without the keys gets `true` and `5`;
  - an existing `false` and `2` are kept, exit 0;
  - each invalid value exits 1, stderr names `maxConflictRounds`, the file text is unchanged. No code is needed for this: `_add_missing_keys` already leaves an invalid file alone and the later `read_config` reports it.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/pr_conflict_config.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/ticket_project.py`, `plugins/gated-dev-simple-workflow/templates/config.json`, `plugins/gated-dev-simple-workflow/tests/test_launch_units.py`, `plugins/gated-dev-simple-workflow/tests/test_launch_cli.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_launch_cli.py`

### Step 2: watcher outcome `conflict`

- `PrClient.fetch_pr` also asks `gh pr view` for `mergeable` and `baseRefName`; `normalize_pr` returns both (`None` when missing).
- New `PrClient.base_head(url, branch, cwd=None) -> str`: `gh api repos/<owner>/<repo>/git/ref/heads/<branch> --jq .object.sha`, with the branch URL-quoted (`safe="/"`) and the output stripped; empty output raises `RuntimeError`. Do not use `baseRefOid` (older `gh` versions lack it) or the PR's REST `base.sha` (not always the tip of the base branch).
- New class `ConflictDetector(pr, state)` in `watch/conflict_detector.py`: `conflicting()` is true only for `mergeable == "CONFLICTING"`; `is_new(base_head)` is false when it equals `state["prConflicts"]["handledBaseHead"]`. A missing or malformed `prConflicts` counts as nothing handled.
- `PrWatcher.watch(..., conflicts: bool = True)`. Order in one poll: `merged`, `closed`, `conflict`, `feedback`. Call `base_head` only when the PR is `OPEN`, `conflicts` is on and the PR is conflicting, so other polls keep their two `gh` calls. A failed lookup counts as a failed poll, like any other `gh` failure.
- Result: `{"outcome": "conflict", "prUrl", "baseRef", "baseHead", "at"}`.
- `WatchPrCli`: `EXIT["conflict"] = 0`; arguments `--state <abs path> [--no-conflicts]` in either order, everything else stays a usage error. Update the usage message and both module docstrings.
- `WatchScenario.gh`: a poll may have `base_head` (a string or `GhFail`), which adds a third scripted call after the comments call.
- Tests:
  - `CONFLICTING` gives one JSON line with `conflict`, `baseRef` and `baseHead`, exit 0;
  - `UNKNOWN`, `MERGEABLE` and a missing value keep polling; `UNKNOWN` then `CONFLICTING` reports on the second poll;
  - with the head handled: no `conflict`, but `feedback`, `merged` and `closed` are reported; a changed head reports `conflict` again;
  - `MERGED` and `CLOSED` win over `CONFLICTING`; `conflict` wins over feedback;
  - `--no-conflicts` with a conflicting PR and a new comment gives `feedback`, and no base head lookup is made;
  - `prConflicts` is unchanged after the heartbeat writes; a base branch with a slash; a failed lookup is a failed poll.
- Update `test_constants` for the new `EXIT` entry.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/watch/pr_client.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/watch/conflict_detector.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/watch/pr_watcher.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/watch/watch_pr_cli.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/watch_scenario.py`, `plugins/gated-dev-simple-workflow/tests/test_watch_pr.py`, `plugins/gated-dev-simple-workflow/tests/test_watch_pr_units.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_watch_pr.py plugins/gated-dev-simple-workflow/tests/test_watch_pr_units.py plugins/gated-dev-simple-workflow/tests/test_entry_stubs.py`

### Step 3: `/ticket-flow` does not reopen a session that is resolving

The stage stays `done` and the watcher is not running while the session resolves or asks. After `lostWatchMinutes` (10) the flow would report `lost-watch` and open a second session in the same worktree.

- `FlowObserver`: the observation gets `conflict`: `prConflicts.current` of the run's `state.json` when it is an object, else `None`.
- `FlowWaiter._relaunches` (pass it the stale limit too) does not report `lost-watch` for a `done` run whose `conflict.status` is
  - `asking` or `manual`: it waits for a person, like the plan approval;
  - `resolving`, while `conflict.at` is at most `staleHours` old. An older or unreadable `at` is reported as today, so a session that died is still reopened.
- `merged-orphan` is unchanged.
- `FlowWaitRepo.set_run` gets an optional `conflict=` argument. Tests: one per status with an old heartbeat, `resolving` older than `staleHours`, an unknown status, and no `prConflicts`.

Files: `plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/flow_observer.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/flow_waiter.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/flow_wait_repo.py`, `plugins/gated-dev-simple-workflow/tests/test_flow_wait.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_flow_wait.py plugins/gated-dev-simple-workflow/tests/test_flow_units.py`

### Step 4: SKILL.md, the new section 9f and its callers (risk: this text is the behaviour)

Write the text test `test_pr_conflict_skill.py` first (helpers as in `test_run_record_skill.py`). It covers acceptance criteria 7 to 10, the text parts of 13 and 14, and the `--no-conflicts` rule of criterion 5.

**New section `## 9f. Resolve PR merge conflicts`**, between 9e and 10. Content, in this order:

- Intro. Stage `done`, and it stays `done`. Entered from 9c on `conflict`. You do this yourself; no subagent. The same in every mode: light mode resolves without asking too, with the plan's verification as the only check (no review stage, no R4 check here). Never rebase, force push or `reset`; push only the ticket branch; never `-X ours`/`theirs` or `checkout --ours`/`--theirs`. Give the shape of `prConflicts`.
1. **Check.** Read the config again.
   - `gh pr view <prUrl> --json state,baseRefName`: `MERGED` goes to 9d; `CLOSED` is reported and stops.
   - `resolvePrConflicts` is `false` now: back to 9c.
   - Pick up an interrupted resolution (step 2).
   - Ask (step 7), changing nothing, when `baseRefName` differs from `baseBranch`; or when the tree is in use: `git -C <wt> status --porcelain` prints something, a `MERGE_HEAD` exists, or `HEAD` is not on `<branch>`. That is the developer's work and is never aborted here.
   - **Limit.** `prConflicts.rounds` already has `maxConflictRounds` entries (default 5; the configured value, so with `2` the third conflict asks): do not resolve, ask (step 7). An invalid value counts as the limit reached; name it in the question. After **Retry** this check is skipped for that one conflict.
2. **Pick up an interrupted resolution** of your own: `current.status` is `resolving`.
   - `current.commit` is set and, after `git -C <wt> fetch origin <branch>`, is an ancestor of `origin/<branch>`: the push already happened. `git switch <branch>` when `HEAD` is detached, `git merge --ff-only <commit>`, then step 6.
   - Otherwise, only when `HEAD` is detached: `git merge --abort` when `MERGE_HEAD` exists, then `git switch <branch>` (this drops an unpushed merge commit). No question. A merge on `<branch>` itself is the developer's, whatever `current` says.
3. **Merge.**
   - Set `current` to `{status: "resolving", baseHead: <baseHead of the watcher>, at}`.
   - `git -C <wt> fetch origin <branch> <baseBranch>`, then `git -C <wt> merge --ff-only origin/<branch>`. A failed fetch or diverged branches: ask (step 7).
   - Set `current.baseHead` to `git rev-parse origin/<baseBranch>`.
   - `git -C <wt> switch --detach <branch>`, then `git -C <wt> merge --no-ff --no-commit origin/<baseBranch>`.
   - No conflict, or already up to date: nothing to resolve. `git merge --abort` when `MERGE_HEAD` exists, `git switch <branch>`, set `handledBaseHead` to the base head and `current: null`, push nothing, count nothing, print one line, go to 9c.
4. **Resolve** by the Resolve bullet of 9e step 3, with one difference to state: here `:2:` is the ticket branch and `:3:` the base. Repeat the binding parts: keep the intent of both sides, regenerate generated files and lockfiles with the project's command, `git diff --check` reports no conflict marker before staging, stage the resolved paths only, nothing left under `--diff-filter=U`. Commit one merge commit: subject `chore(<KEY>): merge origin/<baseBranch> into the ticket branch`, a paragraph `Resolved conflicts:` with one line `<path>: <how>` per path, the trailer. Ask (step 7) when the two sides contradict each other, or the resolution needs a decision on the escalation list (`references/pipeline-spec.md` §4, plus `escalationExtra`).
5. **Verify, then push.**
   - Run the `## Verification` commands of `plan.md` on the merge commit as in 9a step 1, minus checks skipped under H6. Any failure, or a needed service that is down: ask (step 7), not H6.
   - Set `current.commit`, then `git -C <wt> push origin HEAD:refs/heads/<branch>` (a plain push).
   - Rejected because the ticket branch moved: `git switch <branch>` and start again at step 3, at most 3 times, then ask. Any other failure or a gate denial: ask, naming the command; never retry a denied call on your own.
   - Then `git switch <branch>` and `git merge --ff-only <commit>`.
6. **Record.** Append the round to `prConflicts.rounds`, set `handledBaseHead`, `current: null`. Post one PR comment with `gh pr comment <prUrl> --body-file <file>` (file in the scratchpad): the marker line `<!-- gated-dev -->`, the base branch, the commit, one line per resolved path; skip it when a marked comment already names the commit. A failed comment is a `state.warnings` entry, never a stop. Print the paths with how each was resolved, the commit and the rounds used (`2 of 5`). No tracker step. Go to 9c.
7. **Ask.** Nothing is pushed.
   - When a merge of your own is open or committed but unpushed: `git merge --abort` when `MERGE_HEAD` exists, then `git switch <branch>`. When git refuses the switch, show the paths; never force it.
   - Set `current.status: "asking"` (create `current` when it is `null`).
   - Notify: `bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" "${CLAUDE_PLUGIN_ROOT}/hooks/notify.py" "<KEY> needs you" "<one line>"`; a failure is ignored.
   - Ask with the reason, the conflicting paths and the rounds used: **Take over manually (recommended)** · **Retry** · **Leave the PR as it is**. Neither `--auto-approve` nor `autoApprovePlan` answers it.
   - Append the answer to `state.decisions` with `stage: "done"`. Do not commit it to `decisions.md`: an unpushed commit would keep the worktree after the merge (9d step 5).
   - **Take over manually:** `handledBaseHead` = `current.baseHead`, `current.status: "manual"`, print the worktree path and that `/ticket <KEY> --resume` restarts the watch, stop.
   - **Retry:** start again at step 1 at once. `handledBaseHead` is not set yet; the end of the retry sets it. `rounds` is not reset, so at the limit each later conflict asks again.
   - **Leave the PR as it is:** `handledBaseHead` = `current.baseHead`, `current: null`, go to 9c.
   - Say that the same base head does not wake the session again after the answer.

**Changes elsewhere in SKILL.md:**

- Opening paragraph and the "Do not edit product files yourself" rule: two exceptions, 9e step 3 and 9f.
- State rule: add `prConflicts` to the fields to keep.
- Section 0 step 2: both keys with defaults and valid values; anything else is a config error, report it and stop; `0` does not turn resolution off, `resolvePrConflicts: false` does.
- Section 2 (Status): print the rounds used of `maxConflictRounds`, and `current` when set.
- Section 6: the delivery line for a PR with the key `true` is `Delivery: PR into <baseBranch>, its merge conflicts resolved without asking (up to <maxConflictRounds> rounds)`. The paragraph on what approval authorises also names the merge commit of 9f, its push to the ticket branch and the marked PR comment.
- Section 9 step 2 (Resume), stage `done`:
  - own interrupted resolution (`current.status` `resolving` and a detached `HEAD`): do 9f step 2 without a question, then check the tree again;
  - a `MERGE_HEAD` on `<branch>`, even when `status --porcelain` prints nothing: the developer's own merge, for example after **Take over manually**. Never abort or stash it without asking; show it and ask the existing question. **Keep and continue** leaves it as it is.
- Section 9c: step 1 also sets a leftover `prConflicts.current` to `null`. Step 2 reads `resolvePrConflicts` from the main checkout's config and adds `--no-conflicts` to the command when it is `false`. The line of step 3 also names merge conflicts (only when the key is `true`). Step 4 gets `conflict`: section 9f with the `baseHead` of the line; it comes back here when done.
- Section 9d step 2: one line per entry of `prConflicts.rounds` in the final report.
- Leave 9e and `autoResolveConflicts` as they are.

Files: `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md`, `plugins/gated-dev-simple-workflow/tests/test_pr_conflict_skill.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` (other text tests read SKILL.md too)

### Step 5: references

Add the docs assertions of acceptance criterion 11 for these files first, in a new `test_pr_conflict_docs.py`.

- `config.md`: both keys in the example and the table (default, valid values, when each is read, `0` is an error and not "off"), and how `resolvePrConflicts` differs from `autoResolveConflicts`: a PR is still reviewed by a person before its merge, auto-merge pushes straight to the base branch. Row `lostWatchMinutes`: the exception of step 3.
- `pipeline-spec.md`: §3 (H2 row, what approval authorises, the three-option question), §5 (`done` row: `conflict` → resolved, back to the watch), §5a (the outcome, once per base head, the limit, light mode, the question), §7 (the `prConflicts` shape, who writes it, the resume rule).
- `flow.md`: the `lost-watch` row; a detached run can also be a PR conflict resolution.
- `modes.md` §2: PR conflict resolution is the same in every mode.

Files: `plugins/gated-dev-simple-workflow/skills/ticket/references/config.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/pipeline-spec.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/flow.md`, `plugins/gated-dev-simple-workflow/skills/ticket/references/modes.md`, `plugins/gated-dev-simple-workflow/tests/test_pr_conflict_docs.py`

Check: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_pr_conflict_docs.py plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py`

### Step 6: README, CLAUDE.md and descriptions

Extend `test_pr_conflict_docs.py` with the plugin README and `CLAUDE.md` first.

- Plugin README: the component table (`/ticket` skill exception, PR watcher row), "After the PR opens" with its sequence diagram, "After the PR is open" (a **Merge conflict** bullet with the limit, the question and how to turn it off), the state paragraph (`prConflicts`), "Configuration" (both keys), and a history entry `### PR conflict resolution (December 2026)`. The entry records: on by default because a person still reviews the PR; two keys; limit 5 and configurable; light mode resolves too; detached HEAD so nothing needs a reset; the flow exception.
- `CLAUDE.md`: the orchestrator bullet ("never writes product code") and the plan approval bullet (watch outcomes, `resolvePrConflicts`, `maxConflictRounds`).
- Root `README.md`: the sentence on watching the PR.
- `plugin.json` and the catalog entry: the same short addition to both descriptions (after "addresses review feedback (--address-review)"), no version change.

Files: `plugins/gated-dev-simple-workflow/README.md`, `CLAUDE.md`, `README.md`, `plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `plugins/gated-dev-simple-workflow/tests/test_pr_conflict_docs.py`

Check: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow` and `claude plugin validate .`

## Tasks

### Task T1: config, watcher and flow code

Steps: 1, 2, 3

Read first: `plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/design_config.py`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/watch/feedback_detector.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/fake_bin.py`

Provides:

- Config keys `resolvePrConflicts` (boolean, default `true`) and `maxConflictRounds` (positive integer, default `5`); errors `resolvePrConflicts must be true or false` and `maxConflictRounds must be a positive integer`.
- `watch_pr.py --state <abs path> [--no-conflicts]`; result line `{"outcome": "conflict", "prUrl", "baseRef", "baseHead", "at"}`, exit 0.
- The watcher reads `prConflicts.handledBaseHead`; the flow reads `prConflicts.current.status` (`resolving`, `asking`, `manual`) and `prConflicts.current.at`.

Tier: workhorse - three small code steps with given contracts and existing patterns to follow

### Task T2: the resolution in SKILL.md

Steps: 4

Read first: `plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py`, `docs/tickets/GH-85/spec.md`

Provides: SKILL.md section `9f. Resolve PR merge conflicts`, the `prConflicts` shape as given at the top of this plan, and the options **Take over manually** · **Retry** · **Leave the PR as it is**.

Tier: godzilla - the text is the behaviour: interrupted states, whose merge it is, and an unattended push must fit sections 0, 2, 6, 9, 9c and 9d

### Task T3: references and docs

Steps: 5, 6

Read first: `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md` (sections 9c and 9f only), `plugins/gated-dev-simple-workflow/tests/test_pr_conflict_skill.py`

Provides: None

Tier: workhorse - many documents, but the behaviour is settled by T1 and T2

## Gated operations

None

## Verification

Run in this order (`uv sync` once before, if the worktree has no `.venv`):

1. `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`
2. `uv run ruff check .`
3. `jq . .claude-plugin/marketplace.json`
4. `claude plugin validate .`
5. `git diff origin/main...HEAD -- .claude-plugin/marketplace.json plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json` shows no changed `version` line

## Risks

- **The resolution is instructions, not code.** Tests check only that SKILL.md states the rules; no test runs a real resolution. The limits are the plan's verification before the push, a plain push of the ticket branch only, and the person who reviews the PR. In light mode no reviewer sees the resolution, as decided.
- **Addition to the spec: the flow change (step 3).** The spec does not mention it. Without it, `/ticket-flow` opens a second session in a worktree where a merge is running for more than 10 minutes or a question is open. A session closed while asking, or after **Take over manually**, is not reopened by the flow, as with a waiting plan approval.
- **Aborting the developer's work.** A merge counts as the session's own only when `current.status` is `resolving` and `HEAD` is detached. Left over: a developer who continues by hand inside the session's own interrupted detached merge loses that work on `--resume`.
- **The config reaches the watcher through a flag.** If the session forgets `--no-conflicts`, the watcher reports a conflict; 9f step 1 reads the key again and changes nothing.
- **Stale or different mergeability on GitHub.** `UNKNOWN` is ignored. When the local merge has no conflict, nothing is pushed and the base head counts as handled; if GitHub still sees a conflict there, the PR stays conflicting until the base moves. The session prints a line saying so.
- **Changed dependencies after the merge.** A new lockfile from the base can make verification fail until dependencies are installed. That ends in the question, never in a push.
- **Busy base branches.** Each new base head can start a round with a full verification run. `maxConflictRounds` limits this per PR.
- **Default change for existing users.** Existing configs get `resolvePrConflicts: true` on the next run. The added keys are printed, H2 shows the behaviour, and the README says how to turn it off.

## Dev tier

godzilla - 6 steps; five are well specified (workhorse), but step 4 defines an unattended merge and push with several interrupted states; about 25 files in one plugin plus the root docs

## Guidance applied

- G-plan-1
