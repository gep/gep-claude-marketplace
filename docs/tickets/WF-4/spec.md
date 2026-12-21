## Goal

Add an optional `design` stage between spec and plan to the `/ticket` pipeline of `gated-dev-simple-workflow`. A new agent `ticket-designer` writes `design.md` with two or three UI/UX concepts (optionally static HTML mockups). The developer picks one at a new stop point H8. The planner, dev agents and reviewer then hold their work against the chosen concept. "Design" means UI/UX only (decision D1); architecture stays with the planner.

## Context

- Source: GitHub issue #38 (WF-4), feature 1 of overview #34. Stacked on WF-2 (`WF-2/committed-run-record-run-json-per-ticket`, PRs #42 and #44), so the WF-1 guidance roles and the WF-2 run record already exist on the base branch.
- Decisions D1-D4 of #34 are binding and no stage asks about them: D1 designer does UI/UX only; D2 `retro.autoApply` defaults to true and D3 `claudeMd.delivery` defaults to "pr" (neither is part of WF-4); D4 is unanswered, so the default is built (not part of WF-4).
- Places that change, all in `plugins/gated-dev-simple-workflow/`:
  - `agents/`: new `ticket-designer.md`; edits to `ticket-spec.md` (new `## Design` section), `ticket-planner.md` (reads `design.md`; `design needed: <reason>` under `## Mode`), `ticket-reviewer.md` (new check), `ticket-dev-{godzilla,workhorse,pawn}.md` (read `design.md`).
  - `skills/ticket/SKILL.md`: stage table and sections 0, 0a, 2, 3, 4, 6, 8, 9, 9a, plus a new design section and stop point H8.
  - `skills/ticket/references/`: `pipeline-spec.md`, `modes.md`, `config.md`, `flow.md`, `jira.md`, `guidance.md`.
  - `templates/config.json` and `scripts/gated_dev/launch/ticket_project.py`: `design` object and `models.design` (validated; `config_fill.py` already fills missing keys, objects key by key).
  - `scripts/gated_dev/guidance/guidance_roles.py`: `ROLES` and `AGENTS` gain `design` / `ticket-designer`.
  - `scripts/gated_dev/flow/flow_observer.py` (`SLOT_STAGES`) and `flow_waiter.py` (the `awaiting_plan_approval` special case at line 175 decides how a waiting-for-human stage is treated; the new `awaiting_design_choice` needs the same treatment): slot-holding stages.
  - `scripts/gated_dev/run_record/run_record.py` and `run_record_writer.py`: new `design` field.
  - `README.md` (pipeline section with the state diagram, agents table, design decisions D6 on slots), `tests/`, `.claude-plugin/plugin.json` and the marketplace catalog (minor version bump from the versions on the base branch: plugin 1.3.0 and marketplace metadata 1.4.0 at the time of writing).
- Existing patterns to mirror: the planner's `FEEDBACK:` re-run for Revise, `planAutoApproved` and H2 auto-approval, raises R1-R5 with `modeHistory`, the scope check of SKILL.md section 4, `PROJECT_GUIDANCE` per role, `orchestratorRules` events in section 0a, tracker progress comments (`jira.md`).
- Python rules from CLAUDE.md apply to every code change: classes, one class per file, few classmethods, tests with each behaviour change; no source project names, no named MCP servers in shipped files.

## In scope

