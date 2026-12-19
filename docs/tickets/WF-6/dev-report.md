## Task T1

- Step 1: protected text and report parser (`ProtectedText`, `ClaudeMdReport`, tests in `test_claude_md_units.py`): 10cdb43
- Step 2: target resolver (`BaseBranch.files`, `ClaudeMdTargets`, tests in `test_claude_md_targets.py`): 3a67e1d

Checks: `uv run pytest test_claude_md_units.py test_one_class_per_file.py` (42 passed) and `test_claude_md_targets.py test_maint_corpus.py` (40 passed); `uv run ruff check plugins/gated-dev-simple-workflow` passes.

Deviations from the plan: none in approach. Small local choices: `ProtectedText` also requires a block that ran to the end of the file to still end the edited text, and a binding block to still be followed by a heading of the same or a higher level (or the end), so text appended to the end of a protected section is a violation; a keep block nested in a binding section is found at or after the start of the binding match, not its end.

## Task T2

- Step 3: the deterministic check (`ClaudeMdCheck` in `scripts/gated_dev/maint/claude_md_check.py`, tests in `test_claude_md_check.py`): 2187dc7
- Step 4: `maint.py check-claude-md` and `record --report-only` (`MaintCli`, tests in `test_maint_cli.py` and `test_maint_launch.py`): 40c3e5f

