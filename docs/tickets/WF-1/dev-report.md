# Dev report: WF-1

## Task T1

- Step 1: config key `workflowDir` - 2b3c60d (`TicketProject.read_config`, `templates/config.json`, `test_read_config_workflow_dir`)
- Step 2: guidance roles, file format and directory check - 3cfe64f (`gated_dev.guidance.GuidanceRoles`, `GuidanceProblem`, `GuidanceFile`, `GuidanceDir`, `tests/test_guidance.py`)

Checks: `test_launch_units.py` green (364 passed); `test_guidance.py` and `test_one_class_per_file.py` green (37 passed); `ruff check plugins/gated-dev-simple-workflow` clean. The full plugin suite shows 16 failures, all in `tests/test_flow_wait.py`; the same 16 fail on the base commit `fe2d27f` without these changes.

Deviations from the plan: none. Problem reasons carry a detail after a colon (for example `unexpected heading: ## other`), the reason prefix is the one named in the plan. `GuidanceRoles(agent)` also accepts a `plugin:` prefix on the agent name.

## Task T2

- Step 3: scaffold, CLI and entry stub - 2a7dec5 (`GuidanceScaffold`, `GuidanceCli`, `scripts/guidance.py`, ruff stub ignore in `pyproject.toml`, `GuidanceCliRunner` testkit helper, `Entrypoints.guidance()`, stub added to `EntryStubs.STUBS`, CLI and scaffold tests in `tests/test_guidance.py`, `test_314_guidance_stub_hands_over_to_the_real_package`)

Checks: `test_guidance.py`, `test_entry_stubs.py` and `test_one_class_per_file.py` green (85 passed); the full plugin suite shows 688 passed and the same 16 `tests/test_flow_wait.py` failures as on the base commit (the fake `git` there returns a relative `.git`, which breaks inside a linked worktree); `ruff check .` clean. A smoke run of `bash scripts/run.sh scripts/guidance.py check --cwd .` in the worktree exits 0 with no output.

Deviations from the plan: none. `GuidanceScaffold` has an instance method `text(role)` for the file text; `GuidanceCli` prints the config notice (legacy config location) to stderr.
