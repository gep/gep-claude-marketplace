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
