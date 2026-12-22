# GH-63: dev report

## Task T1

Config and launcher.

- Step 1, tracker config with a type `github` (new `scripts/gated_dev/launch/tracker_config.py`): `a12a6db`
- Step 2, launcher messages name the configured tracker: `842b407`

Checks:

- Step 1: `uv run pytest` on `test_tracker_config.py`, `test_launch_units.py`, `test_launch_cli.py`, `test_one_class_per_file.py`: 493 passed. `uv run ruff check .`: passed.
- Step 2: `uv run pytest` on `test_launch_cli.py`, `test_launch_units.py`: 470 passed. `uv run ruff check .`: passed.
- After both steps: every test file of the plugin that names `tracker`: 783 passed. The plan's `## Verification` runs after the last task.

Deviations from the plan: none. One small local choice: a `tracker.type` that is not a string (a list or object) now gets the "is not supported" message.

## Guidance applied

None

## Task T2

GitHub flow in `flow.py`.

- Step 3, flow set names, state file stem, repository of `origin` (`github_flow_set.py`, `flow_state.py`, `origin_repo.py`): `6d775ce`
- Step 4, `GithubIssues` and `GithubCandidates` with the fake `gh` helper: `f073663`
- Step 5, `flow.py candidates` and `launch` with a GitHub tracker: `f8d33f5`

Checks:

- Step 3: `uv run pytest` on `test_github_flow_set.py`, `test_flow_units.py`, `test_one_class_per_file.py`: 105 passed.
- Step 4: `uv run pytest` on `test_github_flow.py`, `test_one_class_per_file.py`: 65 passed.
- Step 5: `uv run pytest` on `test_github_flow.py`, `test_github_flow_set.py`, `test_flow_files.py`, `test_flow_units.py`, `test_flow_wait.py`, `test_flow_skill.py`, `test_one_class_per_file.py`: 275 passed.
- `uv run ruff check .` passed at each step.
- After the steps: every test file of the plugin that names `flow`, plus `test_tracker_config.py`: 1653 passed. The plan's `## Verification` runs after the last task.
- `GithubIssues` and `GithubCandidates` (not `flow.py`) run once against this repository with the real `gh`, GET requests only: a label set and two issues without sub-issues answered as expected, an unknown label gave the error. Not covered live: a set with sub-issues, a milestone, a blocker, an untrusted author.

Deviations from the plan: none in approach or files. Choices where the plan was open:

- An issue GitHub answers from another repository (it was transferred) is refused by `launch` too, not only by `candidates`.
- `GH-0` and keys with leading zeros (`GH-012`) are refused, because they would be a second key for the same issue. With a GitHub tracker `launch`, `skip` and `retry` take only `GH-<n>`, also when `keyPattern` allows more.
- A label or milestone name with undecodable bytes is refused like one with a control character.
- `blockedBy` lists only blockers that still block, so one this flow saw merged is left out. `source.url` is null for a label, because the API gives no page URL.
- `candidates` with a Jira tracker still refuses and names `flow.jql`; the message now says "with a jira tracker".

## Guidance applied

None
