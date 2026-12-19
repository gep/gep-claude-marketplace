## Goal

Every ticket run that reaches the complete stage commits a small, deterministic run record, `<ticketsDir>/<KEY>/run.json`, next to `spec.md`, `plan.md`, `dev-report.md` and `review.md`. It captures how the run went (mode and raises, dev tiers and promotions, review rounds and finding counts, decision count, skipped checks, PR feedback rounds, guidance used, plugin version), facts that now vanish with the worktree because `state.json` is never committed. A `RunRecord` reader class is the only way later tickets (WF-3, WF-5) read these files.

## Context

- Plugin: `plugins/gated-dev-simple-workflow/`. The orchestrator is `skills/ticket/SKILL.md` (markdown, no code); deterministic helpers are Python classes under `scripts/gated_dev/` behind thin entry stubs in `scripts/` (model: `scripts/guidance.py` plus `scripts/gated_dev/guidance/`). Skills start scripts with `bash scripts/run.sh <script>`.
- `state.json` already holds: `ticket`, `title`, `baseBranch`, `mode`, `modeHistory`, `autoApprovePlan`, `autoMerge`, `devTier`, `taskTiers`, `devTierHistory`, `reviewRound`, `decisions` (`stage` per entry), `warnings`, `merge`, `prUrl`, `lastAddressedCommentAt`. Missing today: `startedAt`, the guidance commit and the guidance files passed to agents, and the number of PR feedback rounds (derivable from `pr-feedback-<n>.md` files, which are committed).
- `review.md` is overwritten each round and committed per round (`docs(<KEY>): add review round <n>`, `docs(<KEY>): add review for PR feedback round <n>`), so per-round counts must come from git history on the ticket branch. Its sections are `## Critical`, `## Important`, `## Minor` with one `- ` line per finding or "None", and a last line `VERDICT: PASS|CHANGES_REQUIRED`.
- SKILL.md sections involved: 3 step 6 (state written), 4 (guidance and tier recording), 9a (complete), 9b (PR feedback round), 9e (auto-merge), 9 (resume). References: `references/pipeline-spec.md` (stage table, state section 7), `references/config.md` "Files per ticket", `README.md` (files per ticket, design notes).
- Base branch for this ticket is the WF-1 branch (project guidance layer, `<workflowDir>/guidance/`, `guidance.py`). Versions on that base: plugin 1.2.0, marketplace metadata 1.3.0.
- Repo rules: public repo hygiene (no real project names or keys), Python as classes, one class per file (enforced by `tests/test_one_class_per_file.py`), tests with every behaviour change, version bump in `plugin.json`, the catalog entry and `metadata.version`.
- Decisions D1 to D4 of the overview are unrelated to this ticket; nothing in them changes its scope.

## In scope

