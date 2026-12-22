## Task T1

### Steps done

- Step 1, `ClaudeMdLimit` class: `7610a0c`
- Step 2, `over-limit` problem in `check-claude-md`: `99e8770`
- Step 3, `maint.py check-claude-md-limit [--ref REF] [--cwd DIR]`: `992ee89`

### Checks

- Step 1: `test_claude_md_limit.py` and `test_one_class_per_file.py`: 47 passed.
- Step 2: `test_claude_md_check.py` and `test_claude_md_units.py`: 74 passed.
- Step 3: `test_maint_cli.py`: 110 passed; `check-claude-md-limit --ref HEAD` printed the `ok` line and exited 0.
- `uv run ruff check plugins/gated-dev-simple-workflow`: all checks passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2043 passed.

### Deviations from the plan

- Step 3 also changes one line of `plugins/gated-dev-simple-workflow/tests/test_retro_skill.py` (not listed in the plan): `test_the_skill_uses_every_command_it_needs` compares the retrospective skill's commands with every `MaintCli.COMMANDS`, so the new command is left out there next to `check-claude-md`. No assertion about an existing command changed.

## Guidance applied

None

## Task T2

### Steps done

- Step 4, CLAUDE.md review (steward agent and `/claude-md-review` skill): `fbfa189`

### Checks

- Step 4: `test_claude_md_review_skill.py`: 53 passed (7 of the new tests failed before the edits).
- With `test_run_sh.py`, `test_no_named_mcp.py`, `test_agent_guidance.py` and `test_retro_skill.py`: 177 passed.
- `uv run ruff check plugins/gated-dev-simple-workflow`: all checks passed.

### Deviations from the plan

- None in approach or files. One addition in section 7 step 4 of the skill: the `git restore` of the changed targets is skipped when `changedTargets` is empty (a review whose only problem is an untouched over-limit target; git rejects a restore without paths).

## Guidance applied

None

## Task T3

### Steps done

- Step 5, the limit in the agent instructions (three dev tiers, planner, reviewer, retrospective): `8ae2bc1`
- Step 6, limit check in `/ticket` (section `## 8a. CLAUDE.md limit check` and its call sites): `d82c953`

### Checks

- Step 5: `test_claude_md_limit_text.py`, `test_dev_agents.py`, `test_agent_guidance.py`, `test_design_agent.py` and `test_retro_agent.py`: 134 passed (the 12 new tests failed before the edits).
- Step 6: the files of the step's `Check:` plus `test_retro_skill.py`, `test_agent_guidance.py`, `test_no_named_mcp.py`, `test_flow_skill.py` and `test_one_class_per_file.py`: 236 passed (the 10 new tests failed before the edit).
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2073 passed.
- `uv run ruff check plugins/gated-dev-simple-workflow`: all checks passed.

### Deviations from the plan

- None in approach or files. Small wording choices the plan left open: section 8a says that the review detour of an auto-merge run belongs to the same push or merge attempt (so it gets no second fix round), and section 9e step 5 says that a **Retry** there also goes through steps 2 to 4 again.

## Guidance applied

None

## Steps done

- Step 1, `ClaudeMdLimit` class: `7610a0c`
- Step 2, `over-limit` problem in `check-claude-md`: `99e8770`
- Step 3, `maint.py check-claude-md-limit`: `992ee89`
- Step 4, CLAUDE.md review: `fbfa189`
- Step 5, the limit in the agent instructions: `8ae2bc1`
- Step 6, limit check in `/ticket`: `d82c953`
- Step 7, binding rule in the root `CLAUDE.md` (102 lines) and CI step: `010c612`
- Step 8, documentation: `d358ba9`
- Step 9, plugin description in `plugin.json` and the catalog entry: `7f2e01d`

## Verification

Run at `7f2e01d`.

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 2751 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: all checks passed.
- `claude plugin validate .`: passed.
- `jq -e . .claude-plugin/marketplace.json`: exit 0.
- `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py check-claude-md-limit --ref HEAD`: `{"command": "check-claude-md-limit", "outcome": "ok"}`, exit 0.

## Deviations from the plan

- Tasks T1 to T3: see their sections above.
- Step 9 took the plan's second branch. Issue 65 is merged into `origin/main` (release `343943d`), where the root `CLAUDE.md` forbids changing a version by hand. No version was changed, only the two descriptions; `test_retro_docs.py` is untouched (the base branch no longer pins versions); the README history heading names the month only.
- Not part of the plan, needed before the merge: the ticket branch is behind `origin/main`, so its own `CLAUDE.md` still shows the old version rule. A dry-run merge (`git merge-tree`) conflicts in `plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` only, because the base changed the `version` line next to the changed `description` line. Resolution: keep the base branch's versions and this branch's descriptions. On a scratch copy of the tree merged that way, `release/tests` and the doc tests of the plugin passed (345 tests) and `CLAUDE.md` has 110 lines. The branch itself was not merged.

## Guidance applied

None

## PR feedback round 1

