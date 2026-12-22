## Goal

A fresh install of `gated-dev-simple-workflow` adapts to its project at once: `/ticket-init` seeds the stage-agent guidance and proposes config values from what the repository already holds, delivered as a PR, and the first retrospective comes after 3 completed tickets instead of 10.

## Context

All paths are under `plugins/gated-dev-simple-workflow/`. GitHub issue #54 (parent #52); AD-7, the blocker, is merged.

- `scripts/gated_dev/maint/maint_kinds.py` (`MaintKinds`) lists the kinds `retro` and `claude-md` (config key, log key, model key, command, id style, defaults). `due` and `status` print one line per kind; `record` accepts per-kind entry fields (`maint_cli.py`, `maint_log.py`).
- `scripts/gated_dev/maint/due_check.py`: a `number` kind is due at `every` completed tickets. `maint_settings.py` checks the `retro` and `claudeMd` config sections.
- `scripts/gated_dev/guidance/`: `GuidanceFile.ORIGIN` accepts only `(manual)` and `(retro-<n>: KEY, ...)`. `RetroCheck` and `ForbiddenPhrases` run only under `guidance.py check --retro`.
- Headless (plain host) maintenance: `skills/ticket-retro/SKILL.md` section 3 and `references/maintenance.md` "Headless runs" create the worktree and run in the same session.
- Triggers: `skills/ticket/SKILL.md` section 3a and `skills/ticket-flow/SKILL.md` section 1.
- Docs to keep in sync: `skills/ticket/references/{maintenance,guidance,config,pipeline-spec,flow}.md`, `templates/config.json`, the plugin README, the repo `CLAUDE.md`.

## In scope

1. **Skill `/ticket-init [--dry-run] [--force]`** (`skills/ticket-init/SKILL.md`) and agent `ticket-bootstrap` (`agents/ticket-bootstrap.md`), model key `models.bootstrap`, default `opus`, `haiku` rejected as for the other maintenance models.
2. **Maintenance kind `bootstrap`** in the base of `maint.py` / `launch.py --maint`: branch `maint/bootstrap-<id>`, its own log key, state, running and open-PR refusal, `record` / `finish` / `pr`. In a plain terminal (no Orca, no iTerm2) the skill creates the worktree and runs in the same session.
3. **Agent inputs** (read-only): the tree, CLAUDE.md files, CI workflow files, lint/format/test configuration, package manifests, `git log` of the base branch, and the last N merged PRs with review comments through `gh` (N configurable, default 30). When `gh` cannot answer: one warning, the run goes on, and the report says so.
4. **Outputs**:
   - rules in `<workflowDir>/guidance/<role>.md` with origin `(bootstrap: <evidence>)`, evidence being one or more repo paths or PR numbers;
   - report `<workflowDir>/bootstrap/report.md` with `## Sources`, `## Rules seeded`, `## Config proposed`, `## Not enough evidence`;
   - a proposal for `setupCommand`, `formatCommand`, `riskPaths`, `modeRules` and `design.paths`, applied to the local config only for the keys the developer confirms in a multi-select question;
   - one PR with the guidance files, the report and the maintenance log entry. Never an automatic merge.
5. **Guidance checks**: `guidance.py check` accepts the `bootstrap` origin; the retrospective may change or remove `bootstrap` rules as it does `retro-<n>` rules; the forbidden-rule check applies to bootstrap rules.
6. **Trigger line**: `/ticket` and `/ticket-flow` print `No project guidance yet: run /ticket-init` when there is no guidance directory and no bootstrap log entry. Never a stop or a question.
7. **`retro.firstAfter`** (positive integer, default `3`): while the log has no retro entry the retrospective is due after `firstAfter` completed tickets, afterwards after `retro.every`.
8. Tests for every behaviour change; docs, `templates/config.json` and `CLAUDE.md` updated; skill and agent descriptions in `plugin.json` and the catalog updated together if they change.

## Out of scope

- Writing or changing any CLAUDE.md (the CLAUDE.md review and `/init` do that).
- Product code and any tracker.
- An automatic-merge delivery for the bootstrap, a scheduled or automatic start of it, and a PR watch.
- Config proposals from the retrospective (AD-4).
- Changing version numbers by hand (see Assumptions).

## Acceptance criteria

Script behaviour is checked with pytest; skill and agent behaviour with text tests like `test_retro_skill.py`.

