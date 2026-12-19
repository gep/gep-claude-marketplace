# Dev report: WF-4

## Task T1

- Step 1 (config keys `design` and `models.design`): 5589ce5
- Step 2 (run record field `design`): abec6b2

Deviations from the plan: none. `modeHistory` entries are free-form string objects in `RunRecord`, so `by: design` was already accepted; tests were added for it. In `pipeline-spec.md` the state block's `modeHistory.by` and `stage` lists also name `design`.

Verification of the task: `uv run pytest plugins/gated-dev-simple-workflow --ignore=.../test_flow_wait.py` gave 902 passed; `uv run ruff check plugins/gated-dev-simple-workflow` passed.
