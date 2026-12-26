---
tracker: github
url: https://github.com/gep/gep-claude-marketplace/issues/99
labels: [enhancement]
status: Backlog
fetchedAt: 2026-12-25T21:44:17Z
---

# [PF-3] Reuse the preflight answers in the ticket runs as binding decisions

Parent: [PF-0](https://github.com/gep/gep-claude-marketplace/issues/96) · rank: 4 · blocked by: [PF-2](https://github.com/gep/gep-claude-marketplace/issues/98)

## Why

The requirements pass asks the developer its questions at the start of the flow. Unless the ticket runs know the answers, the spec and plan stages ask the same questions again hours later, and the pass has only added a questionnaire.

## What to build

1. **Seeding at kickoff.** `/ticket` section 3, step 6: when a preflight result for the key exists in the git common dir and its `ticketHash` matches the ticket, every answered question is appended to `state.decisions` as `{stage: "preflight", question, answer, at, provisional}` and to `decisions.md` as a `## <ISO time> (preflight)` entry. A hash that does not match is one warning and nothing is seeded. This works for a run the flow launched and for `/ticket KEY` started by hand after `/ticket-flow --preflight`.
2. **Binding.** The stage agents get these entries in `DECISIONS` like every other decision and do not ask about them again.
3. **Provisional answers.** An answer given while a ticket it depends on was not done is marked `provisional`. A stage agent follows it unless the code it reads contradicts it; then it raises `NEEDS_DECISION`, naming the answer and what changed.
4. **Questions left for later** (`Decide later`) are passed to the spec stage (heavy) or the planner (medium, light) as known open questions, so they are asked at the first stage, not in the middle of dev.
5. **Limits.** A preflight answer never approves a plan, never chooses a design concept, never answers a gate prompt and never answers H5, H6 or H7.
6. **Record.** `run.json` gets `preflight: { seeded, provisional, reopened }` (answers seeded, how many of them were provisional, how many a stage asked about again). The retrospective's `## Numbers` reports them next to the stops for the developer, so the next windows show whether the pass reduces stops.
7. SKILL.md (sections 3, 4), the stage agents' prompt contract, `references/pipeline-spec.md`, `references/flow.md` and the README are updated.

## Out of scope

Using preflight facts to choose the mode or the dev tier. Changing how H1 and H3 are asked.

## Acceptance criteria

- A run with a matching result starts with the answers in `decisions.md` and `state.decisions`; a run without one starts exactly as today.
- A changed ticket text seeds nothing and adds one warning.
- A stage prompt carries the seeded decisions in `DECISIONS`; the agents' tests cover the provisional case.
- `run.json` carries the three counts, and the retrospective report names them.
- With `autoApprovePlan` on and seeded answers present, plan approval still follows its own rules.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.

