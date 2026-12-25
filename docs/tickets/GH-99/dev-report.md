# Dev report: GH-99

## Task T1

Shared ticket text and the provisional flag.

- Step 1 (one place for the source text and its hash): `f2ac6dd`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "requirements or github or one_class"`: 756 passed, no existing test changed.
- Step 2 (store `provisional` with an answer): `ef15e38`. Check `uv run pytest` on `test_requirements_store.py` and `test_flow_requirements.py`: 188 passed. `-k "requirements or github or one_class or hygiene"`: 943 passed.
- `uv run ruff check .`: passed. The test runs used `env -u TYPESAFE_API_KEY`. The plan's `## Verification` runs after the last task.

Deviations from the plan: None.

For the review: a GitHub issue that is not eligible has an empty `blockedBy` in the listing (`GithubCandidates._entry`), so `_is_waiting` does not see its blocker. A listing opens questions for eligible tickets only; this matters for a `flow.py answer` given for a ticket that a later listing made ineligible. The code follows the plan's rule.

## Guidance applied

None

## Task T2

The seeding command.

- Step 3 (read a stored result for a run that starts): `90e2fae`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "preflight_seed or requirements or one_class"`: 437 passed.
- Step 4 (the command `preflight_seed.py`): `0ba3b75`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "preflight_seed or entry_stubs or one_class or hygiene"`: 266 passed; `run.sh preflight_seed.py --help` prints the usage.
- `uv run ruff check .`: passed. The test runs used `env -u TYPESAFE_API_KEY`. The plan's `## Verification` runs after the last task.

Deviations from the plan:

- `pyproject.toml` is not in the file list of step 4: the new entry stub is added to the ruff `per-file-ignores` of the other stubs (`UP031`, `UP036`), without which `uv run ruff check .` of the plan's verification fails.

For the later tasks and the review:

- `--source` with a GitHub tracker is a usage error only when there is a collected result: without one the command prints `none` first, as the order of work of step 4 says.
- `RequirementsStore.current` now returns None for a key that is no file name, where it raised `FlowError` before.

## Guidance applied

None

## Task T3

The counts in the run record.

- Step 5 (the `preflight` counts in `run.json`): `a802caf`. Check `uv run pytest plugins/gated-dev-simple-workflow/tests -q -k "run_record or audit or telemetry or corpus"`: 857 passed.
- `uv run ruff check .`: passed. The test run used `env -u TYPESAFE_API_KEY`. The plan's `## Verification` runs after the last task.

Deviations from the plan: None. The existing test of the optional keys is renamed and expects `design` and `preflight`, as step 5 says.

For the later tasks: `reopened` counts a `reopens` value only when it equals the question of a seeded entry character for character, so the orchestrator has to copy it unchanged.

## Guidance applied

None
