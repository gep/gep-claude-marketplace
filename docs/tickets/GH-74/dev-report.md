# Dev report: GH-74

## Steps done

- Step 1, `guidance.py init` names the next step: `0457ff9`
- Step 2, document the way from `init` to the base branch: `e47e412`

## Verification

Run at `3841a61`:

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: passed (4092 passed, 1 skipped, 64 deselected)
- `uv run ruff check .`: passed
- `claude plugin validate .`: passed

## Deviations from the plan

- `3841a61` removes the section "Cold-start bootstrap (December 2026)" from the
  plugin README, which the plan does not ask for. It was a verbatim copy of the
  section in `docs/history.md` and already failed
  `test_the_readme_holds_no_history_section` on the branch base (`17ac6cb`), so
  the check of step 2 could not pass. `origin/main` no longer has the section
  either. No test was changed for this.
- `origin/main` has moved on since the branch base (PR #90, release
  `gated-dev-simple-workflow` 1.16.0) and changes the plugin README, `SKILL.md`
  and other files. It was not merged into this branch.

## Guidance applied

None

## Review fixes round 1

- Important, `skills/ticket/references/guidance.md:126` (the block does not stop
  when `git switch` fails): `899b3cd`. The lines of the block are chained with
  `&&`, a bullet says when `git switch` fails, and a later change uses a branch
  name that does not exist yet and a commit message that says what changed.
  `tests/test_guidance_init_docs.py` runs the block in `bash` with the branch
  already there and `gh` stubbed, and checks that nothing is committed or
  pushed.

The minor finding (`CLAUDE_PLUGIN_ROOT` is not set in the developer's shell)
was left alone.

Verification, run on the tree committed as `899b3cd`:

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: passed (4094 passed, 1 skipped, 64 deselected)
- `uv run ruff check .`: passed
- `claude plugin validate .`: passed

## Guidance applied

None

## Review fixes round 2

- Critical, `skills/ticket/references/guidance.md:127` (the block fails at the
  `init` line because `CLAUDE_PLUGIN_ROOT` is not set in the developer's
  shell): `03c2d53`. The line uses `<plugin>` like the README, in quotes so that a
  path with spaces works, and the text above the block says what to put for
  `<base>`, `<plugin>` and `<workflowDir>`.
  `tests/test_guidance_init_docs.py` now runs the whole block to
  `gh pr create` without `CLAUDE_PLUGIN_ROOT` and with `gh` stubbed, in a
  checkout where `init` already ran and which has other uncommitted changes.
  The test failed with exit 127 before the fix. The test for an existing branch
  no longer sets the variable either.

This was the minor finding left alone in round 1. The two minor findings of
round 2 were left alone; the new test code uses a helper class
(`DeveloperShell`).

Verification, run on the tree committed as `03c2d53`:

- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest`: passed (4096 passed, 1 skipped, 64 deselected)
- `uv run ruff check .`: passed
- `claude plugin validate .`: passed

## Guidance applied

None
