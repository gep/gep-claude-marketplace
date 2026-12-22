# Review: GH-74

## Critical

- plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md:127 — the documented block does not work as written (AC2): `CLAUDE_PLUGIN_ROOT` is not set in the developer's shell, so since the `&&` chaining of `899b3cd` the `init` line always fails (`bash: /scripts/run.sh: No such file or directory`, exit 127, reproduced in a scratch repository where `init` had already run); nothing is added, committed or pushed, the developer is left on `docs/guidance-files`, and a second paste stops at `git switch` because the branch now exists; `tests/test_guidance_init_docs.py:69` sets the variable and so hides it — write the line with `<plugin>` as the README does and say next to `<base>` what to put there (or drop the line from the block), and add a test that runs the whole block to the end without `CLAUDE_PLUGIN_ROOT` with `gh` stubbed.

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md:135 — the bullet names two reasons for `git switch` to fail, but it also refuses when an uncommitted change would be overwritten by `origin/<base>` (the case of "other uncommitted changes" on a checkout behind the base branch) — add that third reason.
- plugins/gated-dev-simple-workflow/tests/test_guidance_init_docs.py:23 — `section()` and `block()` are module-level helper functions, against the class rule of `CLAUDE.md` (other test files here do the same, and the plan asked for plain functions) — optionally move them into one helper class.

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