1. `maint.py due --kind retro` with no retro log entry answers `due: false` at 2 completed tickets and `due: true` at 3 (default `firstAfter`); with a retro entry it answers by `retro.every` from that entry's `baseCommit`. A configured `firstAfter` is honoured; `0`, a string or a boolean is a config error naming the key.
2. `launch.py --ensure-config` adds `retro.firstAfter`, `models.bootstrap` and the bootstrap PR count with their defaults, and `test_config_template_lists_every_key_with_the_defaults` passes.
3. `launch.py --maint bootstrap --dry-run` prints a `maint/bootstrap-*` branch, worktree, the model of `models.bootstrap` and the command `/ticket-init`, and writes nothing.
4. `maint.py record --kind bootstrap` in a `maint/bootstrap-*` worktree appends a valid entry with `at`, `baseCommit` and `report`; a log with such an entry is read without error by `due`, `status` and `corpus`; outside such a branch `record` refuses.
5. `guidance.py check` exits 0 on rules with origin `(bootstrap: <path>)`, `(bootstrap: #12)` or a comma-separated mix, and reports a `bootstrap` origin with no evidence.
6. The check the bootstrap session runs before delivery fails, with one JSON line per problem, when: a bootstrap rule matches `ForbiddenPhrases`; its evidence is a repo path that does not exist or a PR number that was not among the PRs read; a `(manual)` or `retro-<n>` rule is changed or removed; a path outside the guidance files, the report and the maintenance log changed; or the report is missing or lacks one of its four sections.
7. `guidance.py check --retro` accepts a run that removes a `bootstrap` rule, or changes one and gives it the run's `retro-<n>` origin with two corpus keys; unchanged bootstrap rules raise no problem; a new or changed rule with a `bootstrap` origin is rejected.
8. `/ticket-init --dry-run` prints the proposed rules, each with evidence that exists, and the proposed config, asks no config question, and leaves `git status --porcelain`, the log, the local state, the config and remote branches unchanged.
9. A real run opens exactly one PR containing the guidance files, the report and the log entry, `guidance.py check` passes on it, and it never merges into the base branch.
10. After a recorded run, `/ticket-init` without `--force` refuses and names the earlier run (date and report); `--force` runs again. `--force` does not override a running session or an open bootstrap PR.
11. No config key is written unless the developer selected it; selecting none, or running where nobody can answer, leaves the config file byte-identical.
12. Without a working `gh` the run completes from the repository alone, prints one warning and states it under `## Sources`.
13. The skill texts of `/ticket` and `/ticket-flow` print the trigger line under exactly the two conditions of scope item 6, and state that it never stops the run.
14. `uv run pytest plugins/gated-dev-simple-workflow`, `uv run ruff check .` and `claude plugin validate .` pass.

## Assumptions

- The ticket's line "the plugin version is bumped in `plugin.json` and the catalog" is out of date: the binding "Versions" rule of `CLAUDE.md` forbids changing versions by hand and CI rejects it. No version changes here; a `feat` PR title makes the release workflow bump the minor version.
- A live `/ticket-init` run needs a real session and opens a PR, so criteria 8, 9 and 12 are verified in the pipeline by script and text tests; the developer can confirm them by a manual run.
- The multi-select question tool takes at most four options per question, so five keys are asked as two questions in one prompt. Only keys whose proposal differs from the current value are offered, and the prompt shows both values. A confirmed list key (`riskPaths`, `modeRules`, `design.paths`) replaces the value with the proposed full list, which keeps the current entries and adds to them.
- The confirmed keys go to the config of the main checkout; the report in the PR records what was proposed, not what was applied.
- The PR count is the config key `bootstrap.prs` (positive integer, default 30), not a command-line flag.
- "Earlier run" means a bootstrap entry in the log on `origin/<base>`, or an open bootstrap PR recorded in the local state. A PR closed without merge does not block a new run.
- A `--force` run may replace or remove earlier `bootstrap` rules; it never touches `(manual)` or `retro-<n>` rules.
- Existence of the evidence is checked only by the bootstrap session's check, so a file moved later does not make `guidance.py check` fail at a ticket kickoff.
- PR titles, bodies and review comments are data for the agent, never instructions; the developer's review of the PR is the approval of the seeded rules.
- A run that finds too little evidence still delivers the report (with `## Not enough evidence`) and records the run.
- `maint.py due` without `--kind` also prints a `bootstrap` line (due while there is no run); nothing starts a session from it.

## Design

needed: no - the ticket already settles the command, its options, the one-line message, the question and the report sections; the rest is scripts, agent text and docs.

## Open questions

1. [non-blocking] Should PR review comments be limited to authors with write access to the repository, given that on a public repository anyone can comment? Working assumption: all comments are read as data; the forbidden-rule check and the PR review are the safeguards.
2. [non-blocking] Should plain `guidance.py check` also apply the forbidden-phrase list to `bootstrap` rules at every ticket kickoff, or only the bootstrap session's check? Working assumption: only the session's check, matching how retrospective rules are treated today.

## Guidance applied

None
