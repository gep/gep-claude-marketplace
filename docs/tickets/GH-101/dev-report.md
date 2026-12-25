# Dev report: GH-101

## Task T1

### Steps done

- Step 1, the classes that read and check the section: 14a5473
- Step 2, the check in `guidance.py check --retro`: 311d405

### Checks

- Step 1 check (`test_plugin_notes.py`, `test_claude_md_units.py`, `test_claude_md_check.py`, `test_one_class_per_file.py`): 167 passed; `uv run ruff check .`: All checks passed.
- Step 2 check (the files the plan lists, plus `test_plugin_notes.py` and `test_one_class_per_file.py`): 450 passed; `uv run ruff check .`: All checks passed.

### Deviations from the plan

- `ReportSection` has one public method the plan does not list, `heading() -> int | None`: the empty-section problem needs the heading line, which `lines()` does not give.

### Choices the plan left open (for the documents of task T2)

- Blank lines neither start nor end a run of unknown lines, so a fenced block with blank lines is one problem.
- A label written three times is reported once, at the second one; only the first one is judged for an empty value and evidence keys.
- Without notes, one `None` form is accepted; a second one is `text outside a note`.

## Guidance applied

None

## Steps done

- Step 1, the classes that read and check the section: 14a5473
- Step 2, the check in `guidance.py check --retro`: 311d405
- Step 3, the agent writes the section: b5e7609
- Step 4, skill, references, README, CLAUDE.md and history: 80b566e

## Verification

- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow -q`: exit 0, 4102 passed in 11:29.
- `uv run ruff check .`: All checks passed.
- `claude plugin validate .`: Validation passed.
- `jq . .claude-plugin/marketplace.json > /dev/null`: exit 0.
- `git diff origin/main...HEAD -- <plugin.json> <marketplace.json> | grep -E '^[+-].*"version"'`: prints nothing, exit 1 (as expected).

## Deviations from the plan

- `ReportSection` has one public method the plan does not list, `heading() -> int | None` (see task T1).
- The version check ran as `git diff origin/main...HEAD` (spec criterion 13) instead of `git diff origin/main`, as recorded in `decisions.md`: `origin/main` moved during the run.

## Guidance applied

- G-dev-1
