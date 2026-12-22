# Review: GH-74

## Critical

None

## Important

- plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md:126 — the block does not stop when `git switch` fails, and line 144 ("A later change by hand takes the same way") leads straight to that: `docs/guidance-files` still exists after the first use, so `git switch -c` fails, the following `git commit` lands on the current branch (for example `main`) and `git push -u origin docs/guidance-files` pushes the old branch (reproduced in a scratch repository); a refused switch because `origin/<base>` already has one of the untracked files ends the same way — say to stop at the first failing command (or chain the lines after `git switch` with `&&`) and, for a later change, to use a branch name that does not exist yet (and a commit message that fits a change), keeping `tests/test_guidance_init_docs.py` in step.

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md:127 — this block is for the developer to run, but `CLAUDE_PLUGIN_ROOT` is not set in their shell, so the `init` line fails as written when pasted (harmless when `init` already ran) — say next to `<base>` what to put there (the plugin directory, `<plugin>` as in the README).

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
