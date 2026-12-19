# Dev report: WF-4

## Task T1

- Step 1 (config keys `design` and `models.design`): 5589ce5
- Step 2 (run record field `design`): abec6b2

Deviations from the plan: none. `modeHistory` entries are free-form string objects in `RunRecord`, so `by: design` was already accepted; tests were added for it. In `pipeline-spec.md` the state block's `modeHistory.by` and `stage` lists also name `design`.

Verification of the task: `uv run pytest plugins/gated-dev-simple-workflow --ignore=.../test_flow_wait.py` gave 902 passed; `uv run ruff check plugins/gated-dev-simple-workflow` passed.

## Task T2

- Step 3 (flow slot and waiting stages): 5ce2a1a
- Step 4 (guidance role `design` and the designer agent): 0bade3c

Deviations from the plan: none of substance. Small extras that follow from the steps: in `test_guidance.py` the unknown-file-name case used `design.md`, which is now a valid role file, so it uses `ideas.md`; the README paragraph on project guidance and the `guidance.md` sentence on `init` now say five files/roles; the docstring of `test_agent_guidance.py` says seven agents.

Verification of the task: full suite without `test_flow_wait.py` gave 920 passed; `uv run ruff check plugins/gated-dev-simple-workflow` passed. `test_flow_wait.py` (known issue #41) passed with 62 tests in a fresh clone of the ticket branch outside the repo.
