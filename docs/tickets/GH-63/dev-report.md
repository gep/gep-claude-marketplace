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
