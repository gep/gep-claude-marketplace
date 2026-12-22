# Dev report: AD-1

## Task T1

Due rule and maintenance kind.

Steps done:

- Step 1 (`retro.firstAfter`): 3d94366
- Step 2 (maintenance kind `bootstrap`): fb5553a

Checks:

- Plugin test suite before the first change: 1967 passed.
- Step 1 check (`test_maint_config.py`, `test_maint_due.py`, `test_maint_cli.py`, `test_launch_units.py`): 574 passed.
- Step 2 check (`env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 2012 passed.
- `uv run ruff check .`: passed.

Deviations from the plan (existing tests changed beyond the ones the steps name; each follows directly from the planned behaviour):

- `test_due_fetch_sees_the_ticket_that_only_the_remote_has` (step 1): 9 tickets without a retro entry are now due. Its setup sets `retro.firstAfter: 10`; its assertions are unchanged.
- `test_status_prints_one_line_per_kind_with_log_state_running_and_pr` (step 2): `status` prints a third line, for `bootstrap`.
- `test_a_table_passed_to_the_constructor_adds_a_kind` and `test_ensure_config_adds_the_missing_maintenance_keys_and_keeps_the_set_ones` (step 2): the kind list and the added keys now include `bootstrap`.

## Guidance applied

None

## Task T2

Guidance origin and bootstrap check.

Steps done:

- Step 3 (the `bootstrap` origin): 132d8d7
- Step 4 (`WorktreeDiff`): 7370841
- Step 5 (`guidance.py check --bootstrap`): b688eba

Checks:

- Plugin test suite before the first change of this task: 2012 passed.
- Step 3 check (`test_guidance.py`, `test_guidance_rules.py`, `test_retro_check.py`): 133 passed.
- Step 4 check (`test_worktree_diff.py`, `test_retro_check.py`, `test_guidance_retro_cli.py`, with `test_one_class_per_file.py`): 100 passed.
- Step 5 check (`env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`): 2142 passed. After moving the new option checks into `parse_args` (no new classmethod), the guidance tests and the repo-wide text tests ran again: 261 passed.
- `uv run ruff check .`: passed.

Deviations from the plan:

- `WorktreeDiff` has one method beyond the list of step 4, `outside(changes, free=, kept=)`: the rule for changed paths, shared by `RetroCheck` and `BootstrapCheck` instead of written twice. Messages are unchanged.
- `--files` with a path that is not a directory is an error (exit 2); the plan does not say.
- No existing assertion changed; existing test files only got new cases.

Note for later tasks and the review: every check of a guidance file (this one and the retrospective's) reads the rules only. Free text before the first rule is allowed by the file format and is checked neither for evidence nor for forbidden phrases, so the developer's review of the PR is the safeguard there.

## Guidance applied

None
