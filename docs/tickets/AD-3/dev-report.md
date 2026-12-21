# Dev report: AD-3

## Task T1

- Step 1: run record reader version 2 (`RunRecord` reads versions 1 and 2, `stages`, `guidance.applied`; mixed window test in `test_maint_corpus.py`): a432bdc
- Step 2: writer `stages` from `state.stageRuns` (`StageRuns`): a29bb81
- Step 3: writer `guidance.applied` from committed stage files (`AppliedGuidance`): 28242b2

Deviations from the plan: none.

Checks: the step checks pass. The full plugin suite (run with `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY` unset) has one failure,
`test_run_record_skill.py::test_pipeline_spec_shape_block_lists_exactly_the_record_keys_in_order`: it compares the record shape block of
`pipeline-spec.md` with `RunRecord.KEYS`, and that document is updated in task T4 (step 8). Not touched here, as planned.

## Task T2

- Step 4: config key `retro.outcomeDays` (default 14, positive integer) in `MaintKinds`, `MaintSettings`, `templates/config.json` and `config.md`: 68c6ebf
- Step 5: `TicketMerge`, `MergeOutcome`, `CiRuns` and the `OutcomeRepo` test helper, tests in `test_run_record_outcome.py`: 67d0805

Deviations from the plan (choices left open by the plan, all inside the planned files):

- `config.md`: besides the two JSON snippets and the new `retro.outcomeDays` row, the `retro` row of the top key table (its default object) and the paragraph on out-of-range values (now naming `outcomeDays`) were updated so the reference stays consistent.
- `OutcomeRepo` has a general `merge_branch` (any branch, files, commit and merge messages, optional branch commit time) that `merge_ticket` uses; every committing method pushes `main`, so there is no separate `push` method.
- `CiRuns.failed`: `True` when a run on one of the commits failed (`failure`, `timed_out`, `startup_failure`); `False` only when none failed and at least one completed with `success`; `None` otherwise (no runs for the commits, or only unfinished, cancelled or skipped runs).
- `TicketMerge.files` and `MergeOutcome.later` use `--no-renames`, so a rename lists both the old and the new path.
- Git failures inside `TicketMerge` and `MergeOutcome` surface as `LaunchError` from `BaseBranch.run` (the run record CLI already turns `LaunchError` into `{"outcome": "error"}`, exit 2); only "no merge" raises `RunRecordError`.
- Later commits are those committed strictly after the merge time and at or before its end (merge time + `days`); a test pins the inclusive end.

Checks: both step checks pass; `uv run ruff check` passes. The full plugin suite (with `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY` unset): 1800 passed, 1 failed, the same `test_run_record_skill.py::test_pipeline_spec_shape_block_lists_exactly_the_record_keys_in_order` as after T1 (its document changes in T4).

## Task T3

- Step 6: `run_record.py outcome --key KEY [--days N] [--cwd DIR]` in `RunRecordCli` (`COMMANDS = ("write", "outcome")`, `gh_run` injection, usage rules per command, `MaintError` caught), tests in `test_run_record_outcome.py` and the usage cases in `test_run_record.py`: f4018f4

Deviations from the plan (choices left open, inside the planned files):

- The key is checked with `TicketProject.check_key` (config `keyPattern`); an invalid key is an `error` line, exit 2.
- The `gh` warning text is `warning: ciFailedAfterMerge unknown: <message on one line>`; `ValueError` (output that is not a JSON list of runs) gives the same `null` plus one warning.
- The legacy-config notice that `MaintCli` prints is not printed by `outcome`, so stderr holds only the one warning.

Checks: the step check passes; `uv run ruff check .` passes. The full plugin suite (with `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY` unset), deselecting the shape-block test that waits for T4: 1826 passed.

## Task T4

- Step 7: the seven stage agents end their stage file with `## Guidance applied` (shared `## Project guidance` sentence, identical in all seven; `## Your task` texts, the dev agents also in their `## Task T<n>`, review-fix and PR-feedback appends; `references/guidance.md` section `## Guidance applied`): 1138b36
- Step 8: orchestrator `stageRuns` (keep list, kickoff `stageRuns: []`, `**Stage runs.**` paragraph in section 4) and `pipeline-spec.md` section 7 (state `stageRuns`, run record version 2 shape, sources, reader of versions 1 and 2, outcome after the merge): 4664a7d

Deviations from the plan (inside the planned files, or required by the plan's own check):

- `tests/test_design_agent.py` (not in the step's file list, but in its `Check:`) pinned the old wording `## Guidance not applied` as the last section; updated to the new wording `## Guidance not applied`, then, always, `## Guidance applied` as the last section.
- The shared sentence is appended after "Without the line there is no project guidance." and starts with "With or without it, ..." so it reads as applying to every run.

Checks: both step checks pass; `uv run ruff check .` passes.
