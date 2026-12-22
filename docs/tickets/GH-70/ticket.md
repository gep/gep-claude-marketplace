---
parent: AD-0
rank: 0
blockedBy: []
status: todo
---

# IsolatedEnv.clean keeps TICKET_FLOW_KEY, so test_notify fails in every launcher-started session

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/70 (defect found by the AD-2 dogfood run; run in the AD-0 flow)

## What happened

Sessions started by the launcher set `TICKET_FLOW_KEY`. `IsolatedEnv.clean` removes only `GATE_*`, `TYPESAFE_*` and `CLAUDE_PROJECT_DIR`, so the variable reaches the subprocess of `tests/test_notify.py::test_silent_without_ticket_flow_key`, which expects it unset, and the test fails for a reason unrelated to the change.

- AD-7 `dev-report.md`: "1699 passed and 1 failed", and the final verification "1763 passed, 1 failed" with the planned command.
- AD-3 `dev-report.md`: every full-suite run was made with `TICKET_FLOW_KEY` and `TYPESAFE_API_KEY` unset.
- Reproduced on the AD-2 branch: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_notify.py` gives 1 failed, 15 passed.
- Retro 1 (`docs/workflow/retro/retro-1.md`) added the rule G-plan-1 to `docs/workflow/guidance/plan.md` as a workaround.

## Expected

The test suite passes in a launcher-started session without unsetting variables by hand. `IsolatedEnv.clean` also drops `TICKET_FLOW_KEY` (the tests that need it pass it as an overlay, as `test_notify.py` already does). After that, G-plan-1 in `docs/workflow/guidance/plan.md` and the test-command note proposed for `CLAUDE.md` are no longer needed.

## Where

- `plugins/gated-dev-simple-workflow/tests/gd_testkit/isolated_env.py`
- `plugins/gated-dev-simple-workflow/tests/test_notify.py`
- `docs/workflow/guidance/plan.md` (G-plan-1, to remove afterwards)

## Found in

`docs/workflow/dogfood-1.md` (Defects, #1), ticket AD-2, issue #55.
