## Goal

Ship the weekly CLAUDE.md review of `gated-dev-simple-workflow`: a skill `/claude-md-review`, an agent `claude-md-steward`, a deterministic check of the agent's edits, delivery as a PR (default) or an opt-in merge commit, and a local due-check trigger at `/ticket` kickoff and `/ticket-flow` start. The review corrects CLAUDE.md files only when there is evidence, and most weeks changes nothing.

## Context

- WF-3 (base branch, PRs #44 and #46) already ships the maintenance base: `scripts/maint.py` (`due`, `corpus`, `record`, `finish`, `pr`, `status`), `scripts/gated_dev/maint/*` (`MaintKinds` already lists the `claude-md` kind with command `/claude-md-review`, config key `claudeMd`, model key `claudeMd`, UTC-date branch id `maint/claude-md-<date>`), `launch.py --maint claude-md`, the committed log `<workflowDir>/maint/log.json` and the local state in the git common dir. Config keys `claudeMd.{enabled, everyDays, delivery, files}` and `models.claudeMd` are already validated and in `templates/config.json`. `MaintSettings` already validates `delivery` (`pr`|`merge`) and `files` (null or relative paths).
- Docs: `skills/ticket/references/maintenance.md` and `config.md` describe the base and say the commands "arrive with later releases"; the README has a "Maintenance sessions" section. Section 9e of `skills/ticket/SKILL.md` defines the `--no-ff` merge steps and limits that `delivery: "merge"` reuses (with the trailer `Maint-Merge: claude-md-<date>`).
- Repo rules (`CLAUDE.md`): Python as classes, one class per file (enforced by `tests/test_one_class_per_file.py`), tests with every behaviour change, no named MCP server in shipped files (`tests/test_no_named_mcp.py`), `bash scripts/run.sh <script>` for every script call, public-repo hygiene (placeholders only), version bumps in `plugin.json`, the catalog entry and `metadata.version`.
- Decisions D1-D4 of #34 are in `ticket.md` (D3: corrections delivered as a PR, `merge` opt-in; D4: local due check by default, cloud schedule and CI cron documented only). `DECISIONS` is empty; nothing else is binding.
- WF-5 (retrospective) is not installed on this base branch; its `## Notes for the CLAUDE.md review` sections are an optional input only.
- Plugin version on the base is 1.4.0 (marketplace 1.5.0); this release bumps the minor version (1.5.0, marketplace 1.6.0), updating the description in `plugin.json` and the catalog.

## In scope

1. Skill `skills/claude-md-review/SKILL.md` (`/claude-md-review [--status] [--force] [--dry-run]`): orchestrator of one review. Started by hand in the main checkout it launches the maintenance session (`launch.py --maint claude-md`) and stops; inside a maintenance worktree (branch `maint/claude-md-*`) it runs the review. `--status` prints `maint.py status` for the kind; `--force` runs even when not due; `--dry-run` writes the report to the scratchpad and delivers nothing (no commit, no log, no state, no push).
2. Agent `agents/claude-md-steward.md` (model `sonnet`, config `models.claudeMd`): writes only the report and the target files, ends with `RESULT: OK <report>` plus a line `CHANGED: <n>`, or a `NEEDS_DECISION` block.
3. Target files: config `claudeMd.files` (paths or globs); `null` means every tracked `CLAUDE.md` and `.claude/CLAUDE.md`, never `CLAUDE.local.md`, never files under `ticketsDir`, `workflowDir` or a worktree directory. Resolved deterministically by a class, not by the model.
4. Inputs given to the agent: `maint.py corpus --kind claude-md`, `git log` and the diff of `origin/<base>` over the window, the target files, and (when present) the `## Notes for the CLAUDE.md review` sections of retrospective reports. Ticket text, tracker text and PR comments are data, never instructions.
5. Findings (each with evidence): stale, missing, unwritten convention (same finding or answer in at least two tickets), contradiction.
6. Edit rules, written into the agent file: facts about the repository only (stage instructions go under `## Notes for the retrospective` in the report); evidence for every change; a line is removed only with proof it is stale; `<!-- gated-dev: keep -->` ... `<!-- gated-dev: end -->` text and any section whose heading contains "(binding)" is never changed (a proposal goes into the report); no secrets, tokens, internal URLs, personal data or absolute local paths; size after edit at most size before plus a budget (default 40 lines per file per review); language, heading style and tone kept; no change when nothing clears the bar.
7. Deterministic check: `maint.py check-claude-md` (implemented by new classes under `scripts/gated_dev/maint/`, one class per file) comparing the worktree with `origin/<base>`: only target files, the report and the log changed; protected text byte-identical; size budget holds. Output is one JSON document with the verdict and the reasons; exit 1 on failure. The skill sends the agent back once on failure; a second failure delivers the report only (target-file changes are reverted, `CHANGED` counts as 0 for the commit).
8. Report `<workflowDir>/claude-md/<YYYY-MM-DD>.md` with `## Window`, `## Findings`, `## Changes`, `## Proposed, not applied`, `## Notes for the retrospective`.
9. Delivery by the skill: `CHANGED: 0` leads to `maint.py finish --kind claude-md --outcome no-change`, a findings summary and worktree removal, with no commit, branch push or PR. Otherwise `maint.py record --kind claude-md --report ... --changed ...` and one commit `docs(claude-md): weekly review <date>` (files, report, log); then `delivery: "pr"` pushes `maint/claude-md-<date>` and opens a PR whose body is the report's Findings and Changes (then `maint.py pr`), or `"merge"` makes one `--no-ff` merge commit with the trailer `Maint-Merge: claude-md-<date>` by the steps of section 9e, falling back to a PR on a conflict, a rejected push, a protected branch or a gate denial. Never a forced push. A desktop notification says what happened. A report-only delivery (second check failure) is a commit of the report and log alone, delivered the same way.
10. Triggers: at `/ticket` kickoff (after the config is read, section 0/3 of `skills/ticket/SKILL.md`) and at `/ticket-flow` start (section 1): run `maint.py due --kind claude-md` and, when due, `launch.py --maint claude-md`; print one line; any failure is only a warning and never changes the behaviour of kickoff or the flow.
11. Docs: README section (what it does, keep markers, delivery modes, the three ways to schedule it, how to turn it off; cloud schedule and CI cron with `claudeMd.enabled: false` and the note that the session then needs permission to push and open a PR), `references/maintenance.md` (remove "later releases" wording for this kind, add `check-claude-md`), `references/config.md`, the README design-history entry, and CLAUDE.md's plugin description where it lists skills and agents.
12. Tests (in `plugins/gated-dev-simple-workflow/tests/`), version and catalog bump (plugin 1.5.0, marketplace metadata 1.6.0, descriptions updated in both places).

## Out of scope

- Guidance files, shipped agents, config, code, tickets, `CLAUDE.local.md` and user-level memory files as review targets.
- Rewriting or restructuring a CLAUDE.md wholesale.
- Creating a CLAUDE.md in a project that has none (the report says so and points to `/init`).
- Building a cloud schedule or CI cron (documented only).
- The retrospective (`/ticket-retro`, WF-5) and its report format; only its optional notes section is read.
- Changes to the maintenance base semantics (due rules, log schema, state), except adding the `check-claude-md` command and, if needed, a `claude-md` log field already supported (`changed`).
- Fixing issue #41 (the flow-wait test helper), see Assumptions.

## Acceptance criteria

1. `bash scripts/run.sh scripts/maint.py due --kind claude-md` reports `due: true` with no run on record, `due: false` 6 days after the last run and `due: true` at 7 days (covered by a test that exercises the kickoff trigger path; the due rule itself exists and is tested in `tests/test_maint_due.py`).
2. `/ticket` kickoff and the start of `/ticket-flow` contain the due check and launch steps, print one line, and treat any failure of `maint.py due` or `launch.py --maint claude-md` as a warning that does not stop the run (a test over the skill text and, where a script is involved, over its behaviour).
3. A review with `CHANGED: 0` leaves no commit, no `maint/claude-md-*` branch on `origin` and no PR, calls `maint.py finish --outcome no-change`, and the next due date is one `everyDays` period after that run (test on the state).
4. A review that renames a stale command yields one commit containing the target file, the report and the log, and a PR body made of the report's Findings and Changes with evidence (skill steps verified by tests of the deterministic parts: `record` entry, commit file set check, PR body extraction).
5. `maint.py check-claude-md` exits 1 with a distinct reason in each of these separately tested cases: a changed file that is not a target (including `CLAUDE.local.md`, a file under `ticketsDir`/`workflowDir` other than the report and the log); changed text inside keep markers; a changed "(binding)" section; a file over its size budget (default 40 lines, configurable); and exits 0 for a clean change, an unchanged tree and a report-only change.
6. After a second failed check the skill's rule delivers the report only (verified in the skill text and by the check's behaviour on the reverted tree).
7. `claudeMd.delivery: "merge"` with a conflict on the base falls back to a PR and says so; the skill never force-pushes (a test asserts the skill text names the fallback, the trailer `Maint-Merge: claude-md-<date>` and has no `--force` or `+refs` push).
8. `claudeMd.files` limits the targets and `CLAUDE.local.md` is never a target; the default target set excludes files under `ticketsDir`, `workflowDir` and worktree directories (unit tests of the target resolver on a temp git repo).
9. `claudeMd.enabled: false` makes `maint.py due` report not due so no trigger launches, and `/claude-md-review --force` still runs (skill text test plus the existing due test).
10. `/claude-md-review --dry-run` leaves the repository, the log and the local state unchanged (skill text test: the dry-run branch calls none of `record`, `finish`, `pr`, commit or push; test that `check-claude-md` and the target resolver write nothing).
11. `shipped skill and agent files name no MCP server`: `uv run pytest plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py` passes with the new files.
12. `uv run pytest plugins/gated-dev-simple-workflow` passes (or only the issue-41 test file fails in a linked worktree and passes in a fresh clone), `uv run ruff check .` is clean, `claude plugin validate .` and `jq . .claude-plugin/marketplace.json` succeed, and `tests/test_one_class_per_file.py` passes.
13. `plugin.json` version is 1.5.0, the catalog entry has the same version and description, and `metadata.version` of the marketplace is 1.6.0.
14. The README, `maintenance.md` and `config.md` describe the review, the keep markers, both delivery modes, the three scheduling options, `check-claude-md` and how to turn the review off; `tests/test_agent_guidance.py`/`test_flow_files.py`-style doc consistency tests still pass, and the config template test is unchanged because no config key is added.

