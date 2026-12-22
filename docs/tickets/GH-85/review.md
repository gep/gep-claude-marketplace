# Review: GH-85

## Critical

None

## Important

- plugins/gated-dev-simple-workflow/README.md:2014 — the branch no longer merges into `origin/main` (now at 17ac6cb: AD-6 moved the plugin history to `plugins/gated-dev-simple-workflow/docs/history.md`, and release 1.15.0 changed the manifests), so the PR would open with conflicts in this file, `.claude-plugin/marketplace.json` and `plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json` — merge `origin/main` into the ticket branch (no rebase), keep the base's version values with this branch's descriptions, put the history entry where the base's `CLAUDE.md` now says (`docs/history.md`, adjusting `test_readme_records_the_decisions`), then run the plan's verification again

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:442 — when GitHub says `CONFLICTING` but the local merge is clean (for example a `merge=union` attribute, which GitHub does not apply), nothing is pushed and no notification is sent, so the PR stays unmergeable until the base moves (the plan lists this risk) — notify with `hooks/notify.py` there, or verify and push the clean merge commit
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:446 — verification on the merge commit can leave tracked files changed (formatter, lockfile) and 9f has no leftover check: the changes follow the switch back to the branch (the next conflict then asks "worktree in use" and 9d keeps the worktree), or the switch is refused and HEAD stays detached for later feedback rounds — check `git status --porcelain` after verification and ask (step 7) before the push
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:427 — "Read the config again (section 0)" leads to section 0's "report it and stop" for an invalid value, while this step and 9c step 2 carry on (counted as `false` or as the limit reached) — say that during a running watch these two rules replace the stop of section 0
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:431 — a PR retargeted on GitHub (for example a stacked PR whose parent was merged) asks because `baseRefName` differs from `baseBranch`, but **Take over manually** then tells the developer to merge `origin/<baseBranch>`, the old base — name `baseRefName` in the question and in the take-over text for this case

## Guidance applied

None

VERDICT: CHANGES_REQUIRED
