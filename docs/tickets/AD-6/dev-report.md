# Dev report AD-6

## Task T1

Steps:

- Step 1, the audit classes: `4ee3a2e`
- Step 2, the `maint.py audit` command: `5f34030`

Checks:

- `uv run pytest` of `test_audit_units.py` and `test_one_class_per_file.py`: 66 passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2794 passed.
- `uv run ruff check .`: passed.
- `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py audit`: prints a table for this repository, exit 0.

Deviations from the plan: None.

Choices within the steps:

- A ticket whose `run.json` was removed from the base branch again is skipped without a warning: there is no record to read.
- A tier move whose `from` or `to` is not a known tier counts for neither side.
- A mode that a ticket was raised into has `raised to` above 0, so its result is `changed` (the plan's rule: any change above 0).

For step 3: `test_retro_skill.py::test_the_skill_uses_every_command_it_needs` now leaves `audit` out; step 3 removes that exception.

## Guidance applied

None

## Task T2

Steps:

- Step 3, `## Scaffolding` in the retrospective report: `99affbd`
- Step 4, `docs/scaffolding-review.md`: `941babc`

Checks:

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow -k "retro or audit or maint or proposals"`: 1035 passed.
- `uv run pytest plugins/gated-dev-simple-workflow/tests/test_scaffolding_review.py`: 7 passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow release`: 2999 passed.
- `uv run ruff check .` and `claude plugin validate .`: passed.

Deviations from the plan: None.

Choices within the steps:

- The rules of `## Scaffolding` are indented items under its line in the agent's report list, including the note that `no-effect` does not say that a mode or tier is useless (from the plan's Risks).
- Section 0 of the retro skill also says that a failed audit never stops the session, as an exception to the script rule above it.
- The spec-stage question in `docs/scaffolding-review.md` adds that heavy tickets are the harder ones, so the comparison with medium is not like for like.

## Guidance applied

None

## Task T3

Steps:

- Step 5, move the history out of the README, with a link check: `9101f3b`

Checks:

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow release`: 3026 passed.
- `uv run ruff check .` and `claude plugin validate .`: passed.
- The plan's history diff, against the merge base `424742d` (see below): only the changed link lines.
- `README.md` of the plugin: 1902 lines before, 1077 after this step.

Deviations from the plan: None.

Choices within the step:

- The plan's history diff names `origin/main`, which has moved since the branch was made. It was run against the merge base.
- `docs/history.md` ends with a blank line, so that the diff stays clean and step 7 can append its section.
- In `test_run_record_skill.py` the two checks of the whole README text (`scripts/run_record.py`, `no absolute path`) stay on the README; the heading and `RunRecord` are read from the history.
- `test_the_readme_no_longer_says_the_maintenance_sessions_have_no_logic` scans both files.
- Test functions that now read only the history are named after it, not after the README.

For the merge with the base branch (not part of this task):

- `origin/main` added "Cold-start bootstrap (December 2026)" to the README history and `bootstrap/` to a fence sentence in an older entry. Both belong in `docs/history.md`, the new entry at its end.
- Its `test_ticket_init_docs.py` reads that entry from the README and has to read `HISTORY`.

## Guidance applied

None
