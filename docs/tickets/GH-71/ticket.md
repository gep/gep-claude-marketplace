---
parent: AD-0
rank: 0
blockedBy: []
status: todo
---

# A committed plan holds machine-local absolute paths and nothing stops that in a public repo

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/71 (defect found by the AD-2 dogfood run; run in the AD-0 flow)

## What happened

`docs/tickets/AD-3/plan.md` on `main` has machine-local absolute paths in 4 lines (213 to 216, in `## Verification`), where AD-7's plan used `<WORKTREE>`. The repository is public. The planner agent and the reviewer have no rule about it, so it passed the plan stage and the review of AD-3 (1 round, PASS). The retrospective dry run noticed it under `## Not changed`; the merged retro 1 did not name it. Only one ticket shows it, so no guidance rule was made.

Check: `git show origin/main:docs/tickets/AD-3/plan.md | grep -cE '/(Users|home)/[A-Za-z0-9_]'` prints 4.

## Expected

- The path is replaced by a placeholder such as `<WORKTREE>` in `docs/tickets/AD-3/plan.md`.
- The planner agent is told to write `<WORKTREE>` (never an absolute machine path) in `plan.md`, or the reviewer checks committed stage files for `/Users/` and `/home/` paths and reports them.

## Where

- `docs/tickets/AD-3/plan.md`
- `plugins/gated-dev-simple-workflow/agents/ticket-planner.md`
- `plugins/gated-dev-simple-workflow/agents/ticket-reviewer.md`

## Found in

`docs/workflow/dogfood-1.md` (Defects, #2), ticket AD-2, issue #55.
