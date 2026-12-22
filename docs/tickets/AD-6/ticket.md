---
parent: AD-0
rank: 7
blockedBy: [AD-3, AD-5]
status: todo
---

# Scaffolding audit: find stages, tiers and modes that no longer earn their cost

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/59 (overview: issue #52)

## Why

The pipeline has three modes, three dev tiers, up to six stages and a 1,500-line README. Steps added for a weaker model become cost without benefit as models improve, and nothing in the plugin notices a stage or tier that has stopped finding anything.

## What to build

1. **Audit command.** `maint.py audit [--window N]` (read-only) over the run records on `origin/<base>` (version 2): per stage, mode and tier it prints runs, time and tokens, and what the step changed: spec → decisions raised; design → concept chosen other than the recommendation, revisions; review → findings by severity, rounds; tier → promotions and demotions; mode → raises. It marks a step `no-effect` when it ran at least N times (default 10) and changed nothing.
2. **Retrospective section.** `## Scaffolding` in the report: the audit's `no-effect` lines with a proposal (for example "light mode is never raised and its PRs get no feedback: consider `mode` rules that send more tickets to light"). Proposals for config go through the config-proposal channel; nothing is switched off automatically.
3. **Plugin side (author).** A short document `docs/scaffolding-review.md` in this repository: the questions to ask of the cross-install numbers each release (is the spec stage worth it in medium mode, are three tiers better than two, which stop points are always answered the same way), and the rule that a step is removed only with numbers.
4. **README diet.** Move the "Design decisions and history" section and the reference duplication out of the plugin README into `docs/`, leaving a user-facing README; `tests/test_readme.py` keeps checking what it checks.

## Out of scope

Removing a stage, tier or mode in this ticket. That needs numbers first.

## Acceptance criteria

- `maint.py audit` on fixtures prints the expected table and marks a never-finding review as `no-effect` only at or above the run threshold.
- It works with no run records (empty table, exit 0) and with version 1 records (fields missing → `unknown`, never `no-effect`).
- The retrospective report has the section; an empty one says `_None._`.
- The plugin README is shorter and every link to a moved section resolves.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
