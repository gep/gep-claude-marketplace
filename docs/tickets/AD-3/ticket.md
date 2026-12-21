---
parent: AD-0
rank: 4
blockedBy: []
status: todo
---

# Richer run record: stage timing, cost, rules applied, outcome after merge

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/56 (overview: issue #52)

## Why

The retrospective judges whether a rule helped from review rounds and finding counts alone. `run.json` has no per-stage time, no cost, no outcome after the merge and no record of which rules an agent used. Without them "Effect of earlier rules" is a guess.

## What to build

1. **Per-stage timing.** `state.json` records `startedAt` / `finishedAt` per stage run (re-runs included); `run.json` gets `stages: [{stage, round, startedAt, finishedAt, model, tier}]`.
2. **Cost, when available.** `stages[].tokens: {input, output} | null`, filled from what the session exposes for a subagent run; `null` when unknown. Never estimated.
3. **Rules applied.** Each stage agent ends its stage file with `## Guidance applied`: the ids of the rules that changed what it did (may be "None"). `run.json` gets `guidance.applied: {"<role>": ["G-dev-2", ...]}`. `## Guidance not applied` stays as it is.
4. **Outcome after the merge.** New command `run_record.py outcome --key KEY` (also run by the retrospective session for every ticket of its window before the agent starts): from git and `gh` on the base branch it computes `{reverted: bool, followUpFixes: n, ciFailedAfterMerge: bool | null}` for a fixed period after the merge (default 14 days, `retro.outcomeDays`). A follow-up fix is a later commit that touches the same files and whose message references the ticket key or starts with `fix`. The result goes into the retrospective corpus, not back into the committed `run.json`.
5. **Run record version 2.** The reader accepts version 1 (new fields absent → defaults) and 2; the writer writes 2.
6. **Retrospective.** `## Numbers` reports time per stage, tokens when known, outcome; `## Effect of earlier rules` uses `guidance.applied` (a rule never applied in two windows is a removal candidate).

## Out of scope

Sending anything outside the repository (see the telemetry ticket). Changing the pipeline.

## Acceptance criteria

- A finished run has one `stages` entry per stage run, with times in order.
- An agent that follows a rule names its id; the id appears in `run.json`.
- A version 1 `run.json` still reads; `maint.py corpus` works on a window that mixes both versions.
- `outcome` on a reverted merge says `reverted: true`; without `gh`, `ciFailedAfterMerge` is `null` and one warning is printed.
- The retrospective agent file and `pipeline-spec.md` describe the new fields.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
