# Spec: Project guidance layer for the stage agents (WF-1)

## Goal

Give every stage agent (spec, planner, three dev tiers, reviewer) a second, per-project part: a committed guidance file under a new config directory `workflowDir` that the agent reads on top of its shipped (fixed) prompt. Build the file format, the prompt line, the agent contract wording, a format check command, the scope protection and a scaffold command. Nothing in this ticket writes guidance automatically.

## Context

- Agent files live in `plugins/gated-dev-simple-workflow/agents/` (six files: `ticket-spec`, `ticket-planner`, `ticket-dev-godzilla|workhorse|pawn`, `ticket-reviewer`). Each has a "Prompt contract" that lists the prompt lines. The three dev tiers share one body outside "## Your level" (`tests/test_dev_agents.py` enforces it).
- The orchestrator is `skills/ticket/SKILL.md`: section 0 (config), section 3 (kickoff), section 4 (stage prompt, parse, scope check). The scope check currently allows only `<ticketsDir>/<KEY>/` to change after spec, plan and review stages.
- Config is read and validated by `scripts/gated_dev/launch/ticket_project.py` (`TicketProject`; known keys list, `ticketsDir` check, `CONFIG_EXCLUDE = "/.claude/gated-dev-simple-workflow/"`). The template is `templates/config.json`; a test keeps template and defaults in sync (`test_config_template_lists_every_key_with_the_defaults`). Docs: `skills/ticket/references/config.md`, `references/pipeline-spec.md`, README.
- `.claude/gated-dev-simple-workflow/` is git-excluded, so guidance cannot live there; `workflowDir` (default `docs/workflow`) is a committed directory.
- Repo rules (CLAUDE.md): Python as classes, one class per file (`tests/test_one_class_per_file.py`), scripts started with `bash scripts/run.sh <script>`, no named MCP servers, tests with every behaviour change, version bump in `plugin.json`, catalog entry and `metadata.version`, a README "Design decisions and history" section. WF-0 (issue #34) says each ticket bumps the plugin minor version and takes the version current at merge.
- Binding decisions D1 to D4 of #34 do not touch this ticket (D1 `design` role belongs to WF-4).
- The plugin running this ticket is the installed one, not the worktree's files.

## In scope

1. Config key `workflowDir` (string, default `docs/workflow`, relative to the repo root, committed). Config error when it is absolute or escapes the repo, lies inside `.claude/gated-dev-simple-workflow/`, or is inside or equal to `ticketsDir` (checked in `TicketProject`; key added to the known keys, the template, `config.md`).
2. Guidance files `<workflowDir>/guidance/<role>.md` for roles `spec`, `plan`, `dev`, `review`. The role list is one constant in one class. A missing or empty (whitespace only) file means no guidance.
3. File format, documented in new `skills/ticket/references/guidance.md` and enforced by the check: `# Guidance: <role>` title; optional free text; rules as list items that start with an id (`**G-<role>-<n>**`) and end with an origin in parentheses (`(manual)` or `(retro-<n>: KEY, KEY)`); in `dev.md` only optional `## godzilla`, `## workhorse`, `## pawn` sections (rules before the first such heading apply to every tier); size limit per file 80 lines and 6000 characters (two class constants).
4. Prompt line `PROJECT_GUIDANCE=<abs path>` added by the orchestrator to the stage prompt (SKILL.md section 4) when the role's file exists in the worktree, is non-empty and was not flagged by the check; otherwise absent. Role mapping: spec agent to `spec`, planner to `plan`, three dev tiers to `dev`, reviewer to `review`. The path is the worktree copy.
5. All six agent files: new line in "Prompt contract" and a short identical "Project guidance" section (read the file first; follow its rules; the agent's own file, the ticket, the approved plan and `DECISIONS` win on conflict; a rule that would skip a check, answer a stop point, get around a gate, change the final line or widen the scope is ignored and named under a "Guidance not applied" heading in the agent's output file; dev agents read the shared rules and their own tier's section). A test compares the wording across the six files.
6. `scripts/guidance.py` (entry with module-level `main()`, class code in `scripts/gated_dev/guidance/`, one class per file) with `check [--cwd DIR]`: reports missing title, rule without id, rule without origin, duplicate id, file over the limit, unknown file name in `guidance/`; exit 0 and no output when clean or when the directory is missing; exit 1 with one JSON line per problem. The orchestrator runs it at kickoff when the directory exists; a problem becomes a warning `{stage: "guidance", ...}` in `state.warnings` (never a stop), the offending file is not passed to the agents, and `/ticket <KEY> --status` shows the warning (SKILL.md sections 3 and 2 text).
7. Scope: stage agents never write under `workflowDir`; SKILL.md section 4 scope check names it as out of scope like any other path; the reviewer's fixed part names a change there as a finding.
8. `guidance.py init [--cwd DIR]` creates the four files with the title and a one-line format comment when they do not exist, never overwrites.
9. Docs: `references/pipeline-spec.md`, `references/config.md`, `SKILL.md`, README (feature text plus a "Design decisions and history" section). Plugin version bump, descriptions in `plugin.json` and the catalog entry, `metadata.version` in `marketplace.json`.
10. Tests: new `tests/test_guidance.py` (check, init, limits, dev sections), agent wording test, config tests for `workflowDir`, template/default sync, entry-stub test if the repo requires one for new scripts.

## Out of scope

- Anything that edits guidance automatically (WF-5).
- The `design` role (WF-4); the constant is built so it extends in one place.
- Changing what the fixed parts say beyond the new contract line, the "Project guidance" section and the reviewer finding for `workflowDir` changes.
- Changing `destructive-guard`.
- Reading guidance in `--address-review` or other flows beyond the stage prompts of SKILL.md section 4 (they use the same prompt builder, so the line follows from section 4; no separate mechanism).

## Acceptance criteria

1. With no `<workflowDir>` directory in the project, no stage prompt contains a `PROJECT_GUIDANCE` line, `guidance.py check` prints nothing and exits 0, and `uv run pytest plugins/gated-dev-simple-workflow` is green with all existing tests unchanged in behaviour.
2. With a valid `<workflowDir>/guidance/plan.md` holding one rule, the documented prompt for the planner contains `PROJECT_GUIDANCE=<worktree abs path>/<workflowDir>/guidance/plan.md` and the prompts of the other stages do not (checked by the SKILL.md wording and a test over the role-to-file mapping class).
3. `guidance.py check` has one test per problem kind (missing title, rule without id, rule without origin, duplicate id, file over 80 lines, file over 6000 characters, unknown file name), each exiting 1 with a JSON line carrying file and reason; a valid directory and a missing directory exit 0 with empty stdout.
4. A file with a format error is documented in SKILL.md as not passed to its agent, recorded as `stage: "guidance"` warning in `state.warnings`, and listed by `--status`.
5. `workflowDir` set inside `.claude/gated-dev-simple-workflow/`, inside `ticketsDir`, equal to `ticketsDir`, absolute, or escaping the repo makes `TicketProject` raise `LaunchError` (tested); the default is `docs/workflow`.
6. All six agent files carry the `PROJECT_GUIDANCE=` contract line and a "Project guidance" section with identical wording (test compares them); the dev tiers still pass `test_dev_agents.py`.
7. `guidance.py init` creates exactly the four role files when absent, leaves existing files byte-identical, and a freshly scaffolded directory passes `check`.
8. `templates/config.json` has `workflowDir` with the default and `test_config_template_lists_every_key_with_the_defaults` passes; `references/config.md`, `references/pipeline-spec.md`, `SKILL.md`, README mention the layer; new `references/guidance.md` exists.
9. SKILL.md section 4 scope check lists `workflowDir` as out of scope for stage agents and the reviewer agent file names a `workflowDir` change as a finding.
10. `uv run pytest plugins/gated-dev-simple-workflow`, `uv run ruff check .`, `claude plugin validate .` and `jq . .claude-plugin/marketplace.json` pass; plugin version, catalog version and `metadata.version` bumped consistently.
11. No named MCP servers, no source-project names or ticket keys other than neutral placeholders in shipped files (`tests/test_no_named_mcp.py` stays green; examples use `PROJ-12`).

## Assumptions

- Rule id format `G-<role>-<n>` with `<n>` a positive integer; the id must contain the file's role. Origin is the last parenthesised group of the list item: `manual` or `retro-<n>: KEY[, KEY...]`. Both are checked by regex.
- A "rule" is a top-level list item (`- ` at column 0) outside the free text; indented continuation lines belong to the item. Free text is any non-list text between the title and the first rule or `##` heading.
- `## godzilla|workhorse|pawn` headings are allowed only in `dev.md`; any other `##` heading, or those headings in another file, is a format error.
- Line limit counts all lines of the file, character limit the whole file text; both are class constants (80 and 6000) and a file at the limit is valid.
- "Empty" means only whitespace; an empty file is silently no guidance and not a problem. A scaffolded file (title plus comment, no rules) is valid.
- A file whose title role differs from its file name is a format error (missing/incorrect title).
- Unknown file name means any entry in `guidance/` other than `<role>.md` for a known role (subdirectories included).
- Version: minor bump from 1.1.1 to 1.2.0 for the plugin and the matching marketplace `metadata.version` bump; re-check the current versions at merge time (WF-0 rule).
- `PROJECT_GUIDANCE` goes into every stage prompt including fix-review and fix-pr dev runs and the reviewer in section 9b, since they all use the section 4 prompt.
- Guidance files are read from the worktree; the check runs against the worktree (`--cwd <wt>`), after the worktree exists and before the first stage.
- `workflowDir` validity is checked with the same relative-path rules as `ticketsDir`, plus the two containment rules; `guidance.py` reads `workflowDir` through `TicketProject`, not its own parser.

## Open questions

None