The developer chose "rule plus line count" (`decisions.md`). It replaces the parts of `spec.md` and `plan.md` that asked for the removed code; the sections above describe the branch before this round.

- Item `7946645485`: commit `d438eb5`.
  - Restored to `343943d`: the root `CLAUDE.md`, the CI workflow, the CLAUDE.md review (steward agent, skill, `claude_md_check.py`), `maint_cli.py`, `maintenance.md` and their tests. Removed `claude_md_limit.py` and its test.
  - Kept: the retrospective agent line and the sentence in both plugin descriptions. No version changed.
  - Reduced: one bullet in each dev agent and in the reviewer (the planner bullet was already one sentence), a section `8a` in `/ticket` with a `git grep -c` count before each push or merge, three sentences in the README, one row in `pipeline-spec.md`, and a 65-line `test_claude_md_limit_text.py`.
  - Against `343943d`, outside `docs/`: 12 files, 89 lines added.

Choices and consequences:

- The feedback item of section `8a` has the id `claude-md-limit`; a second limit fix on the same branch uses `claude-md-limit-2`, because a dev agent skips an id that a `PR-Fix:` trailer already names.
- With auto-merge, the limit fix commit is not reviewed again before it reaches the base branch.
- The CLAUDE.md review has no limit of its own any more, although the retrospective line says it applies notes only within 200 lines. A review that grows a file past 200 is only caught by the next `/ticket` run.
- The count does not cover a `CLAUDE.md` that is a symlink.

Verification (run at `d438eb5`):

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 2828 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: all checks passed.
- `claude plugin validate .`: passed.
- `jq -e . .claude-plugin/marketplace.json`: exit 0.
- `git grep -c '' HEAD -- ':(glob)**/CLAUDE.md'` (replaces `maint.py check-claude-md-limit`, which no longer exists): `HEAD:CLAUDE.md:104`.

## Guidance applied

None

## Review fixes round 1

Both `## Important` findings of `review.md`. The minor findings are left as they are.

- `review.md` "skills/ticket/SKILL.md:307: with auto-merge, the limit fix commit is pushed to the base branch without a review": commit `f72e159`. Section 8a now sends an `autoMerge` run through section 8 once the check passes after a fix (the dev run or a hand edit), before anything is merged; a light run is raised to medium first. One test added to `test_claude_md_limit_text.py`; it failed before the edit. This replaces the consequence "not reviewed again" named under PR feedback round 1.
- `review.md` "plugin.json:4 and marketplace.json:20: the published guarantee is false": commit `c9f572d`. Both descriptions now say "/ticket never pushes or merges a CLAUDE.md over 200 lines: a fixed limit, checked before each of its pushes and merges." No version changed.

Verification (run at `c9f572d`):

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`, split by test file into 6 parallel processes: 2862 passed, 0 failed, 64 deselected.
- `uv run ruff check .`: all checks passed.
- `claude plugin validate .`: passed.
- `jq -e . .claude-plugin/marketplace.json`: exit 0.
- `git grep -c '' HEAD -- ':(glob)**/CLAUDE.md'` (replaces `maint.py check-claude-md-limit`): `HEAD:CLAUDE.md:104`.
- `python3.14 -I release/release.py guard` against the merge base with `origin/main`: no version changes.

## Guidance applied

None

## PR feedback round 2

The developer chose "retrospective agent only" (`decisions.md`). It replaces the parts of `spec.md`, `plan.md` and round 1 that asked for anything removed here; the sections above describe the branch before this round. `e827234` is the `main` commit already merged into the branch.

All four items are in commit `01199a3`.

- Item `5017266483`: `ticket-dev-godzilla.md` restored to `e827234`.
- Item `5017267606`: `ticket-dev-pawn.md` restored to `e827234`.
- Item `5017269182`: `ticket-dev-workhorse.md` restored to `e827234`.
- Item `5017282231`: the check and what describes it removed. `skills/ticket/SKILL.md`, `references/pipeline-spec.md`, the plugin `README.md`, `ticket-planner.md`, `ticket-reviewer.md`, `plugin.json` and `marketplace.json` restored to `e827234`; `test_claude_md_limit_text.py` reduced to one test. `ticket-retrospective.md` is unchanged.

Against `e827234`, outside `docs/tickets`, exactly two files differ: `ticket-retrospective.md` and `test_claude_md_limit_text.py`.

Consequences:

- Nothing enforces the 200-line limit, so the acceptance criteria of `spec.md` about enforcing it are no longer met. This is the developer's choice.
- The retrospective line says the CLAUDE.md review applies the notes only within the 200-line limit. The review has no such limit, so the sentence reaches it only as text at the top of those notes.

Verification (run on the tree committed as `01199a3`):

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2001 passed.
- `uv run ruff check .`: all checks passed.
- `claude plugin validate .`: passed.
- `jq -e . .claude-plugin/marketplace.json`: exit 0.
- The whole suite was not run here; the orchestrator runs it before the push.

## Guidance applied

None
