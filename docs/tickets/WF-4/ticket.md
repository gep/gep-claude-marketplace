---
parent: WF-0
status: todo
base: WF-2/committed-run-record-run-json-per-ticket
---

# Designer agent and design stage

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/38 (overview: issue #34)

Stacked on WF-2/committed-run-record-run-json-per-ticket (WF-1 and WF-2, PRs #42 and #44)

Decisions D1-D4 of #34 are answered by the developer (they override "Decisions taken as defaults" in #34; no stage should stop to ask about them):
- D1: the designer produces UI/UX concepts only; architecture stays with the planner.
- D2: retrospective changes are applied automatically: `retro.autoApply` defaults to true (a project can set it to false to get a PR instead).
- D3: CLAUDE.md corrections are delivered as a PR (`claudeMd.delivery` default "pr"; "merge" stays opt-in).
- D4: not answered; build the default (local due check when /ticket or /ticket-flow starts; cloud schedule and CI cron documented as options).

_Migrated from `docs/tickets/WF-4/ticket.md`._

Parent: [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34) · rank: 4 · blocked by: [WF-1](https://github.com/gep/gep-claude-marketplace/issues/35), [WF-2](https://github.com/gep/gep-claude-marketplace/issues/36)

Feature 1 of [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34). Decision D1 there: "design" means
UI/UX concepts; architecture stays with the planner. If D1 is still
unconfirmed when this ticket starts, ask.

## Why

Tickets that change what a user sees go from spec straight to plan today, so
the planner invents the interface while planning the code. A designer stage
gives the developer two or three concepts to choose from before any plan
exists, and gives the planner and the reviewer something to hold the result
against.

## What to build

1. **Agent `agents/ticket-designer.md`** (`gated-dev-simple-workflow:ticket-designer`,
   model `opus`, config `models.design`). Same contract family as the other
   stage agents: the prompt lines of SKILL.md section 4, `PROJECT_GUIDANCE`
   for the new role `design` (added to the role list of [WF-1](https://github.com/gep/gep-claude-marketplace/issues/35)), gate prompts as
   checkpoints, `RESULT: OK <file>` or a `NEEDS_DECISION` block. It reads the
   repository and writes only `TICKET_DIR/design.md` and files under
   `TICKET_DIR/design/`. It writes no product code and names no MCP server.
2. **Output `design.md`:**
   - `## Context`: who uses this, where in the product, what exists today
     (screens, components and tokens found in the repository and in
     `design.systemDocs`);
   - `## Concepts`: two or three, each `### Concept <letter>: <name>` with the
     user flow, the screens and their states (empty, loading, error, no
     permission), which existing components it reuses and which new ones it
     needs, the text on screen, accessibility notes (keyboard, focus, labels,
     contrast) and its trade-offs;
   - `## Recommendation`: one concept and why;
   - `## Open questions` (may be "None");
   - after the choice (item 4), a line `Chosen: <letter>` written by the
     orchestrator.
   Optional mockups: one self-contained static HTML file per concept in
   `TICKET_DIR/design/` (no network, no build step), when `design.mockups` is
   `true` (default `true`).
3. **When the stage runs.** New stage `design`, after spec and before plan.
   First rule that applies:
   - ticket front matter `design: true` or `design: false`;
   - config `design.when`: `always`, `never`, or `auto` (default);
   - `auto`, heavy mode: the spec agent's new section `## Design` says
     `needed: yes — <reason>` or `needed: no — <reason>`;
   - `auto`, medium and light: decided at kickoff together with the mode,
     from the ticket text and `design.rules` (a list of plain sentences, like
     `modeRules`);
   - fallback after the plan, once per run: the planner's new line under
     `## Mode`, `design needed: <reason>`, or a planned file matching
     `design.paths` (globs, default `[]`) when no design ran: the design stage
     runs, then the planner runs again with `design.md`.
   A light run that needs a design is raised to medium (new raise R6 in
   `references/modes.md`, `by: design`), so its result is reviewed.
4. **New stop point H8, design choice.** After `RESULT: OK`: show the summary
   of each concept and the paths (and mockup files), then ask with the
   recommended concept first, the other concepts, **Revise** (free text goes
   to the designer under `FEEDBACK:`, as for re-planning) and **Abort**. The
   answer is recorded like every decision; `design.md` gets the `Chosen:`
   line. Config `design.autoApprove` (default `false`) takes the
   recommendation without asking and records `designAutoApproved: true`,
   shown in the PR summary like `planAutoApproved`. It never answers any
   other stop point.
5. **State.** `stage` gains `design` and `awaiting_design_choice`;
   `state.design: { needed, reason, by, concept, autoApproved }`. `--status`
   and `--resume` handle both stages. A state without `design` means no
   design stage.
6. **Downstream.**
   - Planner: reads `design.md` and plans the chosen concept only; a plan
     that departs from it says so under `## Risks`.
   - Dev agents: read `design.md` (chosen concept) with the plan.
   - Reviewer: a new check "matches the chosen concept" (states, text,
     reused components, accessibility notes); a departure is at least
     `important`.
   - `design.md` and `design/` are committed at plan approval with the spec
     and plan. The PR body links `design.md`.
   - `run.json` ([WF-2](https://github.com/gep/gep-claude-marketplace/issues/36)) gains `design: { ran, concept, revisions, autoApproved }`.
7. **Project rules and tracker.** New event `design-done` in SKILL.md section
   0a (after H8); with a tracker, a progress comment at the same point, as
   the other stages have.
8. **Config.** `design: { when: "auto", paths: [], rules: [], systemDocs: [],
   mockups: true, autoApprove: false }` and `models.design: "opus"`, validated,
   in the template and the docs.
9. **Docs.** `references/pipeline-spec.md` (stage table, H8, state),
   `references/modes.md` (R6, what each mode does with design), README
   (pipeline section, agents table), `/ticket-flow` docs where they list
   slot-holding stages (`design` and `awaiting_design_choice` hold a slot,
   like `awaiting_plan_approval`).

## Out of scope

- Architecture or data-model design (D1).
- Rendering screenshots, driving a browser, or calling a design tool.
- Generating image assets.

## Acceptance criteria

- Front matter `design: true` on a medium ticket: the design stage runs before
  the plan, H8 is asked, the planner's prompt run comes after the choice, and
  `plan.md` refers to the chosen concept.
- `design: false`, or `design.when: "never"`: no design stage, whatever the
  spec says.
- Heavy mode with `## Design` `needed: no`: no design stage.
- A light run that turns out to need a design is raised to medium, recorded
  in `modeHistory` with `by: design`.
- The post-plan fallback runs the designer at most once per run and re-runs
  the planner once.
- **Revise** at H8 re-runs the designer with the feedback; the previous
  `design.md` is overwritten.
- `design.autoApprove: true`: no H8 question, the recommendation is chosen,
  and the PR summary says the design was not chosen by a person.
- `--resume` in `design` and in `awaiting_design_choice` continues correctly;
  `--status` shows the stage, the concept and the files.
- The designer agent's scope is enforced: a change outside `design.md` and
  `design/` fails the scope check.
- `flow.py` treats the two new stages as slot-holding.
- Tests cover the config validation, the agent file's contract wording, the
  flow slot rule and the run record's new field.

## Files likely touched

`agents/ticket-designer.md` (new), `agents/ticket-{spec,planner,reviewer}.md`,
`agents/ticket-dev-*.md`, `skills/ticket/SKILL.md` (stage table, sections 0,
0a, 2, 3, 4, a new design section, 6, 8, 9, 9a),
`skills/ticket/references/{pipeline-spec.md, modes.md, config.md, flow.md,
jira.md}`, `templates/config.json`, `scripts/gated_dev/launch/ticket_project.py`,
`scripts/gated_dev/flow/*`, the guidance role list and the run record classes,
`README.md`, `tests/`, `.claude-plugin/plugin.json`, the catalog.

## Notes

- Mode suggestion: heavy.
- Keep the mockups plain: their job is to make the choice at H8 easier, not
  to be the implementation.


