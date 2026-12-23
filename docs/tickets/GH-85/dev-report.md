# Dev report: GH-85

## Task T1

### Steps

- Step 1 (config keys `resolvePrConflicts` and `maxConflictRounds`): c22b730
- Step 2 (watcher outcome `conflict`): 126f184
- Step 3 (`/ticket-flow` does not reopen a session that is resolving): 0d1bfae

### Checks

- Step 1: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_launch_units.py plugins/gated-dev-simple-workflow/tests/test_launch_cli.py`: 517 passed
- Step 2: `uv run pytest` of `test_watch_pr.py`, `test_watch_pr_units.py`, `test_entry_stubs.py`: 75 passed
- Step 3: `uv run pytest` of `test_flow_wait.py`, `test_flow_units.py`: 123 passed
- After step 3: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 3150 passed
- `uv run ruff check .` after each step: passed

The plan's `## Verification` runs after the last task.

### Deviations from the plan

None. Small choices within the steps:

- A time stamp without a time zone counts as unreadable in `FlowWaiter` (the session writes `prConflicts.current.at`; comparing it would have raised).
- `PrClient.base_head` raises `RuntimeError` when the PR view has no base branch, so the poll counts as failed.

## Guidance applied

None

## Task T2

### Steps

- Step 4 (SKILL.md, the new section 9f and its callers): 34577c8

### Checks

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 3177 passed. After that run one clause was added to 9f step 4 (pass each commit paragraph with its own `-m`); the skill text tests, `test_no_named_mcp.py` and `test_run_sh.py` ran again: 275 passed.
- `uv run ruff check .`: passed
- The main git commands of 9f (detached merge, dropping an open or unpushed merge, push and fast-forward, a merge without a conflict) were run by hand in a throwaway repository and behaved as the text says. No test covers a real resolution, as the plan's risks say.

The plan's `## Verification` runs after the last task.

### Deviations from the plan

None in approach. Choices and small additions within step 4:

- Resume (section 9 step 2) runs 9f step 2 whenever `prConflicts.current.status` is `resolving`, not only on a detached `HEAD`. Otherwise a session closed between the push and the record, already back on the branch, would lose the round from the count. On `<branch>` step 2 still changes nothing unless the push happened.
- 9f step 2: when the fetch fails, the last known `origin/<branch>` is used (a finished push has already updated it).
- 9f step 3: a merge that fails for another reason than conflicts asks.
- 9f step 5: once the push is done, a failed switch or fast-forward is printed and the round is still recorded.
- An invalid `resolvePrConflicts` read during a run counts as `false` in 9f step 1 and in 9c step 2, so the watch cannot loop on it.
- Section 1 step 3 (finding a run on a detached `HEAD`) and the paragraph on how a run ends also name section 9f.

## Guidance applied

None

## Steps done

- Step 1 (config keys `resolvePrConflicts` and `maxConflictRounds`): c22b730
- Step 2 (watcher outcome `conflict`): 126f184
- Step 3 (`/ticket-flow` does not reopen a session that is resolving): 0d1bfae
- Step 4 (SKILL.md, section 9f and its callers): 34577c8
- Step 5 (references): 5ba685c
- Step 6 (READMEs, CLAUDE.md and descriptions): bba2c44

## Verification

Run with all six steps in the tree.

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 4041 passed, 1 skipped, 64 deselected
- `uv run ruff check .`: passed
- `jq . .claude-plugin/marketplace.json`: passed
- `claude plugin validate .`: passed
- `git diff origin/main...HEAD -- .claude-plugin/marketplace.json plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json`: no changed `version` line

## Deviations from the plan

None in approach or files. Small choices in steps 5 and 6 (task T3), all inside the planned files:

- `pipeline-spec.md` §3 gives the conflict question as a paragraph after the table, without a new H number. The §2 intro also names the conflict resolution.
- The plugin README also names it under the flow's "Known limits" and under "Modes".
- `test_pr_conflict_docs.py` holds one helper class (`Doc`).

The ticket asks for a version bump. None was made: the spec puts it out of scope, and `CLAUDE.md` leaves versions to the release workflow.

## Guidance applied

None

## Review fixes round 1

### Findings fixed

- Important, `flow_waiter.py:180` (`/ticket-flow` can open a second session right after a resolution): 71c17b7. `lost-watch` is reported only when the watch heartbeat and the last change of `state.json` are both older than `lostWatchMinutes`. New test with an old heartbeat, a fresh `state.json` and `current: null`. The existing lost-watch fixtures got an old `state.json`, as the finding says; their assertions are unchanged. `references/flow.md`, `references/config.md` and the plugin README describe the rule.

The minor findings are left as they are.

### Verification

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 4043 passed, 1 skipped, 64 deselected
- `uv run ruff check .`: passed
- `jq . .claude-plugin/marketplace.json`: passed
- `claude plugin validate .`: passed
- `git diff origin/main...HEAD -- .claude-plugin/marketplace.json plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json`: no changed `version` line

### Deviations from the plan

- The fix changes step 3's rule for `lost-watch`, as the review asked. A side effect: a heartbeat that cannot be read no longer hides a lost watch; the age of `state.json` decides.
- `merged-orphan` is unchanged, as the plan says: it still looks at the heartbeat only.

## Guidance applied

None

## Review fixes round 2

### Findings fixed

- Important, `README.md:2014` (the branch no longer merges into `origin/main`): bf55765, d010c7e, 4ac9e9d.
  - bf55765 merges `origin/main` at 17ac6cb (AD-6, release 1.15.0). The manifests have the base's version and this branch's description. The history entry is in `docs/history.md`, and its test is now `test_history_records_the_decisions`. The base had cut the flow and state details from the README, so the lost-watch exception is in the known limits of `references/flow.md`, and the README names `prConflicts` in one clause.
  - d010c7e removes the bootstrap history section from the README. At 17ac6cb, `origin/main` held it twice and failed its own `test_the_readme_holds_no_history_section`. The text in `docs/history.md` is identical.
  - 4ac9e9d merges `origin/main` again, at 390f3cd: the GitHub tracker and release 1.16.0 landed during the first merge and conflicted in eight files. Both sides are kept. Section 9f now follows the base's new Quoting rule (single-quoted notification and commit paragraphs).

The minor findings are left as they are.

### Verification

Run on 4ac9e9d.

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 4487 passed, 1 skipped, 64 deselected
- `uv run ruff check .`: passed
- `jq . .claude-plugin/marketplace.json`: passed
- `claude plugin validate .`: passed
- `git diff origin/main...HEAD -- .claude-plugin/marketplace.json plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json`: no changed `version` line
- `git merge-tree --write-tree origin/main HEAD` (`origin/main` at 390f3cd): no conflict

### Deviations from the plan

- `docs/history.md` is not in the plan's file list; the finding names it.
- The README's bootstrap section was not part of this ticket. It was removed because the verification fails with it.

## Guidance applied

None
