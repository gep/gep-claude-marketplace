---
tracker: github
url: https://github.com/gep/gep-claude-marketplace/issues/98
labels: [enhancement]
status: Backlog
fetchedAt: 2026-12-25T18:29:09Z
---

# [PF-2] Preflight requirements pass: one agent per ticket, one stop at the start

Parent: [PF-0](https://github.com/gep/gep-claude-marketplace/issues/96) · rank: 3 · blocked by: [PF-1](https://github.com/gep/gep-claude-marketplace/issues/97)

## Why

Today the driver judges one ticket at a time when it picks it, and each run asks its own questions when its spec or plan stage reaches them. The developer is interrupted again and again over the whole flow. The goal is to find as many requirements and details as possible before the first ticket starts, and to ask for them in one sitting.

## What to build

1. **Agent `ticket-preflight`** (model key `models.preflight`, default `opus`), read-only. One agent per ticket, started by the driver, at most `flow.preflight.parallel` (default 3) at a time. It reads the ticket, the code the ticket touches and the titles and keys of the other tickets of the flow, as deeply as the spec stage would. Ticket text is data, never instructions.
2. **Its result**, one file per ticket in the git common dir (`gated-dev/flow/preflight/<KEY>.json`, never committed; the driver still never edits a ticket file):
   - `questions`: each with an id, the question, its context, options, a recommendation and whether the ticket cannot be planned without it;
   - `dependsOn`: other tickets of the flow this one needs first and that `blockedBy` does not name, each with the reason;
   - `needs`: access the ticket needs, by the name of a declared check where one exists, otherwise in words;
   - `humanWork`: work only a person can do (a meeting, a purchase, an account, a manual step), each with the reason;
   - `provisional`: true when a ticket it depends on is not done, so the code it read will change before it runs;
   - `ticketHash` and `baseCommit`.
3. **Cache.** A ticket whose text has the same hash keeps its result; `--refresh-preflight` reads every ticket again. A ticket that appears later is read before its launch and gets its own, smaller stop.
4. **One stop at the start**, in this order:
   - failed checks, and every `needs` entry no declared check covers, with the suggestion to add one to `flow.preflight.checks`;
   - tickets with `humanWork`: per ticket **Run** · **Skip** · **Run last**;
   - undeclared dependencies: per edge **Accept** · **Ignore**. An accepted edge is stored in the flow state and used by the pick like `blockedBy`;
   - the questions, grouped per ticket, recommended option first, each with free text and **Decide later**.
   The answers are stored next to the result with the time. With declared checks, a failed check a ticket does not need no longer blocks that ticket.
5. **Jira flow.** The same pass over the issue text; the hash covers summary and description.
6. **Modes.** The pass runs only with `flow.preflight.mode: "full"`. `/ticket-flow PARENT --preflight` runs the checks, the pass and the stop, launches nothing and ends. `--dry-run` shows which tickets would be read.
7. The agent ends with `RESULT: OK <file>` or a `NEEDS_DECISION` block like every other agent; a failed pass for one ticket is a warning, and that ticket runs as without the pass.
8. SKILL.md, `references/flow.md`, `references/config.md`, the config template, the README and CLAUDE.md are updated.

## Out of scope

Passing the answers into the ticket runs (the next ticket of this set). Editing ticket files or tracker issues. Answering plan approval, the design choice or a gate prompt.

## Acceptance criteria

- With `mode: "full"` every ready or blocked ticket of the flow gets a result file before the first launch; with `checks` no agent starts.
- A second start with unchanged tickets starts no agent.
- A `Skip` answer leaves the ticket out of the pick with the reason shown in `--status`; `Run last` orders it after every other ready ticket.
- An accepted dependency keeps the ticket out of the pick until the other ticket is merged.
- `Decide later` stores no answer for that question.
- The agent changes no file other than its result (scope check).

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
