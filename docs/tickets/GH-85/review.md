# Review: GH-85

## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:443 — when GitHub says `CONFLICTING` but the local merge is clean (for example a `merge=union` attribute, which GitHub does not apply), nothing is pushed and no notification is sent, so the PR stays unmergeable until the base moves (the plan lists this risk) — notify with `hooks/notify.py` there, or verify and push the clean merge commit
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:447 — verification on the merge commit can leave tracked files changed (formatter, lockfile) and 9f has no leftover check: the changes follow the switch back to the branch (the next conflict then asks "worktree in use" and 9d keeps the worktree), or the switch is refused and HEAD stays detached for later feedback rounds — check `git status --porcelain` after verification and ask (step 7) before the push
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:428 — "Read the config again (section 0)" leads to section 0's "report it and stop" for an invalid value, while this step and 9c step 2 carry on (counted as `false` or as the limit reached) — say that during a running watch these two rules replace the stop of section 0
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:432 — a PR retargeted on GitHub (for example a stacked PR whose parent was merged) asks because `baseRefName` differs from `baseBranch`, but **Take over manually** then tells the developer to merge `origin/<baseBranch>`, the old base — name `baseRefName` in the question and in the take-over text for this case
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:432 — a clean branch with commits that are not on `origin/<branch>` does not count as in use, so a developer's unpushed commit (for example after **Take over manually**) is published with the resolution's push without being named — list `git log origin/<branch>..<branch>` in the report and PR comment, or ask when it holds commits the pipeline did not make

## Guidance applied

None

VERDICT: PASS
