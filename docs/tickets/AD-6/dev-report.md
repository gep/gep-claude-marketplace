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
