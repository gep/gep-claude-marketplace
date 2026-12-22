---
parent: AD-0
rank: 11
blockedBy: []
status: todo
---

# The documented flow has no step that brings the output of guidance.py init to the base branch

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/74 (defect found by the AD-2 dogfood run; run in the AD-0 flow)

## What happened

`guidance.py init` creates the five role files in the checkout and prints one `{"created": ...}` line per file. The guidance reference and the skills describe nothing after that: a guidance file only counts once it is on the base branch, because tickets read the worktree's copy. The developer made a branch and PR #64 (`docs(AD-2): scaffold the stage agents' guidance files`, commit `2b2d353`) by hand.

## Expected

The flow says what follows `init`: for example "commit the files on a branch and open a PR", or `init` has a `--pr` mode (or a launcher kind) that does it the way the maintenance sessions deliver their output.

## Where

- `plugins/gated-dev-simple-workflow/skills/ticket/references/guidance.md` (section `guidance.py`, `init`)
- `plugins/gated-dev-simple-workflow/scripts/guidance.py`
- `plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md` (section 3, step 6, guidance)

## Found in

`docs/workflow/dogfood-1.md` (Defects, #5), ticket AD-2, issue #55.
