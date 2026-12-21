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
