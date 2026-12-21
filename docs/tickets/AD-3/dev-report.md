# Dev report: AD-3

## Task T1

- Step 1: run record reader version 2 (`RunRecord` reads versions 1 and 2, `stages`, `guidance.applied`; mixed window test in `test_maint_corpus.py`): a432bdc
- Step 2: writer `stages` from `state.stageRuns` (`StageRuns`): a29bb81
- Step 3: writer `guidance.applied` from committed stage files (`AppliedGuidance`): 28242b2

Deviations from the plan: none.

Checks: the step checks pass. The full plugin suite (run with `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY` unset) has one failure,
`test_run_record_skill.py::test_pipeline_spec_shape_block_lists_exactly_the_record_keys_in_order`: it compares the record shape block of
`pipeline-spec.md` with `RunRecord.KEYS`, and that document is updated in task T4 (step 8). Not touched here, as planned.
