# GH-101: Retrospective: notes for the plugin

## Goal

The retrospective records, in a fixed and checked report section, the observations that only a change to the shipped part of `gated-dev-simple-workflow` can solve, so that they no longer end in `## Not changed` or nowhere and a later step (PF-6, #103) can read them.

## Context

All paths are under `plugins/gated-dev-simple-workflow/` unless stated.

- `agents/ticket-retrospective.md` defines the report sections. Today the order is ... `## Config proposals`, `## Notes for the CLAUDE.md review`, `## Not changed`.
- `scripts/gated_dev/guidance/retro_check.py` (`RetroCheck`) behind `guidance.py check --retro` checks changed paths, rules and config proposals, and only that the report exists. It does not read the report's content. Problems are `GuidanceProblem` objects, one JSON line each; the corpus keys are already passed in.
- `skills/ticket-retro/SKILL.md` runs the check, retries the agent once with `CHECK_OUTPUT`, then offers to deliver the report only.
- `skills/claude-md-review/SKILL.md` reads only the `## Notes for the CLAUDE.md review` heading of earlier reports.
- Tests that pin this: `tests/test_retro_agent.py` (`REPORT_HEADINGS`), `tests/test_retro_check.py`, `tests/test_guidance_retro_cli.py`, `tests/test_retro_docs.py`, with `tests/gd_testkit/retro_repo.py`. Their minimal reports lack the new section.
- The blocker AD-2 (#55) is met: `docs/workflow/retro/retro-1.md` and `retro-2.md` exist in this repository.

## In scope

- A new report section `## Notes for the plugin` in the agent file, between `## Notes for the CLAUDE.md review` and `## Not changed`.
- The agent rules for writing a note (below).
- The check of the section in `guidance.py check --retro`, with its class or classes (one class per file).
- Updates to `references/maintenance.md`, `references/guidance.md`, the plugin README, `skills/ticket-retro/SKILL.md` where it describes what the check does, `CLAUDE.md` where it describes the retrospective and its check, a `docs/history.md` entry (heading with the month, no version), and the tests.

Format of the section, shared by the agent file, the check and the docs. The body is either `None` or one or more notes:

```markdown
## Notes for the plugin

### <area>/<short-pattern>

- What happened: <neutral words>
- Numbers: <how many tickets of the window, which stage>
- Suggested change: <change to the shipped part>
- Why not guidance or config: <reason>

Evidence: PROJ-1, PROJ-2
```

## Out of scope

- Sending a note anywhere, and any scrub, approval stop or `pluginFeedback` config key (PF-6, #103).
- Changing the shipped plugin from inside a project.
- A mechanical check that the note text holds no project name, ticket key, path or quote (the agent rule only; PF-6 adds the local scrub).
- Checking the other report sections, or re-checking earlier reports.
- Adding the new section to the retrospective's PR body.
- Any version change in `plugin.json` or the catalog. The ticket asks for a bump, but `CLAUDE.md` "Versions (binding)" forbids it by hand; the release workflow does it.

## Acceptance criteria

Criteria 1 to 9 are checked by `uv run pytest plugins/gated-dev-simple-workflow` with cases for each; every failure is one JSON line per problem naming the report file, and `guidance.py check --retro` exits 1.

1. A report without a `## Notes for the plugin` heading fails the check.
2. A report whose section is `None` (also accepted: `None.` and `_None._`) passes, given no other problem.
3. A section with one or more complete notes (slug, the four labelled items, `Evidence:` with at least two distinct corpus keys) passes.
4. An empty section, or one with text that is neither `None` nor notes, or `None` together with a note, fails.
5. A note missing any of its parts, or with an empty value, fails with one line per missing part, naming the note.
6. A slug whose area is not one of `spec`, `design`, `plan`, `dev`, `review`, `orchestrator`, `flow`, `maint`, `config`, `docs`, or whose form is not `<area>/<kebab-case>`, fails.
7. An `Evidence:` line with fewer than two distinct keys (one key, or the same key twice) fails with a reason containing `too little evidence`.
8. An `Evidence:` line naming a key that is not in the corpus fails with a reason containing `key not in the corpus`.
9. With several broken notes, the problems of all of them are reported in one run. A missing report still gives only the existing `missing report` problem for the report.
10. `agents/ticket-retrospective.md` lists the heading in the required order, states the format, and states that: a note is only about the fixed part (agent files, skills, scripts, defaults); what a guidance rule or config key can solve becomes a rule or stays in the report as before; the note text is neutral and names no project, ticket key, path, or quote from a ticket, commit or review; the `Evidence:` line stays in the project's report and is never sent anywhere; a note needs at least two tickets of the window; the section is `None` when there are no notes. The agent's write targets are unchanged. Checked by `tests/test_retro_agent.py`.
11. `references/maintenance.md`, `references/guidance.md`, the README and `CLAUDE.md` name the section, and `guidance.md` describes what the check rejects in it. Checked by `tests/test_retro_docs.py`.
12. `uv run pytest plugins/gated-dev-simple-workflow` and `uv run ruff check .` pass, and `claude plugin validate .` passes.
13. `git diff origin/main...HEAD` changes no `version` value in `plugin.json` or `.claude-plugin/marketplace.json`.

## Assumptions

- The ticket names the six parts but no Markdown layout; the layout under "In scope" is the chosen one. PF-6 builds on it.
- "Names nothing of the project" is an instruction to the agent, not a check: the ticket lists what the check verifies and leaves sending, and so the scrub, to the next ticket.
- An unknown key in `Evidence` is a problem even when two other keys are valid, as for guidance rule origins. `ABORTED:` directories are never evidence.
- When the check fails twice, the existing **Deliver the report only** behaviour stays as it is, also for a note problem.

## Design

needed: no - a report section, its check and docs; no user-facing screen or flow, and the ticket settles the content.

## Open questions

None

## Guidance applied

None
