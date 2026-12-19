# Dev report: WF-1

## Task T1

- Step 1: config key `workflowDir` - 2b3c60d (`TicketProject.read_config`, `templates/config.json`, `test_read_config_workflow_dir`)
- Step 2: guidance roles, file format and directory check - 3cfe64f (`gated_dev.guidance.GuidanceRoles`, `GuidanceProblem`, `GuidanceFile`, `GuidanceDir`, `tests/test_guidance.py`)

Checks: `test_launch_units.py` green (364 passed); `test_guidance.py` and `test_one_class_per_file.py` green (37 passed); `ruff check plugins/gated-dev-simple-workflow` clean. The full plugin suite shows 16 failures, all in `tests/test_flow_wait.py`; the same 16 fail on the base commit `fe2d27f` without these changes.

Deviations from the plan: none. Problem reasons carry a detail after a colon (for example `unexpected heading: ## other`), the reason prefix is the one named in the plan. `GuidanceRoles(agent)` also accepts a `plugin:` prefix on the agent name.