1. Agent `agents/ticket-designer.md` (`gated-dev-simple-workflow:ticket-designer`, model `opus`, config `models.design`): same contract family as the other stage agents (prompt lines of SKILL.md section 4, `PROJECT_GUIDANCE` for the new role `design`, gate prompts as checkpoints, `RESULT: OK <file>` or a `NEEDS_DECISION` block). It reads the repository and writes only `TICKET_DIR/design.md` and files under `TICKET_DIR/design/`. It writes no product code and names no MCP server.
2. Output `design.md`, sections in this order: `## Context` (who uses this, where in the product, what exists today, from the repository and `design.systemDocs`); `## Concepts` (two or three, each `### Concept <letter>: <name>` with user flow, screens and their states (empty, loading, error, no permission), reused and new components, on-screen text, accessibility notes, trade-offs); `## Recommendation` (one concept and why); `## Open questions` (may be "None"). After the choice the orchestrator appends a line `Chosen: <letter>`. When `design.mockups` is `true` (default), one self-contained static HTML file per concept in `TICKET_DIR/design/` (no network, no build step).
3. When the stage runs: first matching rule of (a) ticket front matter `design: true|false`; (b) config `design.when` = `always` | `never` | `auto` (default); (c) `auto` in heavy mode: the spec agent's new `## Design` section says `needed: yes - <reason>` or `needed: no - <reason>`; (d) `auto` in medium and light: decided at kickoff with the mode, from the ticket text and `design.rules` (plain sentences, like `modeRules`); (e) fallback after the plan, once per run: the planner's new `## Mode` line `design needed: <reason>`, or a planned file matching `design.paths` (globs, default `[]`), when no design ran. The design stage then runs and the planner runs again with `design.md`.
4. Raise R6 in `references/modes.md`: a light run that needs a design is raised to medium (`modeHistory` entry with `by: design`), so its result is reviewed.
5. Stop point H8 (design choice): after `RESULT: OK`, show a summary of each concept and the paths (mockups included), ask with the recommended concept first, the other concepts, **Revise** (free text goes to the designer under `FEEDBACK:`; `design.md` is overwritten) and **Abort**. Record the answer like every decision and write the `Chosen:` line. `design.autoApprove` (default `false`) takes the recommendation without asking and records `designAutoApproved: true`, shown in the PR summary like `planAutoApproved`. It never answers any other stop point.
6. State: `stage` gains `design` and `awaiting_design_choice`; `state.design: { needed, reason, by, concept, autoApproved }`. `--status` and `--resume` handle both stages. A state without `design` means no design stage.
7. Downstream: planner reads `design.md` and plans the chosen concept only, noting any departure under `## Risks`; dev agents read `design.md` (chosen concept) with the plan; reviewer gets the check "matches the chosen concept" (states, text, reused components, accessibility notes), a departure being at least `important`; `design.md` and `design/` are committed at plan approval with spec and plan; the PR body links `design.md`; `run.json` gains `design: { ran, concept, revisions, autoApproved }`.
8. Project rules and tracker: new event `design-done` in SKILL.md section 0a (after H8); with a tracker, a progress comment at the same point.
9. Config: `design: { when: "auto", paths: [], rules: [], systemDocs: [], mockups: true, autoApprove: false }` and `models.design: "opus"`, validated, in the template and in `config.md`; `test_config_template_lists_every_key_with_the_defaults` stays green.
10. Scope enforcement: the scope check of SKILL.md section 4 allows the designer only `design.md` and `design/` under the ticket directory.
11. Flow: `design` and `awaiting_design_choice` are slot-holding stages in `flow.py` / `flow.md`, like `awaiting_plan_approval`.
12. Docs: `references/pipeline-spec.md` (stage table, H8, state), `references/modes.md` (R6, what each mode does with design), README (pipeline section, agents table), `/ticket-flow` docs where slot-holding stages are listed.
13. Version bump: plugin `version` and marketplace `metadata.version` minor bump from the base-branch values, in `plugin.json` and the catalog entry (description updated in both).
14. Tests: config validation, the agent file's contract wording, the flow slot rule, the run record's new field, guidance role `design`, and the other checks below.

## Out of scope

- Architecture or data-model design (D1).
- Rendering screenshots, driving a browser, or calling a design tool.
- Generating image assets.
- The retrospective and CLAUDE.md delivery features (D2, D3, D4), which belong to other WF tickets.
- Any change to the destructive-guard plugin.
- A design stage in `/ticket-flow` beyond the slot rule (the flow driver launches `/ticket` sessions as before).

## Acceptance criteria

