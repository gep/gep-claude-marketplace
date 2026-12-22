---
parent: AD-0
rank: 13
blockedBy: []
status: todo
---

# /claude-md-review --dry-run reviews a stale CLAUDE.md and does not say so

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/76 (defect found by the AD-2 dogfood run; run in the AD-0 flow)

## What happened

`skills/claude-md-review/SKILL.md` section 6 says the dry run runs no `git fetch` and works on `<cwd>` as it is. In AD-2 the main checkout was at `b29f0d8`, 46 commits behind `origin/main`. The steward reviewed that older `CLAUDE.md`: 7 findings, of which 4 were already fixed on `origin/main` (by `1fea184`, `712bbb8`, `d9d8e38`). The report states the gap in its `## Window` paragraph, but the findings still read as current ("Stale", "Missing"). The retrospective dry run does not have this problem: it archives `<workflowDir>` at the corpus's `to` commit.

Source: `docs/tickets/AD-2/notes/claude-md-dry-run.md`.

## Expected

The dry run either reads the targets at the base ref (`git show <baseRef>:CLAUDE.md`, as the retrospective dry run does with `git archive`), or prints, before the agent starts, how many commits `<cwd>` is behind the base and that findings may be out of date.

## Where

- `plugins/gated-dev-simple-workflow/skills/claude-md-review/SKILL.md` (section 6)
- `plugins/gated-dev-simple-workflow/agents/claude-md-steward.md`

## Found in

`docs/workflow/dogfood-1.md` (Defects, #7), ticket AD-2, issue #55.
