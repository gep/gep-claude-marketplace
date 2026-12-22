---
parent: AD-0
rank: 5
blockedBy: [AD-3]
status: todo
---

# Config proposals from the retrospective, applied with the developer's approval

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/57 (overview: issue #52)

## Why

Only prose guidance adapts. The settings that decide cost and safety per project (`modeRules`, `riskPaths`, `devTier`, `design.rules`, `design.paths`, `setupCommand`, `formatCommand`) stay as first written. The retrospective is rightly forbidden to put such things into guidance; it needs a separate channel with a person in it.

## What to build

1. **Report section.** The retrospective report gets `## Config proposals`: each `{key, current, proposed, evidence: [KEY, KEY], reason}`, at least two tickets of evidence, as for rules. Examples: a path where reviews keep finding critical issues → `riskPaths`; light tickets raised to medium again and again for one kind of change → a `modeRules` sentence; pawn promoted to workhorse repeatedly for one task kind → a `modeRules` / tier sentence.
2. **Committed proposals file.** `<workflowDir>/config-proposals.json` (written by the retrospective session with a deterministic check: known keys only, valid values, evidence keys in the corpus). Config is local and git-ignored, so proposals travel through the repository and each clone applies them.
3. **Applying.** New command `launch.py --apply-proposals [--dry-run]` and a prompt at the start of `/ticket` and `/ticket-flow` when unapplied proposals exist: one multi-select question listing each proposal with its evidence; accepted ones are written to the local config, each answer (accepted or declined) is remembered locally so it is not asked again.
4. **Never proposed:** `models.*`, `autoMerge`, `autoApprovePlan`, `design.autoApprove`, `autoResolveConflicts`, `retro.autoApply`, `tracker`, lowering a mode, removing an entry of `riskPaths`. The check rejects them.

## Out of scope

Applying anything without the developer's answer. A shared committed config.

## Acceptance criteria

- A proposal with one ticket of evidence, an unknown key or a forbidden key fails the check and the session falls back as for guidance problems.
- Accepted proposals appear in the local config; declined ones are not asked again; `--dry-run` writes nothing.
- A clone that never saw the retrospective session is offered the proposals after it fetches the base branch.
- `--auto-approve` runs do not answer the question: they skip it with one line.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
