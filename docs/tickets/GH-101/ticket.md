---
tracker: github
url: https://github.com/gep/gep-claude-marketplace/issues/101
labels: [enhancement]
status: Backlog
fetchedAt: 2026-12-25T18:34:25Z
---

# [PF-5] Retrospective: notes for the plugin

Parent: [PF-0](https://github.com/gep/gep-claude-marketplace/issues/96) · rank: 6 · blocked by: [AD-2](https://github.com/gep/gep-claude-marketplace/issues/55)

## Why

The retrospective can change only the project's guidance. Some of what it sees is not about the project at all: a stage agent that keeps asking the same kind of question, a default that is wrong everywhere, a step of the orchestrator that fails in the same way. No guidance rule fixes the shipped part, and today such an observation ends in `## Not changed` or nowhere.

## What to build

1. **New report section `## Notes for the plugin`**, after `## Notes for the CLAUDE.md review`. "None" when there are none. Each note has:
   - a slug `<area>/<short-pattern>` in kebab case, with `<area>` one of `spec`, `design`, `plan`, `dev`, `review`, `orchestrator`, `flow`, `maint`, `config`, `docs`;
   - what happened, in neutral words: no project name, no ticket key, no path, no quote from a ticket, a commit or a review;
   - the numbers (how many tickets of the window, which stage);
   - the change it suggests to the shipped part;
   - why project guidance or config cannot solve it;
   - a separate line `Evidence: KEY, KEY` with at least two tickets of the window. This line stays in the project's report and is never sent anywhere.
2. **The agent** (`agents/ticket-retrospective.md`): a note is written only for the fixed part (agent files, skills, scripts, defaults). What a guidance rule or a config key can solve becomes a rule or stays in the report as today. The agent still changes nothing outside the report and the guidance directory.
3. **`guidance.py check --retro`** checks the section: present, each note with its six parts, a known area, at least two keys of the corpus in `Evidence`.
4. `references/maintenance.md`, `references/guidance.md`, the README and the tests (`test_retro_agent.py`, `test_retro_check.py`, `test_retro_docs.py`) are updated.

## Out of scope

Sending anything anywhere (the next ticket of this set). Changing the plugin from inside a project.

## Acceptance criteria

- A report without the section, or with a note that lacks a part, fails the check with one line per problem.
- A note with one evidence key fails with `too little evidence`.
- A window with nothing to report passes with "None".
- The agent file states that the evidence line is local and that the note text names nothing of the project.

## Rules (as for every ticket of this set)

Public repo hygiene and the Python style of CLAUDE.md apply (classes, one class per file, neutral placeholders, no named MCP server). Every behaviour change comes with tests; README, `references/*.md` and CLAUDE.md stay in sync; the plugin version is bumped in `plugin.json` and the catalog.