1. `startedAt` (ISO-8601 UTC) written into `state.json` at kickoff (SKILL.md section 3, step 6). A state without it is "unknown" everywhere (`null` in the record).
2. Two further state fields so the writer needs no orchestrator arithmetic: the guidance commit as seen at kickoff and the guidance files actually passed to an agent in this run (recorded when the prompt gets `PROJECT_GUIDANCE=`).
3. `RunRecord` class (`scripts/gated_dev/run_record/run_record.py`, or `scripts/gated_dev/run_record.py`; the module is named after the class): parses and validates a `run.json` text, exposes its fields, reports invalid JSON, a non-object, a missing or unknown `version` and wrongly typed fields with a clear message (a dedicated exception class in its own file), never guesses.
4. Deterministic writer: class(es) building the record from `state.json`, the ticket files and the ticket branch's git history of `review.md`, plus entry stub `scripts/run_record.py` with `write --state <path>` (output file next to `state.json`, `<ticketsDir>/<KEY>/run.json`; stable key order and formatting; unchanged content rewrites nothing). Also a way to update an existing record for a PR feedback round (same `write` command re-run: it recomputes everything from state and git, so `prFeedbackRounds`, `findings`, `warnings`, `completedAt` follow).
5. Record content as in the ticket: `version` (1), `ticket`, `title`, `baseBranch`, `startedAt`, `completedAt`, `mode`, `modeHistory`, `planAutoApproved`, `delivery` (`pr` or `merge`), `devTier`, `tasks` (from `taskTiers`), `devTierHistory`, `reviewRounds`, `findings` (per review round: counts of Critical, Important and Minor findings from the committed `review.md` of that round, and its verdict), `decisions` (`count` and `byStage`, no texts), `warnings` (stage, command, reason; `at` and absolute paths left out), `prFeedbackRounds`, `guidance` (`commit`, `files`), `pluginVersion` (read from the plugin's `plugin.json`). It contains no absolute path, no user or host name, nothing from `worktree`, `host` or `watch`.
6. SKILL.md changes: section 3 step 6 (`startedAt`, guidance commit), section 4 (record guidance files passed), section 9a (new step between verification and the clean-tree check: run the writer, format, commit alone with an explicit pathspec as `docs(<KEY>): add run record` plus the trailer; no commit when the file is unchanged; both the PR path and the 9e auto-merge path carry it; PR body `## Spec & plan` links `run.json`), section 9b (a closing step rewrites the file and commits `docs(<KEY>): update run record`, pushed with the round's other commits), section 9 (resume in `complete` re-runs the step safely), the scope check (`run.json` is an orchestrator file like `decisions.md`; stage agents never write it).
7. Docs: "Files per ticket" in `references/config.md` and in `README.md`, `references/pipeline-spec.md` (stage table row for complete, state section with the new fields, a short description of `run.json` and its shape), README design notes.
8. Tests: new `tests/test_run_record.py` (and units as needed) with fixture states for light without review (`reviewRounds: 0`, `findings: []`), a raised mode, a tier promotion, two review rounds, skipped checks, a state without `startedAt`; `RunRecord` rejection cases; no-absolute-path check; idempotent re-run; skill/reference text checks in the style of the existing `test_*_skill.py`/guidance tests; `test_one_class_per_file.py` stays green.
9. Version bump: `plugin.json` 1.2.0 to 1.3.0 and its catalog entry (same `version` and description), `metadata.version` 1.3.0 to 1.4.0, taken from the current values on the base branch.

## Out of scope

- Records for aborted runs, and any dashboard or report over the records.
- Readers of the records (WF-3, WF-5); only the `RunRecord` class they will use.
- A subagent writing the file; stage agents never write `run.json`.
- Changing `state.json` ignore rules, the PR watcher, the flow CLI, trackers or the agents' prompts (agents are not changed; guidance files are recorded by the orchestrator).
- Copying decision texts or anything else available from git or the other ticket files.
- Fixing known test issue #41 (`test_flow_wait.py` in linked worktrees).

## Acceptance criteria

1. `bash scripts/run.sh scripts/run_record.py write --state <TICKET_DIR>/state.json` creates `<TICKET_DIR>/run.json`, valid JSON with `"version": 1` and the keys listed in In scope item 5; running it twice leaves the file byte-identical.
2. Fixture tests produce the expected file for: light mode without review (`reviewRounds: 0`, `findings: []`), a raised mode (`modeHistory` entry kept), a tier promotion (`devTierHistory` and `tasks`), two review rounds (`findings` has two entries with counts and verdicts read from the branch's committed `review.md` history), skipped checks (`warnings`), and a state without `startedAt` (`startedAt: null`, no error).
3. `findings` counts match the number of `- ` lines under each of `## Critical`, `## Important`, `## Minor` of each round's committed `review.md` ("None" counts 0), and the verdict equals its `VERDICT:` line; a test builds a real temp git repo with two review commits to check it.
4. The written file contains no absolute path (no value starting with `/` or a drive letter, none containing the worktree path or home directory) and no `worktree`, `host`, `watch` or decision text; a test asserts it on a state that has those fields.
5. `RunRecord` parses a file written by the writer and exposes every field; it rejects invalid JSON, a non-object, a missing `version` and an unknown `version` (for example 2) with a message naming the problem, and never returns partial data.
6. `skills/ticket/SKILL.md` section 9a runs the writer after verification and before the clean-tree check, commits `run.json` alone with an explicit pathspec as `docs(<KEY>): add run record`, before the push and before the section 9e merge; section 9b commits `docs(<KEY>): update run record` and pushes it with the round's commits; section 9 states that re-running in stage `complete` creates no empty commit; section 3 step 6 lists `startedAt`. Tests assert these texts.
7. The scope check text in SKILL.md and the reviewer/agent texts state that stage agents never write `run.json`; the PR body spec in 9a lists `run.json` among the `## Spec & plan` links.
8. `references/config.md`, `README.md` and `references/pipeline-spec.md` document `run.json` (file table row "orchestrator, committed in the complete stage and after each PR feedback round", state fields, shape); the config template and its sync test are unaffected or updated if touched.
9. `plugin.json` is 1.3.0, the catalog entry is 1.3.0 with the same description, `metadata.version` is 1.4.0 (`jq . .claude-plugin/marketplace.json`, `claude plugin validate .` pass).
10. `uv run pytest plugins/gated-dev-simple-workflow` is green (with `test_flow_wait.py` deselected in a linked worktree, known issue #41; it must pass on its own in a fresh clone of the branch) and `uv run ruff check .` is clean; `tests/test_one_class_per_file.py` and `tests/test_no_named_mcp.py` stay green.

## Assumptions

- `startedAt` is the time kickoff writes `state.json`; `completedAt` is the time the writer runs (so it changes on every real update, and a re-run at the same state must not rewrite it: it keeps the existing `completedAt` when every other field is unchanged, which keeps resume in `complete` free of an empty commit).
- A review round is one committed `review.md` on the ticket branch (initial rounds and PR feedback rounds alike), listed oldest first and numbered 1..n; `reviewRounds` is their count. Light runs without a review have none. Retrieval uses `git log --follow`/`git show` limited to the ticket branch since the base ref.
- `prFeedbackRounds` is the number of committed `pr-feedback-<n>.md` files in the ticket dir.
- `decisions.byStage` groups `state.decisions` by their `stage` value; mode and tracker decisions count like the rest.
- `tasks` comes from `state.taskTiers` (empty list when the plan has no tasks); `devTier` is `state.devTier`.
- `warnings` entries keep `stage`, `command`, `reason` and `file` when present; `at` is dropped to keep the file stable and small. Entries are copied as recorded (they carry no paths by construction; a value that looks like an absolute path is made repo-relative or rejected by the writer test).
- The guidance fields need two new `state.json` keys written by the orchestrator (kickoff and prompt building). This is additive, and old states without them yield `guidance: {"commit": null, "files": []}`.
- `pluginVersion` is read from the running plugin's `plugin.json` (`${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`), found relative to the script.
- Mode of this run is heavy, as decided at kickoff; the new minor version for the plugin is 1.3.0 because the base branch is at 1.2.0.

## Open questions

None