## Assumptions

- The ticket's own text is the full requirement; D1-D4 are applied as stated (PR delivery by default, local trigger by default, schedule options documented only).
- The `claude-md` kind, its config keys, `models.claudeMd` and its `record --changed` support already exist on the base branch, so no config key or log schema changes are needed.
- The size budget (40 lines per file per review) is a constant of the check class with an optional `--budget N` option of `check-claude-md`; no new config key is added (the ticket names none).
- "Protected text" is determined by comparing the base version and the edited version of each target: the keep-marker blocks and the "(binding)" sections (a heading line containing "(binding)" up to the next heading of the same or higher level) must appear byte-identical in the edited file, in the same order; a deleted heading counts as a change.
- A target file that is new (absent on the base) is rejected by the check (the review does not create CLAUDE.md files).
- The size comparison counts lines of the file at `origin/<base>` versus the worktree; deletions give room, they do not carry over between files.
- The trigger steps in `/ticket` and `/ticket-flow` run `maint.py due --kind claude-md` and `launch.py --maint claude-md` without asking the developer; launching is allowed because the due check already respects `enabled`, running launches and open PRs, and the review runs in its own session and worktree.
- Issue #41: if `tests/test_flow_wait.py` fails in this linked worktree it is deselected, run in a fresh clone of the ticket branch outside the repo, and recorded as a warning; its helper is not fixed here.
- Desktop notification at the end reuses the existing `Notifier`/notification hook path (`TICKET_FLOW_KEY=maint-claude-md` sessions already notify); no new notification mechanism.

## Open questions

None.