Checks: `uv run pytest test_claude_md_check.py` (25 passed); `uv run pytest test_maint_cli.py test_maint_launch.py` (105 passed); `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py --help` lists `check-claude-md` and `--report-only`; `uv run ruff check .` passes; `test_one_class_per_file.py` passes. Whole plugin suite (`env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 1275 passed, 16 failed, all 16 in `test_flow_wait.py` (known issue #41 in a linked worktree; the fresh-clone check of the plan's Verification is left to the final task).

Deviations from the plan: none in approach. Local choices:

- Git calls of the check add `-z` (NUL-separated paths, so names with quotes or newlines parse), `--` after the base commit and `--no-optional-locks` (so `git diff` does not refresh the index: the check writes nothing).
- Both texts of a target are read with newline translation (`git show` through the text-mode runner, the working-tree file through `read_text`), so a CRLF file is compared consistently; a change of line endings alone is not seen as a protected-text change.
- `prBody` is set whenever the report has every section, even when other problems reject the change; a missing report lists every section under `missingSections`.
- `check-claude-md` calls `origin/<base>`'s head first so a missing remote branch gives the existing `git fetch` message; a HEAD without a common commit with the base is a `MaintError` asking for `--base-commit`. It returns before `MaintState` is built, so no state directory is touched.
- `--report-only` is a value-less flag in a new `BOOLEAN_OPTIONS` table; `ENTRY_FLAGS` limits it to the `claudeMd` log key (so `record --kind retro --report-only` is "does not apply"), and with it `--changed` is a usage error and no longer required.

## Task T3

- Step 5: agent `claude-md-steward` (`agents/claude-md-steward.md`; `test_agent_guidance.py` narrowed to the `ticket-*` stage agents; agent tests in `test_claude_md_review_skill.py`): ad72399
- Step 6: skill `/claude-md-review` (`skills/claude-md-review/SKILL.md`; skill tests in `test_claude_md_review_skill.py`, which provides `_text(path)` and a fence-aware `_section(text, heading)` for T4): 1d3d9d3

Checks: step 5 check set (`test_agent_guidance.py`, `test_claude_md_review_skill.py`, `test_no_named_mcp.py`, `test_dev_agents.py`, `test_run_sh.py`) 63 passed; step 6 check set (`test_claude_md_review_skill.py`, `test_no_named_mcp.py`, `test_run_sh.py`, plus `test_one_class_per_file.py`, `test_agent_guidance.py`) 81 passed; `uv run ruff check .` passes; `claude plugin validate .` and `claude plugin validate plugins/gated-dev-simple-workflow` pass.
Whole plugin suite without the issue-41 file (`env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow --deselect plugins/gated-dev-simple-workflow/tests/test_flow_wait.py`): 1264 passed, 61 deselected; the fresh-clone run of `test_flow_wait.py` is left to the final verification.

Deviations from the plan: none in approach. Local choices:

- The agent's prompt contract has one optional line beyond the plan, `ANSWER:` (the developer's answer to the agent's previous `NEEDS_DECISION`), so the skill can re-spawn the agent once after asking; the agent's report date is taken from the `REPORT` file name instead of an extra `DATE=` line.
- The agent escalates only when the review cannot be done (missing or unreadable input, a gate denial, an unwritable report); doubts about an edit go under `## Proposed, not applied`. On a second pass (`FEEDBACK:`) it may give a changed non-target file its `BASE_COMMIT` content again with its write tools; it never runs a writing git command.
- Report only (second rejection): besides `changedTargets`, the skill also restores the other changed paths that exist at `baseCommit` (not the report or the log), then runs the check once more and requires `ok` before delivering; otherwise the run fails (section 9). `record` and `finish` always get `--base-commit <baseCommit>` (a headless run records no launch). A second `check-claude-md --report` after `record` provides `prBody` and confirms the log change.
- Merge delivery also falls back to a PR when the base moved since `baseCommit` and changed one of the changed targets, so a person reviews the combined file; a rejected push is not retried (any push failure falls back to a PR).
- Headless (`plain` host) with `--force` reads `maint.py status` first and stops while a review runs or its PR is open, as the launcher would.
- The skill test parses every `maint.py" <command>` span with `MaintCli.parse_args` (an instance method, so the test builds a `MaintCli` with dummy callables).

## Task T4

- Step 7: triggers in `/ticket` (new section 3a, step 9 of kickoff, `scripts/maint.py` and `scripts/launch.py` in the script list) and `/ticket-flow` (closing paragraph of section 1 step 5, Authorisation rule), tests in `test_claude_md_review_skill.py`: 1c3cc56
- Step 8: documentation (`maintenance.md`, `config.md`, plugin `README.md`, root `CLAUDE.md`), tests in `test_claude_md_review_skill.py`: e4c0c51
- Step 9: release `gated-dev-simple-workflow` 1.5.0 and marketplace metadata 1.6.0: 4862525

Deviations from the plan: none in approach. Local choices: the trigger text in `/ticket` section 3a says that a missing Python 3.14 is only a warning there, and the "Rules that hold everywhere" line about `Requires Python 3.14+` names that exception; the `/ticket-flow` paragraph is not a numbered step, so no step is renumbered; the README agent table gets a `claude-md-steward` row and the skill row of "What ships" is combined with the agent.

## Steps done

- Step 1: protected text and report parser: 10cdb43
- Step 2: target resolver: 3a67e1d
- Step 3: the deterministic check: 2187dc7
- Step 4: `maint.py check-claude-md` and `record --report-only`: 40c3e5f
- Step 5: agent `claude-md-steward`: ad72399
- Step 6: skill `/claude-md-review`: 1d3d9d3
- Step 7: triggers in `/ticket` and `/ticket-flow`: 1c3cc56
- Step 8: documentation: e4c0c51
- Step 9: release 1.5.0, marketplace 1.6.0: 4862525

## Verification

Run from the worktree root, on commit 4862525:

- `uv sync`: ok.
- `env -u TYPESAFE_API_KEY uv run pytest`: 1988 passed, 1 skipped, 16 failed. All 16 failures are in `plugins/gated-dev-simple-workflow/tests/test_flow_wait.py` (known issue #41, linked worktree: `[Errno 20] Not a directory: '.git/info'`); no other test fails. (The 64 deselected tests of the full run are the live tests, which the project's pytest configuration turns off by default.)
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow --deselect plugins/gated-dev-simple-workflow/tests/test_flow_wait.py` (before the release commit): 1276 passed, 61 deselected.
- `test_flow_wait.py` alone in a fresh clone of the ticket branch in a temp directory outside the repository (scratchpad, `git clone` of the worktree at 4862525, `uv sync`): 61 passed. Warning: recorded under the PR's Skipped checks with #41; the helper is not fixed here.
- `uv run ruff check .`: all checks passed.
- `claude plugin validate .`: validation passed.
- `jq . .claude-plugin/marketplace.json`: ok; versions 1.5.0 (plugin), 1.5.0 (catalog entry), 1.6.0 (`metadata.version`); the two descriptions are equal.
- `grep -n "later release" .../maintenance.md`: one hit, which says only `/ticket-retro` arrives later; `/claude-md-review` is documented as shipped.

## Deviations from the plan

None.
