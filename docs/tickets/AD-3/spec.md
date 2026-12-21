## Goal

Make the run record rich enough to judge whether a guidance rule helped: per-stage time and optional token counts, the rule ids each stage agent says it used, and (outside the committed record) what happened to the work after the merge. The retrospective then reports these numbers and uses them for "Effect of earlier rules".

## Context

- `plugins/gated-dev-simple-workflow/scripts/gated_dev/run_record/` holds `RunRecord` (reader, `VERSION = 1`, strict key check, unknown keys rejected), `RunRecordWriter` (derives `run.json` from `state.json` and git) and `RunRecordCli` (only `write` today; entry `scripts/run_record.py`).
- `state.json` is written by the orchestrator (`skills/ticket/SKILL.md`) and has no per-stage times. `startedAt` is the kickoff time only. Its shape is in `skills/ticket/references/pipeline-spec.md` ("State file", "Run record").
- `guidance.commit` / `guidance.files` in `run.json` say which guidance files a run had, not which rules were used. Agents report only `## Guidance not applied` (`agents/ticket-*.md`).
- `maint.py corpus` (`gated_dev/maint/ticket_corpus.py`) lists tickets and file paths from `origin/<base>`; it does not parse `run.json`. The retrospective agent (`agents/ticket-retrospective.md`, sections `## Numbers`, `## Effect of earlier rules`) reads `run.json` itself. `skills/ticket-retro/SKILL.md` prepares the corpus before spawning the agent.
- Config for retro lives in `maint_settings.py` and `skills/ticket/references/config.md` (`retro.every`, ...); `templates/config.json` must list every key (`test_config_template_lists_every_key_with_the_defaults`).
- Repo rules (CLAUDE.md): Python as classes, one class per file, tests for every behaviour change, README / references / CLAUDE.md in sync, neutral placeholders, no named MCP server, plugin version bumped in `plugin.json` and the catalog (and `metadata.version`).

## In scope

1. Per-stage timing: the orchestrator records `startedAt` / `finishedAt` for every stage run (re-runs, fix rounds and fix-pr runs each get an entry) in `state.json`; `run.json` gets `stages: [{stage, round, startedAt, finishedAt, model, tier, tokens}]`, in start order. `stage` is one of spec, design, plan, dev, review (and the fix modes of dev); `round` counts runs of that stage from 1; `tier` is the dev tier or `null` for other stages; `model` is the model the stage ran on (string or `null`).
2. Tokens: `stages[].tokens` is `{input, output}` (non-negative integers) copied from what the session reports for the subagent run, else `null`. Never estimated.
3. Guidance applied: every stage agent (spec, designer, planner, three dev tiers, reviewer) ends its stage file with `## Guidance applied` listing rule ids that changed what it did, or `None`; it sits after `## Guidance not applied` where both exist, and before the reviewer's `VERDICT` line. The writer collects the ids from the committed stage files into `run.json` `guidance.applied: {"<role>": ["G-dev-2", ...]}` (roles with ids only, ids sorted, deduplicated; `{}` when none).
4. `run_record.py outcome --key KEY`: from git and `gh` on the base branch, prints one JSON object `{reverted, followUpFixes, ciFailedAfterMerge}` for a fixed period after the merge (default 14 days, config `retro.outcomeDays`; also `--days N`). Follow-up fix = a later commit on the base branch inside the period that touches at least one file the ticket's merge changed and whose message references the ticket key or starts with `fix`. `reverted` is true when a commit on the base branch inside the period reverts the merge. `ciFailedAfterMerge` is `null` plus exactly one warning on stderr when `gh` is unavailable or fails. The result is not written to `run.json`.
5. The retrospective session runs `outcome` for every ticket of its window before spawning the agent, saves the results next to the corpus, and passes them to the agent (corpus field or file named in the prompt); a failure for one ticket is one warning, never a stop.
6. Run record version 2: writer writes 2 with the new keys (`stages`, and `applied` inside `guidance`); the reader accepts 1 (new fields absent, defaults `stages: []`, `guidance.applied: {}`) and 2 (new fields required and validated). `RunRecord.VERSION` becomes 2; add a set of readable versions.
7. Retrospective agent file: `## Numbers` reports time per stage (from `stages`), tokens when known, outcome; `## Effect of earlier rules` uses `guidance.applied`; a rule never applied in two consecutive windows is named a removal candidate.
8. Docs: `pipeline-spec.md` (state fields and run record v2), `agents/ticket-retrospective.md`, the seven other agent files (`## Guidance applied`), `references/guidance.md`, `references/maintenance.md`, `references/config.md`, `templates/config.json`, `skills/ticket/SKILL.md` (recording stage times and tokens in state.json), `skills/ticket-retro/SKILL.md`, README, CLAUDE.md where it names the run record; version bump in `plugin.json`, catalog, `metadata.version`.
9. Tests for all of the above (units for reader/writer/outcome, CLI, docs/agent-file tests that exist for guidance sections).

