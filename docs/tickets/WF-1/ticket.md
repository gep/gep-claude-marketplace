---
parent: WF-0
status: todo
base: main
---

# Project guidance layer for the stage agents

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/35 (overview: issue #34)

Decisions D1-D4 of #34 are answered by the developer (they override "Decisions taken as defaults" in #34; no stage should stop to ask about them):
- D1: the designer produces UI/UX concepts only; architecture stays with the planner.
- D2: retrospective changes are applied automatically: `retro.autoApply` defaults to true (a project can set it to false to get a PR instead).
- D3: CLAUDE.md corrections are delivered as a PR (`claudeMd.delivery` default "pr"; "merge" stays opt-in).
- D4: not answered; build the default (local due check when /ticket or /ticket-flow starts; cloud schedule and CI cron documented as options).

_Migrated from `docs/tickets/WF-1/ticket.md`._

Parent: [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34) · rank: 1 · blocked by: none

Foundation A of [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34). Read that file first for the terms
(fixed part, guidance, role, workflow directory).

## Why

The retrospective ([WF-5](https://github.com/gep/gep-claude-marketplace/issues/39)) has to adjust what the spec, plan, design, dev and
review agents are told, per project. The shipped agent files cannot carry
that: a plugin update overwrites them and every project shares them. Copying
them into a project's `.claude/agents/` would cut them off from plugin
updates and would let a tuning pass damage the parts the orchestrator parses.

So each agent gets two parts: the shipped file (fixed, the default prompt)
and a committed per-project guidance file that it reads on top. This ticket
builds the second part and nothing that writes to it automatically.

## What to build

1. **Config key `workflowDir`** (string, default `docs/workflow`): a path
   relative to the repository root, committed. It must not be inside
   `.claude/gated-dev-simple-workflow/` (that directory is in
   `.git/info/exclude`) and must not be inside or equal to `ticketsDir`;
   either is a config error.
2. **Guidance files** `<workflowDir>/guidance/<role>.md` for the roles `spec`,
   `plan`, `dev`, `review` ([WF-4](https://github.com/gep/gep-claude-marketplace/issues/38) adds `design`). The role list is one constant
   in one class, so later tickets extend it in one place. A missing or empty
   file means no guidance.
3. **File format**, documented in a new `skills/ticket/references/guidance.md`
   and enforced by a check (item 6):
   - a `# Guidance: <role>` title;
   - optional free text for the developer;
   - rules as list items, each starting with an id and ending with its origin,
     for example `- **G-dev-3** Write the down step with every migration.
     (manual)` or `(retro-2: PROJ-12, PROJ-17)`;
   - in `dev.md` only, optional `## godzilla`, `## workhorse`, `## pawn`
     sections for rules of one tier; rules before the first such heading
     apply to every tier;
   - a size limit per file (default 80 lines and 6000 characters, both
     constants) so the file stays short enough to be read on every stage run.
4. **Prompt line.** The orchestrator adds `PROJECT_GUIDANCE=<abs path>` to the
   stage prompt (SKILL.md section 4) when the role's file exists in the
   worktree and is not empty; otherwise the line is absent. The path is the
   worktree's copy, so a run keeps the guidance it started with even when the
   base branch changes meanwhile.
5. **Agents.** Every agent file's "Prompt contract" lists the new line, and a
   new short section "Project guidance" says: read the file before starting;
   follow its rules; the agent's own file, the ticket, the approved plan and
   `DECISIONS` win where they disagree; a rule that would skip a check, answer
   a stop point, get around a gate, change the final line or widen the scope
   is ignored and named in the agent's output file under a "Guidance not
   applied" heading. The dev agents read the shared rules and their own tier's
   section.
6. **Check command.** A script entry (suggested: `scripts/guidance.py check
   [--cwd DIR]`, class code under `scripts/gated_dev/guidance/`) that reads
   every guidance file and reports format errors, a file over the limit,
   duplicate ids, and an unknown file name in `guidance/`. Exit 0 clean, exit
   1 with one JSON line per problem. The orchestrator runs it at kickoff when
   the directory exists; a problem is a warning in `state.warnings`
   (`stage: "guidance"`), never a stop, and the broken file is then not passed
   to the agents.
7. **Scope.** Stage agents never write under `workflowDir`. The scope check of
   SKILL.md section 4 treats a change there like any other out-of-scope
   change, and the reviewer's fixed part names it as a finding.
8. **Scaffold.** `guidance.py init` creates the four files with the title and
   a one-line comment explaining the format, when they do not exist. It never
   overwrites. The developer may also write the files by hand.

## Out of scope

- Anything that edits guidance automatically ([WF-5](https://github.com/gep/gep-claude-marketplace/issues/39)).
- The `design` role ([WF-4](https://github.com/gep/gep-claude-marketplace/issues/38)).
- Changing what the fixed parts say beyond the new contract line and section.

## Acceptance criteria

- With no `workflowDir` directory in the project, every stage prompt and every
  run is exactly as before this ticket.
- With `<workflowDir>/guidance/plan.md` holding one valid rule, the planner's
  prompt has `PROJECT_GUIDANCE=<worktree path>`, and the other stages' prompts
  have no such line.
- `guidance.py check` reports each of: missing title, rule without id, rule
  without origin, duplicate id, file over the limit, unknown file name; and
  prints nothing and exits 0 for a valid directory and for a missing one.
- A guidance file with a format error is not passed to its agent, and
  `/ticket <KEY> --status` shows the warning.
- `workflowDir` inside `.claude/gated-dev-simple-workflow/` or inside
  `ticketsDir` stops with a config error.
- The six agent files all carry the contract line and the "Project guidance"
  section with the same wording (a test compares them, as
  `tests/test_dev_agents.py` does for the dev tiers).
- `references/pipeline-spec.md`, `references/config.md`, `SKILL.md` and the
  README describe the layer; the config template has the key.

## Files likely touched

`agents/*.md`, `skills/ticket/SKILL.md` (sections 0, 3, 4),
`skills/ticket/references/{guidance.md (new), config.md, pipeline-spec.md}`,
`templates/config.json`, `scripts/gated_dev/launch/ticket_project.py`,
`scripts/guidance.py` and `scripts/gated_dev/guidance/*` (new), `README.md`,
`tests/` (new `test_guidance.py`, agent wording test, config tests),
`.claude-plugin/plugin.json`, the catalog.

## Notes

- Mode suggestion: heavy (it changes the contract of every agent).
- Keep the wording of the "Project guidance" section short: it is read on
  every stage run.


