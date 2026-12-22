---
parent: AD-0
rank: 3
blockedBy: []
status: todo
---

# Prove the loop once: run the retrospective and the CLAUDE.md review on real tickets

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/55 (overview: issue #52)

## Why

The self-improving loop (run record → retrospective → guidance → next tickets) has no recorded real run. In this repository `docs/tickets/WF-1..6` have no `run.json` and there is no `docs/workflow/`. Everything built on top of the loop (the other tickets of this set) assumes it produces useful rules. Check that first.

## What to do

This is a run-and-report ticket; code changes only for defects it finds.

1. Run at least 3 real tickets of this repository through `/ticket` on the current plugin version so each commits a `run.json`.
2. Run `guidance.py init`, then `/ticket-retro --force --dry-run`, then a real `/ticket-retro --force` with `retro.autoApply: false` (PR).
3. Run `/claude-md-review --force --dry-run` and one real review.
4. Write `docs/workflow/dogfood-1.md`: what each session produced, time and number of stops, every rule proposed with a judgement (useful, obvious, wrong), every failure or confusing step, and whether two tickets of evidence was too strict or too loose for a small window.
5. File one issue per defect found; list them in the report.

## Out of scope

New features. Changing the evidence rule or the limits (propose in the report).

## Acceptance criteria

- At least 3 `run.json` files and one `retro-1.md` are on the base branch.
- `maint/log.json` has one `retro` entry and the due check counts from it.
- The dogfood report exists, with a clear statement: does the retrospective produce rules a developer would have written by hand, yes or no, with examples.
- Each defect has an issue.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