## Out of scope

- Sending anything outside the repository (telemetry ticket).
- Changing the pipeline stages, gates or modes.
- Writing the outcome back into the committed `run.json`.
- Estimating tokens or cost in currency.
- Making `ticket_corpus.py` parse `run.json`.
- Rewriting existing version 1 files.

## Acceptance criteria

1. A finished run's `run.json` has `version: 2` and one `stages` entry per stage run (including re-runs and fix rounds), each with `startedAt <= finishedAt`, and entries ordered by `startedAt`. Check: writer unit test over a state with two review rounds, plus `RunRecord(text)` accepts the output.
2. `tokens` is `null` or `{input, output}` of non-negative integers; a state entry without token data yields `null`; nothing is estimated. Check: unit tests, and `RunRecord` rejects a negative count or an extra key.
3. When a stage file ends with `## Guidance applied` naming `G-dev-2`, `run.json` has `guidance.applied.dev == ["G-dev-2"]`; `None` or a missing section yields no entry for the role. Check: writer test with fixture stage files.
4. A version 1 `run.json` still reads (`stages == []`, `guidance.applied == {}`); version 3 and malformed version 2 are rejected with `RunRecordError`. `bash scripts/run.sh scripts/maint.py corpus --kind retro` succeeds on a window whose tickets mix version 1 and 2 records. Check: `test_run_record*.py`, `test_maint_corpus.py`.
5. `run_record.py outcome --key KEY` on a test repo where the merge was reverted prints `"reverted": true`; with a later `fix: ...` commit touching a merged file it prints `followUpFixes >= 1`; commits outside the period or touching other files are not counted. Check: tests with temp git repos.
6. With `gh` absent (or failing), `ciFailedAfterMerge` is `null` and stderr carries exactly one warning; exit code 0. Check: test with a fake `gh`/missing binary.
7. `retro.outcomeDays` exists in `templates/config.json` with default 14 and in `config.md`; the config-template test passes; an invalid value (non-positive integer) is rejected like the other retro keys.
8. `skills/ticket-retro/SKILL.md` runs `outcome` per window ticket before the agent starts and passes the results to it; the retro agent file mentions `stages`, `tokens`, outcome and `guidance.applied`; `pipeline-spec.md` describes the new state and `run.json` fields and each of the seven stage-agent files describes `## Guidance applied`. Check: docs tests (grep-based, like `test_retro_docs.py`, `test_agent_guidance.py`).
9. `uv run pytest plugins/gated-dev-simple-workflow` and `uv run ruff check .` pass; `claude plugin validate .` passes; `plugin.json`, catalog entry and `metadata.version` bumped consistently.

## Assumptions

- The orchestrator can read start/finish times (its own clock) and, when the Agent tool result exposes usage, input/output token counts; when it does not, it records `null`. The writer only reads what `state.json` holds, so unknown cases are `null`.
- State shape: a new `stageRuns` list in `state.json` (`stage`, `round`, `startedAt`, `finishedAt`, `model`, `tier`, `tokens`); a state without it gives `stages: []`.
- Stage files are read at HEAD of the ticket branch when `write` runs (spec, design, plan, dev-report, review); `## Guidance applied` ids match `G-<role>-<n>` as in `references/guidance.md`; role = file's role (dev for `dev-report.md`).
- The outcome's "merge" is found from the `Ticket-Merge: <KEY>` merge commit, else the merge commit of the PR whose branch is named after the ticket (first commit on the base branch that adds `<ticketsDir>/<KEY>/run.json`, consistent with `TicketCorpus`). The period starts at that commit's time.
- `reverted` = a commit on the base branch within the period whose message says `Revert` and names that commit hash (git's default revert message).
- `ciFailedAfterMerge` uses `gh run list`/check status on the merge commit (and later base commits in the period); any `gh` failure means `null`.
- Outcome results are saved in the retro scratch directory (e.g. `outcomes.json`), and the agent prompt names the file; the corpus JSON format from `maint.py corpus` is unchanged.
- The two-window removal-candidate rule is applied by the retrospective agent from the previous retro report and the current window; no script enforces it.
- `tier` for non-dev stages is `null`; for dev it is the tier actually used for that run.

## Design

needed: no - backend, scripts, agent prompts and docs only; no user-facing screens.

## Open questions

- [non-blocking] Should `outcome` also take `--base`/`--cwd` like `maint.py`, or only `--key`? Working assumption: `--key` required, `--cwd` optional (default current directory), `--days` optional.
- [non-blocking] Should `followUpFixes` count a later commit that both starts with `fix` and touches the files, or either condition alone? Working assumption: touches a merged file AND (message references the key OR starts with `fix`), as the ticket reads.
