# Dev report: GH-103

## Task T1

### Steps

- Step 1, the config key `pluginFeedback`: `b05fbf3`
- Step 2, from a note to the issue text: `29b8ce4`

### Checks

- Step 1 check (`test_plugin_feedback_config.py`, `test_launch_units.py`,
  `test_telemetry_config.py`, `test_config_proposal.py`): 614 passed.
- Step 2 check (`test_feedback_issue.py`, `test_plugin_feedback.py`,
  `test_plugin_notes.py`, `test_retro_check.py`, `test_one_class_per_file.py`):
  202 passed.
- `uv run ruff check .`: passed.
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`
  (with the content of both steps): 4418 passed.

The plan's `## Verification` commands run after the last task.

### Deviations from the plan

None. One choice the plan leaves open: when an item of a note starts on the line
after its label, `PluginNote.values()` drops the empty first line, so the field
of the issue does not start with a blank line.

## Guidance applied

- G-dev-1
