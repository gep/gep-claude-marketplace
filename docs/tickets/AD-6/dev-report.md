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

## Task T4

Steps:

- Step 6, cut the README text the references already hold: `f94c984`
- Step 7, document the audit: `aa3a9a4`

Checks:

- Step 6: `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 2847 passed, with no change to a test file.
- `README.md` of the plugin: 964 lines after step 6, 974 after step 7 (1902 before the ticket).
- Step 7: `git diff` of the JSON files against the merge base adds or removes no `"version"` line. Against `origin/main`, which has released since, the version fields differ.

Deviations from the plan: None.

Choices within the steps:

- Facts moved to a reference before the cut: the driver's notifications and the known limits to `flow.md`; `--status` listing Jira warnings to `jira.md`.
- The literal `"outcomeDays": 14` default and the word `autoApprove` stay in the README's Configuration section, because README tests name them.
- The Jira paragraph on assignment and comments stays: it is not in the cut list and says how to turn both off.
- The README's CLAUDE.md review section now says how to undo a delivered change (`git revert`).
- The history entry does not link to `docs/scaffolding-review.md`, which is outside the installed plugin.

## Steps done

- Step 1, the audit classes: `4ee3a2e`
- Step 2, the `maint.py audit` command: `5f34030`
- Step 3, `## Scaffolding` in the retrospective report: `99affbd`
- Step 4, `docs/scaffolding-review.md`: `941babc`
- Step 5, the history moved out of the README: `9101f3b`
- Step 6, the README cut: `f94c984`
- Step 7, the audit documented: `aa3a9a4`

## Verification

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 3697 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py audit`: printed a table, exit 0; `git status --porcelain` was the same before and after.

## Deviations from the plan

None.

For the merge with the base branch (not part of this ticket's steps):

- `origin/main` added the `/ticket-init` bootstrap. It edits README passages that step 6 shortened (Configuration, Project guidance, Maintenance sessions, Retrospective), adds a `Bootstrap` section, and changes `CLAUDE.md` and both plugin descriptions, so conflicts are to be expected.
- Its history entry belongs in `docs/history.md` (see also the notes of task T3).
- It adds `firstAfter` to the `retro` default that the shortened Configuration line quotes.

## Guidance applied

None

## Review fixes round 1

Important findings fixed:

- "plugins/gated-dev-simple-workflow/docs/history.md:167 — "Known limits and open questions are in [Running a whole parent](../README.md#running-a-whole-parent)" is now false": the link points to `skills/ticket/references/flow.md#known-limits`, and its text names the flow reference: `8860d5e`
- "plugins/gated-dev-simple-workflow/README.md:687 — the new audit paragraph and code block split the Retrospective text": the paragraph and the block moved, unchanged, to the end of the Retrospective section, below the delivery and config proposal paragraphs: `96de46b`

Minor findings are left alone.

Verification:

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: 3697 passed, 1 skipped, 64 deselected.
- `uv run ruff check .`: passed.
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py audit`: printed a table, exit 0; `git status --porcelain` was empty before and after.

## Guidance applied

None
