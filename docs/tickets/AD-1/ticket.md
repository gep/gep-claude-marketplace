---
parent: AD-0
rank: 2
blockedBy: [AD-7]
status: todo
---

# Cold-start bootstrap: seed guidance and config from the repository (`/ticket-init`)

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/54 (overview: issue #52)

## Why

A fresh install adapts too slowly. Guidance starts empty and the first retrospective is due after 10 merged tickets (`retro.every: 10`), so a new project runs for weeks on the generic agent files only. Most of what the first retrospectives would learn is already in the repository: CI config, lint and format setup, test commands, past PR review comments.

## What to build

1. **Skill `/ticket-init [--dry-run] [--force]`** and an agent `ticket-bootstrap` (model key `models.bootstrap`, default `opus`). It runs once per project, in a maintenance worktree (new maintenance kind `bootstrap`, on the base of `maint.py` / `launch.py --maint`), and is delivered as a PR (never an automatic merge).
2. **Inputs the agent reads** (read-only): the tree, CLAUDE.md files, CI workflow files, lint/format/test configuration, package manifests, the last N merged PRs with their review comments (`gh`, N configurable, default 30; skipped with one warning when `gh` cannot answer), and `git log` of the base branch.
3. **Outputs:**
   - seeded `<workflowDir>/guidance/<role>.md` rules with a new origin `(bootstrap: <evidence>)`, where evidence is a repo path or a PR number; `guidance.py check` accepts the origin; the retrospective may change or remove such rules like `retro-<n>` rules;
   - a config proposal for `setupCommand`, `formatCommand`, `riskPaths`, `modeRules` and `design.paths`, printed in the report and applied to the local config only after the developer confirms each key (one question, multi-select);
   - a report `<workflowDir>/bootstrap/report.md`: `## Sources`, `## Rules seeded`, `## Config proposed`, `## Not enough evidence`.
4. **Trigger.** `/ticket` and `/ticket-flow` print one line when no guidance directory and no bootstrap log entry exist: `No project guidance yet: run /ticket-init`. Never a stop.
5. **Faster first retrospective.** New key `retro.firstAfter` (default `3`): the first retrospective is due after that many completed tickets; later ones after `retro.every`.
6. The forbidden-rule check of `guidance.py check --retro` applies to bootstrap rules too.

## Out of scope

Writing or changing CLAUDE.md (the CLAUDE.md review does that; `/init` creates one). Product code. Any tracker.

## Acceptance criteria

- On a repository with CI and lint config, `/ticket-init --dry-run` prints proposed rules, each with evidence that exists, and changes nothing.
- A real run opens one PR with guidance files and the report; `guidance.py check` passes on it.
- A second run without `--force` refuses and names the earlier run.
- No config key is written without the developer's confirmation.
- `maint.py due --kind retro` is due after `retro.firstAfter` tickets when the log has no retro entry, and after `retro.every` afterwards.
- Without `gh` the run completes from the repository alone and says so in `## Sources`.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
