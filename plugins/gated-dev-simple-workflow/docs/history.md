# gated-dev-simple-workflow: design decisions and history

This file replaces the finished plan files that used to sit in
`docs/plans/`. Git history keeps the full text.

### Origin and binding decisions

The `/ticket` pipeline (skill, four stage agents, launcher, PR watcher)
started inside a private project and was generalised into this plugin.
Decisions made with the user while porting it:

- **Workflow and gates are separate.** The pipeline knows nothing about gate
  internals. It runs the same with or without `destructive-guard` and treats
  any gate prompt or denial as a checkpoint (`NEEDS_DECISION`), never as
  something to work around. It does not call into the other plugin and
  hard-codes no path into it (the optional gate dry-run was removed in
  1.1.0).
- **Files by default, a tracker optional.** The ticket is
  `<ticketsDir>/<KEY>/ticket.md`, and the key is free-form. The first port
  ruled out any tracker (2026-11-19). That was reversed on 2026-11-21: with
  `tracker` in `.claude/gated-dev-simple-workflow/config.json`, the orchestrator fetches the issue
  into `ticket.md` and moves it through its statuses using the session's own
  Jira tools. The stage agents stay tracker-free either way. GitHub issues
  became a second tracker type in December 2026
  ([GitHub tracker](#github-tracker-december-2026)). Other tracker steps go into
  `orchestratorRules` (one section per pipeline event).
- **Orca and iTerm2 are supported**, as well as plain `git worktree`. The
  skill detects the host and adopts a linked worktree it was opened in. The
  launcher opens one session per ticket.
- **Plan approval is always a stop point** (until 0.17, which added opt-in
  auto-approval, see below). After it, the run commits,
  pushes, opens a PR with `gh` and watches it. New feedback starts a
  follow-up round; a merge sends a notification and removes the worktree
  (the branch is kept).
- **Public repo hygiene:** no source-project names, ticket keys or branch
  names, and neutral placeholders (`PROJ-1`, `apps/web`).

### What was checked end to end

The pipeline was run in a private demo repo: by hand, through the launcher
in Orca and in iTerm2, headless (`claude -p '/gated-dev-simple-workflow:ticket <KEY>'`,
`--continue` to answer a stop point), `--status`, interrupt plus `--resume`,
gated rows with real rule IDs, the `unknown` path without the gate, spec
questions, a denial treated as a checkpoint, and a full PR feedback round
through to merge and cleanup. Findings worth knowing:

- The plugin cache is a copy. After changing the plugin, run
  `claude plugin update gated-dev-simple-workflow@gep-claude-marketplace` in
  the project before the next run.
- The launcher read `.claude/gated-dev.json` from the main checkout, while
  a session in a worktree read the base branch's copy, so they could differ.
  Since 0.16 the config is a local file that everything reads from the main
  checkout.
- A `Bash(git push:*)` deny in Claude Code settings doesn't match
  `git -C <worktree> push`.
- The watcher exits `0` for feedback, merged or closed, `1` on error and
  `2` on usage errors. Distinct non-zero codes per outcome made Claude Code
  report a merge as a failure.

### Python port (0.9, November 2026)

The launcher, the PR watcher and the notification hook were rewritten in
Python (>= 3.14, standard library only), and the repo contains no
JavaScript. `hooks/notify.py` starts through `hooks/run-python.sh`, which
uses the same interpreter lookup as the gate (`GATE_INFRA_PYTHON`, then
`python3.14`, then `python3`, always with `-I`). Unlike the gate,
notifications are best-effort: with no suitable Python the hook stays
silent. `jq` is no longer needed.

### One Python launcher (0.20.1, December 2026)

Skills start every script through `scripts/run.sh` (`GATE_INFRA_PYTHON`,
else `python3.14`, else `python3`, always `-I`) instead of choosing an
interpreter themselves; they used to try only `python3` and missed an
installed `python3.14`. Without Python 3.14+ the script prints one line,
`Requires Python 3.14+, ... Fix: uv venv ...`, and exits 3. `hooks/run-python.sh` wraps
`run.sh` silently. A test rejects any other way of starting Python in the
skills and the README.

### Class refactor (November 2026)

One class per file, with no change in behaviour:
- `gated_dev/launch/`: naming, terminal commands, ticket project, Orca
  worktrees, launcher, CLI;
- `gated_dev/watch/`: PR client, feedback detector, watcher, CLI;
- `notify.py`, `process.py`, and one file per exception (`launch_error.py`,
  `flow_error.py`; until 0.20 they shared `errors.py`).

In 1.1.1 every module was renamed after its class (`flow/flow_cli.py`,
`launch/ticket_launcher.py`, `watch/pr_watcher.py`, `notifier.py`, `process_runner.py`, …), and
`tests/test_one_class_per_file.py` started enforcing the rule.

### Jira tracker (0.10, November 2026)

Opt-in Jira support, built in three work packages (J1 skill contract, J2
launcher, J3 docs and release). Binding decisions:

- **Off unless `tracker` is set.** Without it the pipeline behaves as before
  and makes no Jira call. Every Jira step in the skill is guarded by "when
  `tracker` is configured", and tests pin both modes.
- **The session's own Jira tools,** described by capability (read an issue,
  list and apply transitions, comment, assign, current user). No Python Jira
  client, no API tokens, and shipped files never name an MCP server or its
  tools (`tests/test_no_named_mcp.py` guards this).
- **One reference, `skills/ticket/references/jira.md`,** holds the behaviour;
  `SKILL.md` calls it at fixed events (`started`, `resumed`, `spec-done`,
  `plan-approved`, `dev-done`, `review-done`, `pr-body`, `pr-opened`,
  `pr-feedback-addressed`, `merged`, `aborted`), tracker step first, then the
  project's rules. With a tracker the rules may not define `intake`.
- **Stage agents stay tracker-free.** They get one generic rule: never change
  anything outside the worktree through any tool, because they inherit the
  session's Jira tools.
- **Forward-only statuses:** kickoff → In Progress, PR opened or reused → In
  Review (new; the source never had it), merge → Done. Abort, restarts and PR
  feedback rounds change nothing. A transition is found by target status
  name, then by transition name.
- **Failures are warnings** in `state.warnings` (stage `tracker`) and never
  stop the run, except an unreadable issue or missing Jira tools at kickoff,
  which stop before anything is created. Failed comments queue in
  `state.tracker.pending`. A merged PR removes its worktree even when Jira
  lags.
- **Launcher:** `TicketProject.read_config` validates `tracker`, and a Jira
  key with no `ticket.md` opens in the main checkout titled with the plain
  key. `--all` never queries Jira.
- **Not built:** other trackers (`tracker.type` leaves room), and moving the
  issue back during PR feedback rounds. The parent-based picker came in 0.11
  (see [Ticket flow](#ticket-flow-011-november-2026)).

Still to do: a manual acceptance run in a demo repo with a sandbox Jira
project (never a real team project). It covers the kickoff, the move to In
Review at PR open, a PR feedback round, merge and `--resume` (no second
merged comment), a missing target status (warning only) and a session
without Jira tools (kickoff stops). The step-by-step plan, with the full
acceptance list, is in git history (`docs/plans/jira-tracker/`).

### Ticket flow (0.11, November 2026)

`/ticket-flow <PARENT>` picks the subtasks of one Jira parent and launches
each as a `/ticket` session. Built in five work packages (F1 flow state, F2
wait and CLI, F3 launcher summary and config, F4 skill and references, F5 docs
and release). Binding decisions:

- **D1. A skill with a Python helper.** The skill does the Jira reads and the
  judgement; `scripts/flow.py` does everything deterministic (state, git,
  `gh`, launching, waiting) and has tests. Same split as `/ticket` and
  `watch_pr.py`. The skill uses the session's Jira tools, not a Jira client.
- **D2. Waiting is a background process that exits on an event.** `flow.py
  wait` polls and prints one JSON line; the session wakes, acts and waits
  again. Closing the session stops it; `/ticket-flow` continues from the
  saved state.
- **D3. Flow state in the git common dir**
  (`$(git rev-parse --git-common-dir)/gated-dev/flow/<PARENT>.json`): shared
  by every worktree, never committed. Runs keep their own `state.json`, which
  the flow only reads.
- **D4. Two-step pick.** A hard filter on the Jira data (status, exclusions,
  `is blocked by` links), then judgement with `flow.pickRules`. Launch
  reasons are recorded in the state; a "nothing ready" reason is only shown
  in chat (a known limit).
- **D5. Merged means Done for the pick,** even when Jira has not caught up.
- **D6. A slot is a run that needs the pipeline.** `awaiting_plan_approval`
  and `awaiting_design_choice` hold a slot; `done` (PR open) and the ends (`merged`, `aborted`) free it.
  `flow.max` defaults to 1.
- **D7. Jira writes stay in `/ticket`.** `/ticket-flow` reads Jira and
  launches sessions, nothing else.
- **D8. Requires `tracker`.** A file-based flow is not part of it.
  Superseded in 0.20: the file flow is the default (see
  [File flow](#file-flow-020-december-2026)).

Known limits and open questions are in [the flow reference](../skills/ticket/references/flow.md#known-limits).
The manual acceptance run (a demo repo and a sandbox Jira project, never a
real team project) is still to do. The plan is in git history
(`docs/plans/ticket-flow.md`).

### Ticket modes (0.13, November 2026)

`heavy`, `medium` and `light` modes cut the pipeline for tickets that do not
need all of it (details: [modes.md](../skills/ticket/references/modes.md)). Built
in eight work packages: config keys, launcher (`--model`, `--mode`), flow CLI,
the `modes.md` and pipeline-spec references, stage agents, the `/ticket`
orchestrator, `/ticket-flow`, then docs and release. Binding decisions:

- **D1. Decided once, at kickoff, without asking.** Medium and light skip the
  spec stage, so the decision cannot come later. The developer redirects at
  plan approval, which stays a stop in every mode.
- **D2. Rules in a fixed order.** `--mode`, config `mode`, then the ticket
  against the escalation list, `riskPaths`, open questions and size; the
  heavier mode when unsure.
- **D3. Raise only.** The planner, the developer at plan approval and a
  `riskPaths` hit after dev in light mode can raise; nothing lowers.
- **D4. The session model follows the mode.** A running session cannot change
  its model, so the launcher starts it on `modes.<mode>.session`.
- **D5. The stage set is not configurable.** A configurable list would make
  the approval points and the state machine depend on the project.
- **D6. Without a spec, the plan carries the acceptance criteria.** The
  planner writes `## Acceptance criteria` from `ticket.md`; dev and reviewer
  read them from `spec.md` when it exists, else from `plan.md`. A missing or
  unclear criterion is a planner `NEEDS_DECISION`, which takes over the
  role of the post-spec stop.
- **Settled while building.** The session-model question comes after kickoff
  setup, so a restart loses nothing; the restart command starts with
  `cd '<worktree>'`. A run without a recorded mode counts as heavy. Raising to
  heavy is only possible before plan approval. A light PR feedback round
  re-checks `riskPaths` before skipping the reviewer. The launcher refuses
  `--mode` for a key that already has a run (the recorded mode wins).
- **Decided 2026-11-22.** A hand-started session on a weaker model than the
  mode wants asks restart or continue (a weaker mode in a stronger session is
  never asked). Light mode gets no review just because the plan lists gated
  operations: only `riskPaths` or an explicit raise add it. `haiku` is
  forbidden as a session model: the session is the orchestrator, and the
  config check rejects `haiku` and any `claude-...haiku...` id.
- **Left for later.** With dev tiers (a separate plan), the mode would bound
  the tier: heavy at least `workhorse`, light at most `workhorse`.

The manual acceptance run (a private demo repo) is still to do: one ticket
per mode, a `/ticket-flow` parent with small and large subtasks, a light
ticket touching `riskPaths`, a planner raise to heavy, a hand-started Sonnet
session that decides heavy, and `--resume` of a light run. The plan and its
task files are in git history (`docs/plans/ticket-modes*`).

### Dev tiers (0.14, November 2026)

The single dev agent became three tiers, so cheap work does not run
on the strongest model and hard work does not run on the weakest. Built in
six work packages (config, three agents, planner advice, pipeline spec,
orchestrator, docs and release). Binding decisions:

- **Three agents, one contract.** `ticket-dev-godzilla` (opus, high),
  `ticket-dev-workhorse` (sonnet, high) and `ticket-dev-pawn` (haiku, medium)
  share trailers, report and escalation list; only "Your level" differs.
  The old single agent is gone. `models.dev` is replaced by `models.devGodzilla`,
  `devWorkhorse` and `devPawn` and is a config error.
- **Choice.** The planner advises a tier in `plan.md` (`## Dev tier`); the
  orchestrator decides at H2 by the first rule that applies: config
  `devTier`, a tier the developer named, `workhorse` instead of `pawn` when
  gated operations, `riskPaths` files or a marked risk are involved, the
  planner's tier, `workhorse`. It is stored in `state.devTier`.
- **Pawn runs on haiku (2026-11-22).** Pawn stops with `tier too low` when a
  step needs a choice the plan does not make.
- **Promotion (2026-11-22).** Automatic, all the way up, in every dev mode
  (`implement`, `fix-review`, `fix-pr`), for `tier too low` and
  `verification failed`; each tier is left at most once per run. From
  `godzilla`, `verification failed` is H6 and `tier too low` is H3.
- **Implementation choices.** A promotion applies to the current dev run only:
  `devTier` stays as decided at H2, and every promotion is recorded in
  `devTierHistory` and `warnings`. `--resume` in stage `dev` uses the highest
  tier already reached. Fix-review round 2 and later run one tier up; a fix-pr
  round uses `pawn` for purely mechanical feedback.
- **With modes.** The mode bounds the tier of every dev run: heavy at least
  `workhorse`, light at most `workhorse` (a light plan that needs `godzilla`
  raises the mode instead). Promotion is not bounded by the mode.
- **Left out: O1.** A tier per plan step is an open question and not part of
  this version.

The manual check (a docs ticket → `pawn`, a normal feature → `workhorse`, a
decided schema change → `godzilla`, forced promotions, wording-only PR
feedback → `pawn`, and pawn on haiku keeping the dev contract) is still to
do in the demo repo. If pawn breaks the contract, the first fix is a tighter
"Your level" section, not a different model.

### Dev tasks (0.15, November 2026)

One dev agent built the whole plan, and on big tickets its context window
ran out. The planner now groups the steps into tasks (`## Tasks` in
`plan.md`: `Steps`, `Read first`, `Provides`, `Tier`), and the `/ticket`
skill spawns one dev agent per task with `TASK=T<n>`, one after the other in
the same worktree. Binding decisions:

- **Sequential only.** Tasks run in order, never in parallel: parallel agents
  in one worktree would see each other's half-done changes and race on git,
  and separate worktrees per task cost more than they save.
- **Small contexts.** A task agent reads its own steps, its `Read first`
  files and the `Provides` contracts of earlier tasks, not the whole plan.
- **Tier per task.** The H2 tier rules run per task (`state.taskTiers`);
  `devTier` is the plan's tier, at least the highest task tier, and runs the
  fix rounds. Promotion is per task (`devTierHistory` entries get `task`).
  This answers O1 of the dev tiers at task level.
- **Verification.** Every task runs its steps' checks; only the last task
  runs the plan's `## Verification` and completes `dev-report.md` (one
  `## Task T<n>` section per earlier task). Resume continues with the first
  task that has a step without a `Plan-Step` commit. A plan without
  `## Tasks` runs one agent as before.

### Local config (0.16, November 2026)

The config was `.claude/gated-dev.json`, committed with the project, and
each checkout read its own copy: a worktree session saw the base branch's
version, the launcher the main checkout's. It now lives in
`.claude/gated-dev-simple-workflow/config.json` of the main checkout and is
local. Binding decisions:

- **Created on first use, not on install or update.** Claude Code plugins
  have no install or update hook, and a `SessionStart` hook would add the
  folder to every repo opened. The first `/ticket` session, launcher or
  `/ticket-flow` command in a clone creates the file.
- **Ignored through `.git/info/exclude`.** The same step appends
  `/.claude/gated-dev-simple-workflow/` next to the existing pipeline
  entries, so the project's `.gitignore` is never changed.
- **One copy per clone.** The skill, the launcher and the flow CLI all read
  the main checkout's file (first entry of `git worktree list`), never a
  worktree's.
- **Migration by moving.** When the new file is missing and the old
  `.claude/gated-dev.json` exists, it is moved (not copied), so the settings
  carry over and only one file is left; the developer commits the deletion.
  Without either file, the template `templates/config.json` is copied: every
  key with its default, `null` where the default is "not set". A test keeps
  it equal to the defaults in code and in SKILL.md section 8 (`riskPaths`). Dry runs and `--status` move nothing
  and read the old file.

### Plan auto-approval (0.17, December 2026)

Plan approval was a stop in every run. An opt-in skips it. Binding decisions:

- **Off by default.** Config `autoApprovePlan` (`false`) or the per-run
  option `--auto-approve`. There is no per-run way to turn it off; a config
  `false` never turns off a run's recorded `true`. The run records
  `autoApprovePlan`, `autoApprovePlanSource` and `planAutoApproved` in
  `state.json`.
- **Only H2.** Every other stop (H1, H3 to H7) is unchanged; auto-approval
  answers nothing else.
- **Falls back to asking** when the plan lists gated operations (those are
  what the developer is meant to see before dev), when the planner's
  `## Mode` line is invalid, and after a change request in the same run.
- **Visible afterwards.** The H2 summary is printed anyway, the approval is a
  decision in `decisions.md` (committed with the plan), and the PR summary
  says `Plan: auto-approved`.
- **Not a mode.** Independent of heavy, medium and light, and of
  `/ticket-flow`, whose launched sessions read the same config.
- **Launcher.** `launch.py --auto-approve` adds the option to the `/ticket`
  prompt of every session it opens, a resume included. `flow.py launch` has
  no such flag: a flow uses the config key.

### Auto-merge (0.18, December 2026)

A run could only end in a PR. An opt-in merges into the base branch instead.
Binding decisions:

- **Off by default.** Config `autoMerge` (`false`) or the per-run option
  `--auto-merge`, recorded as `autoMerge` and `autoMergeSource` in
  `state.json`; like auto-approval there is no per-run way to turn it off, and
  it cannot be turned on once a PR exists.
- **Into the base the worktree came from.** The target is `baseBranch` of the
  run on `origin` (the same ref the branch was created from), never another
  branch. One `--no-ff` merge commit, so the base's first-parent history shows
  one commit per ticket and the trailer `Ticket-Merge: <KEY>` finds it; the
  merge is made on a detached HEAD so the base is never checked out in the
  worktree, and the worktree goes back to its branch afterwards.
- **Never without a review.** A light run is raised to medium (R5,
  `by: autoMerge`). Open review findings are merged only after Accept as is.
- **Never forced.** A plain push that only fast-forwards the base; a moved
  base is merged again (up to three times), and verification re-runs on the
  merge when the base moved. A conflict asks, with a PR as the fallback,
  unless `autoResolveConflicts` is on
  ([0.21](#conflict-resolution-in-auto-merge-021-december-2026)).
- **Closes like a merged PR.** Section 9d runs with the merge commit instead
  of the PR; the tracker goes to Done (comment `Pipeline: merged into <base>`).
  `/ticket-flow` counts a run that is gone after an auto-merge as merged by
  finding its `Ticket-Merge:` commit on `origin`.
- **Launcher.** `launch.py --auto-merge` passes the option on; `flow.py
  launch` has no flag, a flow uses the config key.

### File flow (0.20, December 2026)

`/ticket-flow` without a `tracker` used to stop ("needs a Jira tracker"), so a
repo with ticket files had no flow. Since 0.20 the file flow is the default
and Jira is the variant. Decisions:

- **F1. The tickets are the existing ticket files.** No new folder or format:
  `<ticketsDir>/<KEY>/ticket.md`, as `/ticket` and the launcher already use.
- **F2. The parent is a name, `all` by default.** `parent:` in the front
  matter groups tickets; `/ticket-flow` alone runs every ticket. `all` is
  accepted whatever `keyPattern` says.
- **F3. Order and dependencies in front matter.** `rank`, `blockedBy`,
  `status: done`: the Jira flow's Rank, `is blocked by` and To Do filter.
- **F4. The hard filter is code.** `flow.py candidates` (read-only) applies
  it, so the driver's judgement step only reads the ready tickets. A leftover
  `<KEY>/*` branch blocks a ticket, so a ticket done before the flow existed
  is not run twice.
- **F5. `flow.jql` needs a tracker.** Setting it in a file flow is a config
  error; the other `flow` keys apply to both.

### Flow fixes (0.20.2, December 2026)

A file flow with `autoMerge` opened some tickets two or three times. Two
causes, both in how the flow read an auto-merged run:

- **A merged run counted as an orphan.** The waiter marked any ticket that
  became merged without a live PR watch as `merged-orphan`, and the driver
  relaunched it. An auto-merge has no PR and no watch, and its cleanup removes
  the worktree, so every auto-merged ticket seen merged before its stage
  turned `merged` was relaunched. The launcher found no run and started the
  ticket again in a new worktree (`<KEY>/<slug>-2`). Now only a run that still
  exists, has a merged PR and waits in `done` or `addressing_review` is an
  orphan, and the driver relaunches with `launch.py --resume`, which refuses
  a key without a run.
- **A merging run looked gone.** An auto-merge builds its merge commit on a
  detached HEAD (section 9e). The run lookup only knew `<KEY>/*` branches, so
  for those minutes the run was gone: the flow marked it `aborted` and freed
  its slot, and a later `--retry` would run it again. A detached worktree
  whose `state.json` names a `<KEY>/*` branch is now the run (in the flow, the
  launcher and `/ticket`).

### Conflict resolution in auto-merge (0.21, December 2026)

Auto-merge asked on every conflict, even when two tickets had only added a row
at the same spot of a shared table. `autoResolveConflicts` (`false`) lets the
orchestrator resolve it in the merge commit. Decisions:

- **Config key only, read at the conflict.** No flag and no copy in
  `state.json`, so turning it on and resuming is enough.
- **Both intents or a question.** Never one side wholesale; contradicting
  sides and escalated decisions still ask.
- **Always verified, always recorded.** The plan's verification runs on the
  merge commit before the push; the paths are in the commit message,
  `merge.conflictsResolved` and the final report.

### New options reach existing configs (1.0, December 2026)

The template was copied once, so an option added by a later version never
showed up in an existing config file. Decisions:

- **Filled on use.** `ensure_config` adds every template key the file lacks,
  inside `models` and `modes` too, with its default and prints the names.
  Adding a key to `templates/config.json` (a test requires it) is all a new
  option needs.
- **Never changes a set value.** `null` and lists count as set. An invalid
  file is not touched; the run reports it as before. Dry runs and `--status`
  write nothing.
- **One implementation.** `/ticket` runs `launch.py --ensure-config` instead
  of creating the file by hand from the skill text.
- **A written default is a set value.** As with the copied template, a later
  change of a default in the plugin does not reach a file that has the key.

### Lean gate follow-up

`destructive-guard` 1.0 decides with the Jev classifier only and has no rule
ids. The `## Gated operations` table therefore had a `Gate` column instead of
`Rule ID`, filled from `check` only when `dryRunGate` was true.

### Gate dry-run removed (1.1.0, December 2026)

`destructive-guard` 3.0 dropped its `check` skill, so the planner no longer
dry-runs its calls, and `## Gated operations` keeps only the `Command` and
`Reason` columns, the planner's own list of calls likely to ask. The
`dryRunGate` key is gone from the template; since earlier versions wrote it
into every local config file, an old file that still has it is accepted and
the key ignored.

### Project guidance layer (1.2.0, December 2026)

Projects needed to tell the stage agents their own conventions without
forking the plugin. Decisions:

- **Two parts per agent.** The shipped agent file is the fixed part (contract,
  stop points, scope, final line); the project's file is a second part read on
  top of it. The same identical "Project guidance" section sits in all six
  agents, and a test pins it.
- **No copies in `.claude/agents/`.** A project-level copy of an agent would
  freeze the fixed part at the version it was copied from and miss every
  later plugin fix; a guidance file only adds rules.
- **`workflowDir` is committed.** It defaults to `docs/workflow` and may not
  lie inside `.claude/gated-dev-simple-workflow/` (local and git-ignored), and
  it and `ticketsDir` must not contain each other: guidance has to be the same
  in every clone and on every ticket branch, and the ticket directories belong
  to the stages, so none of them may lie under `workflowDir`.
- **The worktree copy.** The orchestrator reads and passes the guidance of the
  ticket worktree, so a ticket runs with the guidance of the branch it was
  started from.
- **Warnings, not stops.** A malformed file is reported as a `guidance`
  warning at kickoff (and listed under `## Skipped checks`); the agent of that
  role runs without it. Guidance is optional, so a typo must not block a run.
- **Precedence.** The fixed part, the ticket, the plan and `DECISIONS` win;
  rules that would skip a check, answer a stop point, get around a gate,
  change the final line or widen the scope are ignored and named under
  `## Guidance not applied`. Guidance can add rules, never weaken a stop.
- **Stage agents never write there.** The scope check fails on a change under
  `workflowDir`. The reviewer cannot read the local config, so the orchestrator
  passes `WORKFLOW_DIR=` to it, only when the branch changes `guidance/`,
  `maint/`, `retro/`, `claude-md/`, `bootstrap/` or `config-proposals.json`, and
  the reviewer names each such path as a critical finding. At first the fence was
  the whole directory, so a report a ticket had to write there could pass only
  through an H5 accept.
- **Nothing writes guidance automatically yet.** The rule ids and the origin
  `(retro-<n>: KEY, ...)` leave room for a later retrospective stage; for now
  every rule is written by hand.

### Run record (1.3.0, December 2026)

`state.json` is ignored and disappears with the worktree, so nothing was left
of a finished run for a later retrospective. Decisions:

- **A deterministic writer, not a subagent.** `scripts/run_record.py write`
  builds `run.json` from `state.json`, the git history and the plugin manifest;
  the same inputs always give the same file, and only the orchestrator writes
  it (the scope check and the reviewer treat any other change as a failure).
- **Counts come from git.** Review rounds are the commits of `review.md` in
  `<baseRef>..HEAD`; the finding counts and verdict of each round are read from
  that version of the file, so a later edit does not change them.
- **No texts, no paths.** Decision questions and answers, the worktree, the
  host, the watch and the tracker never enter the record, and every string is
  scrubbed of the worktree path, the home directory and any other absolute
  path.
- **`completedAt` stays when nothing else changed.** The writer compares the
  parsed data and leaves an equal file untouched, so a resume or a formatter
  makes no empty commit.
- **One reader.** `RunRecord` validates the version and every key; it is the
  only way later tools read the file.
- **A writer failure is a warning.** It is recorded as a `run-record` warning
  and the run goes on without a record, like a failed guidance check.

### Maintenance base (1.4.0, December 2026)

The retrospective and the CLAUDE.md review run on a schedule that is not a
ticket run: "every 10 finished tickets" and "once a week". Both need the same
four things, so this release builds them once. Decisions:

- **A deterministic due check, not a model counting.** `maint.py due` answers
  from git and two small files, the same way every time, and prints the numbers
  behind the answer. A kind that is disabled, running or waiting on an open PR
  is never due.
- **A committed log plus a local state.** The log (`<workflowDir>/maint/log.json`)
  is what each delivered run covered and is shared through git; the state (in the
  git common dir, atomic writes under a pid lock) is what this clone launched,
  finished and opened, which no other clone should see. The due windows start
  from whichever is later. The lock and atomic write code of `/ticket-flow` was
  extracted into `LockedStateFile` and shared instead of copied.
- **Everything is read from `origin/<base>`.** The corpus and the log are git
  objects of the base branch, so the answer is the same from any worktree and
  branch, and it is as new as the last `git fetch`. "Completed ticket" means a
  `run.json` added there (see the run record above); later edits do not count a
  ticket twice.
- **One table of kinds.** `MaintKinds` holds each kind's command, config key,
  model key, id rule and defaults, so a later kind or command changes one place;
  tests add a `demo` kind through the constructor, so none is shipped.
- **Answered decisions.** The retrospective applies its changes itself
  (`retro.autoApply` is `true` by default; a project can set it to `false`); the
  CLAUDE.md review delivers a PR (`claudeMd.delivery` is `pr`; `merge` is opt-in);
  the default scheduling is the local due check when `/ticket` or `/ticket-flow`
  starts, and a cloud schedule or CI cron job are documented options only.
- **Interpretations** the base makes (documented in `maintenance.md`):
  1. `due`, `corpus` and `status` read the log from `origin/<base>`; `record`
     reads and writes it in the current worktree.
  2. The state keeps `launch`, `finished` and `covered`; windows start from
     `covered`, so a `failed` run does not move them.
  3. The PR URL reaches the state through `maint.py pr`, because the log entry
     is committed before the PR exists.
  4. No test kind ships; tests pass a table with one.
  5. `models.retro` and `models.claudeMd` are session models, so `haiku` is
     refused like for `modes.*.session`.
  6. `record` works only on a branch `maint/<kind>-*`.
  7. `launch.py --maint` refuses while a launch runs or its PR is open, but not
     when the kind is merely not due: a manual launch stays possible.
  8. `retro.autoApply` defaults to `true`, as decided, not to the `false` of the
     first proposal.
- **A failed `gh` does not block.** A PR whose state cannot be read counts as not
  open and gives a warning on stderr, so a missing `gh` never keeps a kind
  blocked.

### CLAUDE.md review (1.5.0, December 2026)

CLAUDE.md is loaded into every session of a project, so a wrong line costs more
there than anywhere else, and a stale one is rarely noticed. The first of the
two maintenance sessions that run on the base of 1.4.0 reviews it once a week.
Decisions:

- **Conservative by construction.** The agent edits only with evidence and
  reports instead of editing when in doubt; a review that finds nothing leaves no
  commit, push or PR. Protected text (`<!-- gated-dev: keep -->` blocks and
  `(binding)` sections) is never touched, and each target may grow by at most 40
  lines.
- **The rules are enforced by code, not only asked of the agent.**
  `ClaudeMdCheck` compares the worktree with the commit the review started from:
  only targets, the report and the log may change, protected blocks must stay
  byte-identical, the budget holds, and the report has its five sections. A
  failed check gives the agent one retry, then the review falls back to
  report only.
- **A session of its own, from the same base.** It reuses the due check, corpus,
  log, state and launcher of 1.4.0; the due check at the start of `/ticket` and
  `/ticket-flow` is a side task that only ever warns.
- **Answered decisions.** Delivery is a PR by default and an opt-in merge commit
  with a PR fallback; the three ways to schedule it are the local check, a cloud
  scheduled task and a CI cron job.
- **Interpretations** the review makes (documented in `maintenance.md`):
  1. Targets are every tracked `CLAUDE.md` by default (`claudeMd.files: null`);
     a list entry is a path or a `**` glob; `CLAUDE.local.md` and the ticket,
     workflow and worktree directories are never targets; a listed entry that
     matches nothing is reported, not an error.
  2. The check compares with the merge base of `HEAD` and `origin/<base>` (or
     the launch's base commit), so commits that land on the base during the
     session are not taken for the agent's edits.
  3. The report is `<workflowDir>/claude-md/<id>.md` and the log's `report` is
     that repo-relative path.
  4. A report-only delivery needs a log entry with `changed: []`, so `record`
     got one additive flag, `--report-only`.
  5. The skill trusts the check's `changedTargets`, not the agent's `CHANGED:`
     line, and prints a warning when they differ.
  6. A headless run (no Orca or iTerm2) creates its own worktree with
     `git worktree add` and reviews in the same session; the user's checkout is
     never switched.
  7. A dry run runs in the current checkout, writes the report to the
     scratchpad and runs only read-only commands. Since December 2026 it reads
     everything at `origin/<base>` as last fetched, because an old checkout gave
     findings the base branch had already fixed.
  8. A review with no change moves its report to the scratchpad and removes the
     worktree; the local `maint/claude-md-*` branch stays, as in `/ticket`.
  9. The two triggers are placed without renumbering the steps of `/ticket` and
     `/ticket-flow` (section 3a, and a closing paragraph of step 5).
  10. There is no config key for the budget: it is a constant (`--budget N` on
      the command line of the check).
- **Known limit.** Setext headings (underlined with `===`) are not recognised as
  `(binding)` headings; use ATX headings for protected sections.

### Design stage (1.6.0, December 2026)

Tickets that change what a user sees were planned straight from the spec, with
no step where the developer could look at alternatives. Decisions:

- **A separate, optional stage.** `ticket-designer` runs between spec and
  plan, writes `design.md` (two or three concepts with their states, text on
  screen, reused components and accessibility notes, plus a recommendation) and
  with `design.mockups` one static HTML sketch per concept. The developer picks
  one at H8; the planner, the dev agents and the reviewer get
  `DESIGN_CONCEPT=<letter>` and work against that concept (a departure is at
  least an important review finding).
- **D1: UI/UX only.** The designer owns what a user sees and does. A concept
  that needs a data-model, API or architecture change names it under `##
  Open questions`; that design stays with the planner.
- **Rule order.** The first rule that applies decides: front matter `design:`,
  then `design.when` (`always` or `never`), then, with `auto`, the spec's
  `## Design` section in heavy mode or the kickoff judgement in medium and light
  mode, and last the post-plan fallback (the planner's `design needed:` line in
  `## Mode`, or a planned file that matches `design.paths`).
- **`state.design` is written only when the question is settled.** A yes from
  any rule writes it, and so does a no from front matter or config (final). A
  no from the spec or the kickoff judgement writes nothing. So the guard of the
  fallback is literal: it runs only when `state.design` is absent, it writes
  `state.design` before the designer runs, and so it fires at most once per
  run; the second plan's `design needed:` line is ignored.
- **H8 offers the concepts and Abort; Revise is free text.** `AskUserQuestion`
  takes at most four options, so a free-text answer is the change request: the
  designer runs again with it under `FEEDBACK:` and overwrites `design.md`. No
  round limit. `design.autoApprove` chooses the recommended concept without
  asking unless a Revise already happened; it is recorded in `decisions.md`,
  the run record and the PR (`not chosen by a person`).
- **R6.** A light run that needs a design is raised to medium before the
  designer runs, so the result is reviewed; it is recorded like every raise
  (`modeHistory.by` is `design`).
- **A designer scope check.** The designer may write only `design.md` and
  `design/`. The ticket directory is untracked before plan approval, so
  `git status` shows it as one entry; the orchestrator fingerprints the other
  files of the directory before the designer runs and fails the stage on any
  change to them or any path outside the directory.
- **Flow.** `design` and `awaiting_design_choice` hold a flow slot like
  `awaiting_plan_approval`, and a run waiting for the design choice is never
  reported stale.
- **`run.json` keeps version 1 (until 1.8.0, see below).** `design` (`ran`, `concept`, `revisions`,
  `autoApproved`) is the one optional key: a record written before it existed
  is still valid and reads as "no design stage"; the writer always writes it.

### Retrospective (1.7.0, December 2026)

The guidance layer had rule ids and an origin `(retro-<n>: KEY, ...)` but
nobody to write them. The retrospective closes the loop from the run records
of the maintenance base. Decisions:

- **Auto-apply is the default, the safeguard is deterministic.** The answered
  decision is that `retro.autoApply` is `true`: one `--no-ff` merge commit
  (`Maint-Merge: retro-<n>`) on the base branch, no PR; `false` gives a PR.
  Because nobody reviews the change first, `guidance.py check --retro` is the
  gate: it fails on any path outside the report, the log and the guidance
  files, on a touched `(manual)` rule, and on a new rule without this run's
  origin, two corpus tickets or clean wording. The agent gets one retry with the
  output; after the second failure the developer chooses between delivering the
  report only and aborting.
- **The due check is local.** `/ticket` (after a merge) and `/ticket-flow` (at
  start, and when a slot frees after a merge) run `maint.py due --kind retro
  --fetch` and launch on `due`. No cloud schedule ships; both stay documented
  options.
- **Compared with the merge base.** The check compares the worktree with
  `git merge-base HEAD origin/<base>`, not with the tip, so commits that landed
  on the base after the launch never show up as the retrospective's changes.
  Rules are compared by id: a `(manual)` rule must keep id and normalised text
  (moving it to another tier section is fine), a rule is new or changed when its
  id or its text differs from the merge base.
- **`due --fetch`.** A PR merged on GitHub does not move the local
  `origin/<base>`, so the tenth ticket would not count at its own merge
  cleanup. The flag fetches the base first; a failed fetch is one warning and the
  local copy is used.
- **The forbidden list catches obvious wording only.** It is a list of regexes
  per case (skip a check, answer a stop point, get around the gate, change the
  final line, widen the scope, lower a mode, remove a check, name a model). A
  rephrased rule passes it; the precedence rules of the guidance layer still
  apply when an agent reads such a rule, and the report and the merge commit are
  there to read and revert.
- **Dry run writes to the scratchpad.** `--dry-run` copies `<workflowDir>` from
  the corpus commit into the scratchpad, lets the agent edit that copy and prints
  the report path and a `diff -ru`. It launches, fetches, records and commits
  nothing, and the check is not run (there is no worktree change to compare).
- **A seventh agent, not a mode of the reviewer.** `ticket-retrospective` has
  its own prompt contract (corpus, guidance directory, report path) and its own
  final line stage (`retro`); the six stage agents are unchanged and still never
  write guidance.

### Richer run record (1.8.0, December 2026)

The retrospective could count raises, rounds and findings but not tell whether
a guidance rule helped, what a stage cost or whether a merged ticket held.
Decisions:

- **Version 2, and the reader takes both.** `stages` and `guidance.applied` are
  new required keys of version 2. `RunRecord` reads versions 1 and 2 (version 1
  reads as `stages: []` and `guidance.applied: {}`), rejects any other version
  and every unknown key, so a window can mix both and the corpus never parses
  `run.json`.
- **The orchestrator records the stage runs, the writer derives the rounds.**
  Each stage agent spawn is one entry of `state.stageRuns` (stage, `startedAt`,
  `finishedAt`, model, tier, tokens). The writer drops malformed entries,
  normalises the times to UTC, sorts by start and counts the round of each
  stage itself, so a miscount in the state cannot make an invalid record.
- **Tokens are never estimated.** They are `{input, output}` only when the
  session reported both counts as separate numbers, else `null`. A total alone
  is `null`. The retrospective reports the runs without tokens as unknown.
- **`## Guidance applied`.** Every stage agent ends its stage file with it: the
  ids of the rules that changed what it did, one `- G-<role>-<n>` per line, or
  `None`. The writer collects the ids of the files committed at HEAD and of
  every committed `review.md` round, by role, sorted. A version 1 record has no
  `applied`, so the retrospective counts it as unknown, not as "not applied".
- **The outcome stays outside the committed record.** It exists only after the
  merge, so `run_record.py outcome` computes it from the base branch when the
  retrospective needs it: the merge (the `Ticket-Merge:` trailer, else the
  first-parent commit that adds `run.json`), whether it was reverted in the
  period `retro.outcomeDays`, the follow-up fixes and CI.
- **Follow-up fixes are an indicator.** A later non-merge commit in the period
  counts when it touches a file of the merge and either its subject starts with
  `fix` or its message names the ticket key. Files every ticket touches (a
  manifest, a catalog) let an unrelated fix count; the number is not proof.
- **No `gh`, no CI answer.** `ciFailedAfterMerge` is `null` with one warning;
  runs missing from the first 200 of the branch also give `null`, never a false
  `false`.

### Project-local Python and headless maintenance (1.9.0, December 2026)

The plugin needs Python 3.14 and many machines have none on the `PATH`. The
only options used to be an environment variable or a system install. Decisions:

- **`.gep-sw-venv` in the main checkout.** `scripts/bootstrap.sh` creates
  `<main checkout>/.gep-sw-venv` (the parent of the git common dir), not one
  folder per worktree, so a worktree created for a ticket finds the interpreter
  without another download. It is git-ignored through `.git/info/exclude`, like
  the config, and a repository that is not an ordinary checkout (bare,
  `--separate-git-dir`, a submodule) skips it: `run.sh` falls back to the
  `PATH`, `bootstrap.sh` refuses with one line.
- **Why `--no-bin`.** `uv python install` links `python3.14` into
  `~/.local/bin` by default. The script passes `--no-bin` and an install dir
  inside the folder, so it touches nothing outside `.gep-sw-venv` and `uv`'s
  cache; it never installs `uv`, never runs `--default` and never edits a shell
  profile. `--no-bin` exists since uv 0.8; an older uv fails with that hint.
  `--no-config` keeps a project's `uv.toml` or `UV_PYTHON` pin out of it.
- **`GATE_INFRA_PYTHON` does not fall through.** When it is set and unusable,
  `run.sh` exits 3 instead of trying the folder: an explicit choice that is
  wrong is an error, not a hint. The message names the variable, so the skills
  do not offer to create the folder in that case.
- **Probes with `-I -B`.** Every candidate is run once with `-I -B -c` to check
  its version (about 30 ms), so `PYTHONPATH`, a `sitecustomize` or a stray
  `.pyc` of the project cannot change the answer; an old `python3` is skipped
  instead of failing later on a syntax error. Every script and the hook start
  through `run.sh`, so the order is in one place.
- **Ask on first use, never silently.** The skills ask once before running
  `bootstrap.sh` (it downloads a Python); `--auto-approve` does not answer that
  question, and the read-only modes only show the line. `launch.py
  --ensure-config` prints which Python it found (`python: <exe> (<version>,
  <source>)`) or why the folder is broken.
- **A retrospective in the session on a plain host.** The launcher only opens
  tabs in Orca or iTerm2. `/ticket-retro --force` now creates its worktree
  itself, as `/claude-md-review --force` does, and the retro triggers of
  `/ticket` and `/ticket-flow` use it there, so a plain terminal, a cloud task
  or a CI job gets the retrospective instead of a `skipped` line. It blocks the
  session while it runs, and a question nobody can answer ends as Abort. The
  CLAUDE.md triggers stay a `skipped` line on a plain host; only the explicit
  `/claude-md-review --force` runs headless.

### Config proposals (December 2026)

Only guidance prose adapted to what the tickets showed. The settings that decide
cost and safety (mode rules, risk paths, the dev tier, the setup and format
commands) stayed as first written, and guidance may not change them. Decisions:

- **Seven keys and no others.** `modeRules`, `riskPaths`, `design.rules`,
  `design.paths`, `devTier`, `setupCommand` and `formatCommand`. Models, stops,
  delivery and the tracker stay the developer's own.
- **Lists only grow.** A proposal can add a risk path or a rule, never remove
  one or lower a mode. A list proposal is identified by the entries it adds, and
  only those are written, so accepting it never copies another clone's own
  entries.
- **A committed file, answers per clone.** The config is local and git-ignored,
  so proposals travel through the repository. Each answer is kept in the git
  common dir, shared by the worktrees of one clone, and covers the exact change
  that was shown.
- **Read from `origin/<base>`.** Never from the working tree, so an unmerged
  branch cannot put its own proposal in front of you, and a clone sees the
  proposals from any checkout once it has fetched.
- **The committed file is not trusted.** The retrospective may be delivered
  without review, so every entry is checked again when it is applied, commands
  are shown in full, and there is no write without an answer. `--auto-approve`
  does not answer the question.
- **Behind the review fence.** Only a retrospective writes the file, so a ticket
  branch that changes it is a critical review finding, as for guidance.

### Telemetry (December 2026)

Opt-in anonymous numbers across installs (see [Telemetry](../README.md#telemetry)).
Decisions:

- **Off means off.** With telemetry not enabled the commands stop after reading
  the config: no marker, no install id, no connection.
- **Built field by field.** Each event class lists every allowed dotted path
  (`FIELDS`), restricts every value and refuses anything else. It is never a
  filtered copy of `run.json`, whose strings hold titles, reasons and names.
- **At most one attempt.** A locked marker in the git common directory is
  claimed before anything is built: branch and kickoff time for a run, branch
  and base commit for a maintenance session. It is not kept in `state.json`,
  which the orchestrator rewrites.
- **The install id is sent only as `distinct_id`**, and lives in a state
  directory, not a config directory, so it does not end up in a dotfiles
  repository.
- **The 2 s limit is total.** The request runs in a daemon thread joined for
  2 s, because the `urllib` timeout bounds one socket operation and does not
  cover DNS.
- **Fixed failure categories** (`HTTP 500`, `timed out after 2 s`, `network
  error (<class>)`, ...) never hold the endpoint, the key or the body.
- **The run command writes its own warning** into `state.warnings`, so
  "exactly one" is tested in code; the orchestrator adds one only when the
  command could not run.
- **Property names are camelCase**, like `run.json`, which does not change.

### Cold-start bootstrap (December 2026)

A fresh install had no guidance until the first retrospective, which came after
ten finished tickets. Decisions:

- **Scripts decide, the agent proposes.** The due rule, the collection of the
  merged PRs, the check of the result and the writing of config values are
  scripts with tests; `ticket-bootstrap` only reads and proposes, and the skill
  launches, delivers and asks.
- **A third maintenance kind, not a second mechanism.** `bootstrap` uses the
  same launcher, log, state and refusals. It runs once: only the committed log
  says that it ran, so a PR closed without a merge does not block a new run.
- **A new origin.** `(bootstrap: <path or #PR>, ...)` names the evidence.
  `guidance.py check` tests its format only, so a file moved later is no problem
  at a ticket kickoff; whether the evidence exists is checked by the session's
  `check --bootstrap`.
- **Always a PR.** Nothing has tested these rules yet, so the run never merges
  into the base branch, whatever `autoMerge` or `retro.autoApply` say.
- **PR text is untrusted.** On a public repository anyone can comment, and the
  text reaches an agent that writes rules for later agents. It is marked as
  data, an outsider's comment is never the only evidence, the two commands for
  the config never come from PR text, the forbidden list runs on every new rule,
  and the result is only a PR. The list catches obvious wording only, so the
  developer's review is the real safeguard. No author name is collected.
- **Config needs a choice.** The question comes after the PR exists, and only
  the selected keys are written; the report records what was proposed, not what
  was applied.
- **The first retrospective after `retro.firstAfter` tickets (3).** This changes
  existing installs: a project without a retrospective entry gets its first one
  after 3 tickets instead of 10, and one with `retro.every` 1 or 2 waits for 3
  unless it sets `firstAfter`.
- **The retrospective owns bootstrap rules.** It may change or remove them like
  its own, so a seeded rule that does not help goes away.
- **A hint, not a start.** `/ticket` and `/ticket-flow` name `/ticket-init` in
  one line; nothing starts a bootstrap by itself.
- **Limits.** A headless run records no launch, so two parallel starts in plain
  terminals are not refused as running. `gh pr list` picks by creation date, so
  the PRs read are the most recently created merged ones.

### Scaffolding audit (December 2026)

Which stages, tiers and modes still change something: `maint.py audit`, and
`## Scaffolding` in the retrospective report (see
[The audit](../skills/ticket/references/maintenance.md#the-audit)). Decisions:

- **Read-only.** The audit writes nothing and nothing is switched off. A
  `no-effect` row is a suggestion that the developer judges.
- **The window is per step.** It takes the newest tickets that ran a step until
  they hold N runs, not the newest N tickets. So a step that stopped changing
  anything is found, and a rare one is not judged on a run or two.
- **Version 1 records are unknown.** They do not say how often a stage ran, so a
  step whose window holds one is never `no-effect`. Missing data never counts as
  zero.
- **The design recommendation is read from `design.md`.** `run.json` does not
  hold it, so the record keeps its version. Without the file the answer is
  unknown.
- **A suggestion that would lower a mode stays in the report.** The check of the
  config proposals refuses it on purpose, and it is not loosened.

### GitHub tracker (December 2026)

GitHub issues are a second tracker type, on the same level as Jira. The
orchestrator reads and writes them with `gh api` (see
[github.md](../skills/ticket/references/github.md), numbered like `jira.md`), so
no newer `gh` and no GitHub MCP server is needed. Recorded decisions:

- **Native status only.** The run sets GitHub's native issue status, assigns,
  posts `Pipeline:` comments and closes the issue after the merge. Each status
  write is read back, and a miss is a warning. No status labels, no GitHub
  Projects.
- **Native relations only.** "Blocked by" and parent come from issue
  dependencies and sub-issues; task lists and body text are not parsed.
- **Three flow sets:** the sub-issues of a parent, a milestone, a label.
- **Trusted comments.** Only comments of owners, members and collaborators are
  copied into `ticket.md`; the filter is part of the `gh` command, so other
  text never reaches the session.
- **Trusted titles of related issues.** The parent and the blockers are read
  without their body, and `ticket.md` names one without its title when its
  author is not an owner, member or collaborator or it is in another
  repository: such a title can change after a maintainer linked the issue.
- **Trusted authors in the flow.** `/ticket-flow` picks only issues opened by
  an owner, member or collaborator. `/ticket GH-<n>` started by hand runs any
  issue, because a person chose it.
- **Accepted feedback in the flow.** The text of an issue labelled
  `plugin-feedback` comes from an agent in another project, and a trusted author
  may have filed it, so `/ticket-flow` also requires the label `accepted`, which
  a maintainer adds. The rule is built in and fixed, because the flow config is
  local to a clone; it is checked in the hard filter and again at launch.

The set, its order, the hard filter and the author rule are code
(`gated_dev/flow/`), tested with a fake `gh`: the rule that keeps outside text
away from the agents must not depend on the driver following its instructions,
so `flow.py launch` checks the author again. The repository is always the one of
`origin`, because the `{owner}/{repo}` placeholders of `gh` can resolve to an
`upstream` remote. Every call names the host of `origin` (`gh api --hostname`),
because `gh` otherwise asks its default host, where another repository can have
the same name.

The automated tests never write to GitHub. A live run is a manual acceptance
step in a sandbox repository: one `/ticket GH-<n>` and one
`/ticket-flow label:<name> --dry-run`.

### Watching the ticket source (December 2026)

`/ticket-flow` looked only at the runs it had launched, so a ticket added or
unblocked while it ran waited until the developer started it again. `flow.py
wait` now checks the source too (`new-ready`, `idle-check`, `idle`; see
[flow.md](../skills/ticket/references/flow.md#wait-outcomes)). Recorded
decisions:

- **Opt-in idle.** The source check runs while runs are active or in review.
  The flow stays open when idle only with `--watch` or `flow.watchNew: true`;
  otherwise it ends as before.
- **Timed wake-up** for Jira. The waiter cannot use the session's Jira tools,
  so it returns `idle-check` every source interval while a slot is free and the
  driver runs the query. The plugin holds no credentials.
- **Read from origin.** `candidates`, the launcher and `/ticket` read a
  `ticket.md` from `origin/<base>` when the main checkout lacks it. The
  developer's checkout is not changed.

**Wake-ups are suppressed, picks are not.** A ticket the judgement step dropped
would wake the driver every interval, so the flow state records the keys already
reported or passed over. Only the wait reads that record: the pick at a flow
start and on `slot-free` still judges every ready ticket, because a dependency
named in its text may be done by then, and a ticket that found no free slot must
not be lost.

### PR conflict resolution (December 2026)

An open PR that no longer merged into its base stayed that way until someone
noticed, and `/ticket-flow` makes that common: several tickets run side by
side. Decisions:

- **On by default.** Only the ticket branch is pushed, and a person still
  reviews the PR before the merge. Existing configs get the keys with their
  defaults on the next run.
- **Two keys.** `resolvePrConflicts` is separate from `autoResolveConflicts`,
  which stays off by default: an auto-merge pushes straight to the base branch.
- **A limit of 5 rounds per PR**, configurable (`maxConflictRounds`). A busy
  base branch can start a round, with a full verification run, again and again.
- **Light mode resolves too**, without asking: the plan's verification is the
  only check, and no review stage runs over a resolution in any mode.
- **Built on a detached HEAD**, as an auto-merge is: an unpushed merge is
  dropped by switching back to the branch, so nothing needs a `reset`, and a
  merge on the ticket branch itself is always the developer's.
- **Once per base commit.** A conflict that ended in a question does not wake
  the session again until the base moves.
- **The flow leaves such a run alone.** `/ticket-flow` would report its watch
  as lost and open a second session in the same worktree; it does not while the
  session asks, after **Take over manually**, or while a resolution is at most
  `flow.staleHours` old. Between the end of a resolution and the next watch, the
  fresh `state.json` keeps it from doing so.
- **Limits.** The resolution is instructions to the session, not code: tests
  check that the skill states the rules, not that a resolution is right.

### Waiting for a background agent (December 2026)

The skills asked for the foreground, but Claude Code starts subagents in the
background by default and in an interactive session offers no way to wait. So
the skills say how to wait instead of forbidding the background. Recorded
decisions:

- **One paragraph in every skill that spawns an agent.** It is the same word for
  word and pinned by `tests/test_agent_wait.py`; a shared reference would be one
  more file to read at the moment of the spawn.
- **No environment variable is set for the user.**
  `CLAUDE_CODE_FORK_SUBAGENT=0` turns forks off for the whole session and still
  leaves the waiting to the model, and `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`
  would also stop the PR watcher and the flow wait.
- **`finishedAt` of a stage run is the time of the result,** not of the call's
  return.

### Preflight checks (December 2026)

A flow runs for hours or days, and an expired login was found only when a ticket
run hit it. Whether a login is live is a fact a command can answer. Decisions:

- **A dedicated agent runs the commands,** `preflight-checker`, on a small
  model (`models.preflightChecks`, `haiku`): the work is mechanical and its
  output stays out of the driver's context. The first version of this change had
  the driver session run them; review of the PR asked for an agent of their own.
  Each command is still a call of its own, so the approval gate and the
  permission rules see each exact command. The driver keeps the list, the
  record and the question, runs no check itself, and does not give the agent
  `fix`. `flow.py preflight` lists and records the checks and runs none.
- **Push access is read from GitHub,** from the permission of the `gh` account,
  not by `git push --dry-run`, which runs local hooks and is likely to raise a
  gate prompt at every launch.
- **The flow CLI stores no output,** only the name, the exit code and the time
  of each check.
- **No login by the plugin:** it never logs in. `fix` is text for the developer.

### Allow-list hygiene test (December 2026)

The repository is public, and the tests checked little of what gets committed
to it. Tests of both plugins now report, in the tracked text files, the ticket
keys, URLs, email addresses, local paths and MCP server names that an
allow-list does not hold, and the excluded providers. Recorded decisions:

- **An allow-list, not a deny-list.** A public deny-list of private names would
  publish the names it is meant to keep out. The excluded providers are the one
  deny-list, because `CLAUDE.md` names them already.
- **The rules ship with the plugin** (`scripts/gated_dev/hygiene/`), although so
  far only tests use them: the planned feedback step is to check outgoing text
  with them.
- **Copies, not an import across plugins.** Each plugin's tests run on their
  own, so `destructive-guard` holds a copy of the rule classes and test helpers
  in its testkit, and `tests/test_hygiene_copies.py` keeps the two equal.
- **Exemptions per file and text, not markers.** A comment on a line suppresses
  nothing; an exemption is an entry of the list, with a reason, and holds in its
  file only.

### Notes for the plugin (December 2026)

A retrospective may change guidance and propose config values, not the part the
plugin ships. What only a change of that part can solve ended in `## Not
changed` or nowhere. The report now has a section `## Notes for the plugin`.
Decisions:

- **A fixed format that `guidance.py check --retro` checks,** because a later
  step is to read the notes.
- **The ticket keys stand in the `Evidence:` line,** so the text of a note can
  leave the project without them.
- **Neutral wording is a rule of the agent, not a check:** `PluginNotes` reads
  the form only.
- **A line the format does not know is a problem,** so a note that passes the
  check holds nothing beside its parts.
- **Earlier reports are not checked again;** the check reads the report of the
  run.
- **Nothing is sent:** this change only records the notes.

### Requirements pass (December 2026)

A flow runs for hours or days, and each ticket run asks its own questions when
its spec or plan stage reaches them, so the developer is interrupted again and
again. With `flow.preflight.mode: "full"` the open tickets are read before the
first launch, and what was found is asked in one sitting. Decisions:

- **The CLI decides, the agent reads.** Which tickets are read, the hash of
  their text, the scope check, the check of a result and its acceptance are code
  (`scripts/gated_dev/requirements/`). The `ticket-preflight` agent reads the
  repository and one input file and writes one result file; it has no shell, no
  MCP tool and no subagent. The driver starts the agents and asks.
- **Ticket text goes to the agent in a file,** not in its prompt. An issue by an
  untrusted author is not listed, so its text reaches no agent.
- **A result is untrusted until `collect` accepted it.** `collect` stamps it and
  removes the input file; a result without the stamps, or with its input file
  still there, is no result, so stamps an agent wrote itself do not count.
- **A scope failure refuses the whole batch:** its agents run at the same time,
  so the culprit is unknown. A changed file of the pass is deleted, because the
  new fingerprint would accept it, and a ticket of a later batch whose input file
  changed is refused too, so a rewritten input leads to no accepted result. An
  agent can also write to the fingerprint and the flow state, so a scope check
  that cannot run counts as failed: `collect` deletes every file of the pass and
  asks for a check of the checkout and the git hooks.
- **Answers are matched by the question's text** (human work by its set of
  `what`), so a new reading of the same ticket text asks about what is new or
  reworded.
- **Effects are per flow.** Human work and dependencies are answered for each
  flow, because their effect is in that flow's state.
- **A failed reading is not repeated before each launch,** only at the next
  start, so that a ticket that fails does not start an agent before every launch.
- **Passing the answers to the ticket runs** came later:
  [Preflight answers in the ticket runs](#preflight-answers-in-the-ticket-runs-december-2026).

### Preflight answers in the ticket runs (December 2026)

The requirements pass asked the developer ahead of the runs, and the spec and
plan stages of a run could still ask the same again. A new run of `/ticket` now
takes the answers to questions over as binding decisions, and `run.json` counts
them, so that the retrospective can show whether there are fewer stops.
Decisions:

- **A script matches and builds the entries** (`scripts/preflight_seed.py`), not
  the judgement of the session: the comparison of the texts and the entries are
  code, and the script only reads.
- **A script of its own,** not a `flow.py` command: every `flow.py` command
  needs `--parent` and belongs to the flow driver, and a `/ticket` started by
  hand has no flow.
- **The hash is over the source text** the pass read (the `ticket.md` of a file
  ticket, the title and body of a GitHub issue, the summary and description of a
  Jira issue), not over the generated `ticket.md` of a tracker run.
- **The answers are taken over before the first `state.json`** is written, so
  that a run interrupted after that write already has them.
- **`provisional` is stored with the answer,** because whether a dependency was
  done is a fact of that moment.
- **Reopened and open questions have fixed markers** (`preflight reopened:`,
  `preflight question <id>:`), so the orchestrator acts on a marker and does not
  judge what a question is.
- **A seeded entry is not a stop:** `decisions` of `run.json` keeps its meaning,
  and the new key `preflight` counts the seeded, provisional and reopened
  answers. The record version stays 2, as when `design` was added.
- **A preflight answer approves nothing:** not a plan, not a design concept and
  not a gated call.

### Plugin feedback issues (December 2026)

The notes of a retrospective about the plugin stayed in each project's report,
so a pattern that several projects saw reached nobody. `/ticket-retro` can now
send a note to the plugin's repository as an issue or a comment; config key
`pluginFeedback`, off by default. Decisions:

- **A script of its own** (`scripts/feedback.py`), not a part of the agent or of
  `maint.py`: the step reads only the note texts, never the corpus, and its
  calls to GitHub are in one class.
- **A digest instead of a stored draft:** `send` builds the text again from the
  report and fresh answers of `gh` and posts only when the digest is that of the
  offer, so there is no file of drafts to go stale.
- **The exact title instead of the label** finds an existing issue, because an
  account without push access cannot set a label.
- **The plugin's own words count only as a path:** a top-level directory named
  `docs` or `tests` would otherwise block many notes.
- **REST instead of `gh issue create`:** the REST call drops a label the account
  cannot set instead of failing.
- **Records in the committed log** (`pluginFeedback` in
  `<workflowDir>/maint/log.json`), so other clones see what was sent; open
  maintenance branches count too.
- **A person answers for each note:** no config key, flag or auto-approval does,
  and a run without a person sends nothing.
