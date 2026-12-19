## Critical

None

## Important

- plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/ticket_project.py:238 — `_read_workflow_dir` rejects a `workflowDir` that is inside or equal to `ticketsDir`, but accepts one that contains `ticketsDir` (checked: `{"workflowDir": "docs"}` with the default `ticketsDir` `docs/tickets` is accepted). The ticket's own stage files then sit under `workflowDir`, so SKILL.md section 8 adds `WORKFLOW_DIR` on every review and the reviewer must flag every `docs/tickets/<KEY>/*` file as Critical, and the section 4 scope check text ("a change under `<workflowDir>`" fails the stage) contradicts the `<ticketsDir>/<KEY>/` allowance. The ticket directory must never lie under `workflowDir` — also reject `ticketsDir` inside `workflowDir` (compare `tickets[: len(parts)] == parts`), word the error and the `config.md`/`guidance.md`/SKILL.md section 0 text as "the two directories must not contain each other", and add a test case.

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_file.py:62 — a `* ` or `+ ` bullet at column 0 is not treated as a rule: before the first rule it passes as free text (the rule is silently never checked), afterwards it is only reported as "text outside a rule" — report "rule without id" for `*`/`+` bullets too, or say so in the reason.
- plugins/gated-dev-simple-workflow/scripts/gated_dev/guidance/guidance_dir.py:25 — every entry other than the four role files is "unknown file name", so a stray `.DS_Store` (or an editor's `.swp` file) gives a kickoff warning in the PR's Skipped checks — consider ignoring dot files (the spec says "any entry", so this is a judgement call).
- plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md:20 — "a ticket runs with the guidance of the branch it started from" is only true until a dev stage edits `<workflowDir>/guidance/` in the worktree: later stages (the reviewer's `review.md`) read the changed copy, and the kickoff check is not repeated. The spec fixes the worktree copy and the reviewer's Critical finding catches the change, so this is a wording point: say that a change in the branch is a review finding and takes effect for later stages of the run, or pass the base-ref copy.

Verification run by the reviewer: `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow --deselect .../tests/test_flow_wait.py` 680 passed, `uv run ruff check .` clean (as decided, `test_flow_wait.py` not run in the worktree; the dev report records 61 passed in a fresh clone and lists it under Skipped checks). All acceptance criteria 1 to 11 are met otherwise; versions are consistent (plugin 1.2.0 in `plugin.json` and the catalog, `metadata.version` 1.3.0).

VERDICT: CHANGES_REQUIRED