1. Ticket front matter `design: true` on a medium ticket: the stage order is plan-less design first. `state.stage` goes `design` then `awaiting_design_choice` before the planner runs, H8 is asked, the planner prompt contains the chosen concept, and `plan.md` refers to it. Observable in the SKILL.md flow text and in a test that checks the stage table and section wording.
2. `design: false` in front matter, or `design.when: "never"`: no design stage, whatever the spec says (rule order a before b before c). Test of the rules text in SKILL.md and, where code applies it, of the code.
3. Heavy mode, `design.when: "auto"`, spec `## Design` says `needed: no - <reason>`: no design stage.
4. A light run that needs a design is raised to medium; `modeHistory` has an entry `{from: light, to: medium, by: design, ...}`; `RunRecord` accepts `by: design`; `modes.md` lists R6.
5. The post-plan fallback runs the designer at most once per run and re-runs the planner once; documented with the exact guard (`state.design` already present or a design having run blocks it).
6. Revise at H8 re-runs the designer with `FEEDBACK:` and overwrites the previous `design.md`; `design.revisions` counts the rounds.
7. `design.autoApprove: true`: no H8 question, the recommendation is chosen, `state.design.autoApproved` is true, the run record has `design.autoApproved: true` and the PR summary says the design was not chosen by a person. `design.autoApprove` does not answer H1-H7.
8. `--resume` in `design` and in `awaiting_design_choice` re-enters correctly (design re-run, or H8 asked again); `--status` prints stage, chosen concept and the files `design.md` and `design/*`. Both are covered in SKILL.md section 2 and section 9 and checked by a test of the text.
9. The designer agent file: frontmatter `name: ticket-designer`, `model: opus`, tool restrictions in line with the planner agent; it names `TICKET_DIR/design.md` and `TICKET_DIR/design/` as the only writable paths; it contains the `RESULT: OK` and `NEEDS_DECISION` wording and the gate-prompt wording of the other stage agents; it mentions no MCP server (`tests/test_no_named_mcp.py` passes).
10. Scope check: a change outside `design.md` and `design/` in stage `design` is a scope failure (H7); stated in SKILL.md section 4 and tested like the other stages' scope text.
11. `FlowObserver.SLOT_STAGES` contains `design` and `awaiting_design_choice`; a unit test (like the `awaiting_plan_approval` case in `tests/test_flow_units.py`) asserts both; `flow_waiter.py` treats `awaiting_design_choice` like `awaiting_plan_approval` for the waiting rule, with a test; `flow.md` and the README D6 text list both stages.
12. `GuidanceRoles.ROLES` includes `design` and `AGENTS["ticket-designer"] == "design"`; `bash scripts/run.sh guidance.py` accepts the role and its scaffold/validation covers it; `tests/test_agent_guidance.py` covers the designer agent.
13. `TicketProject` config: defaults `design.when == "auto"`, `paths == []`, `rules == []`, `systemDocs == []`, `mockups is True`, `autoApprove is False`, `models.design == "opus"`. Invalid values fail with a `LaunchError` naming the key: `design.when` not in `always|never|auto`, non-list `paths`/`rules`/`systemDocs`, non-string list items, non-boolean `mockups`/`autoApprove`, unknown `design.*` key, `models.design` not opus/sonnet/haiku/claude-id. `templates/config.json` has every new key with its default.
14. `RunRecord` / `RunRecordWriter`: `design: { ran, concept, revisions, autoApproved }` is written from `state.design` (no design stage: `ran: false`, `concept: null`, `revisions: 0`, `autoApproved: false`); a record with the wrong types is rejected; `modeHistory.by` accepts `design`.
15. Reviewer agent and review stage text contain the check "matches the chosen concept" with a departure at least `important`; planner and dev agent files tell the agent to read `design.md` when present.
16. SKILL.md section 0a lists event `design-done`; `jira.md` has the progress comment at the same point; `pipeline-spec.md` has the stage table row, H8 and the state fields; the README has the design stage in the pipeline diagram and the agents table.
17. `design.md` and `design/` are in the files committed at plan approval (SKILL.md section 6, `modes.md` table) and the PR body template links `design.md` when a design ran.
18. Versions: `plugin.json` and the catalog entry of `gated-dev-simple-workflow` have the same new version (minor bump from the base branch), `metadata.version` of the marketplace is bumped, the descriptions match.
19. Commands pass: `uv run pytest plugins/gated-dev-simple-workflow` (with only the known issue #41 file `tests/test_flow_wait.py` deselected in a linked worktree, then run alone in a fresh clone of the branch), `uv run ruff check .`, `claude plugin validate .`, `jq . .claude-plugin/marketplace.json`. `tests/test_one_class_per_file.py`, `tests/test_no_named_mcp.py` and the config-template test stay green.

## Assumptions

- Ticket front matter `design:` is read by the orchestrator from `ticket.md` like the other front matter keys; `TicketFile` gets a small accessor only if the orchestrator code (not just SKILL.md text) needs it. SKILL.md is the place the rules run, so most criteria are about its text plus the Python classes it relies on.
- `run.json` keeps `VERSION = 1`. `design` is added as an optional key: records written before this change (no `design` key) remain valid and read as "no design stage"; new records always write it. This keeps the strict unknown-key check for every other key. (Alternative: bump the run record to version 2; not chosen because it breaks readers of committed WF-2 records for an additive field.)
- `design.when` accepts exactly `always`, `never`, `auto`; per D1 a design that touches data model or architecture is the planner's, so the designer's `## Open questions` may flag it but the designer does not design it.
- Concept letters are `A`, `B`, `C`; the "recommended concept first" at H8 means ordering of options, and `Chosen: <letter>` is the recorded value stored in `state.design.concept`.
- The post-plan fallback uses `design.paths` globs against the planner's planned files with the same glob matcher `riskPaths` uses.
- `design.systemDocs` is a list of repo-relative paths the designer reads; missing files are a warning, not an error.
- Mockups are plain HTML with inline CSS and no scripts needing the network; a test or the agent text states "no network, no build step".
- Raise R6 behaves like R2 (review stage added, nothing else re-runs apart from the design stage itself), with `stage` in `modeHistory` set to the stage the run enters.
- Minor version bump: the plugin goes from 1.3.0 to 1.4.0 and the marketplace metadata from 1.4.0 to 1.5.0 unless the base branch has moved by the time dev starts; the dev stage reads the current values.

## Open questions

None
