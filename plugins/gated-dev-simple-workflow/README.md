# gated-dev-simple-workflow

`/ticket <KEY>` runs one ticket through **spec → (design) → plan → dev → review → PR**,
one subagent per stage, in its own git worktree. The pipeline is file-based:
by default the ticket is a Markdown file (`docs/tickets/<KEY>/ticket.md`), and
every stage reads and writes files next to it. A project can **switch to Jira
or GitHub issues** instead (see [Jira](#jira) and
[GitHub issues](#github-issues)); the stages still work on files.

What ships:

| Part | What it does |
| --- | --- |
| `/ticket` skill | The orchestrator. Runs in your main session, never writes product code (except to resolve a merge conflict when you [opt in](#auto-merge-no-pr)), drives the stage agents and talks to you at stop points. |
| Stage agents | `ticket-spec`, `ticket-designer` (optional), `ticket-planner`, three dev tiers (`ticket-dev-godzilla`, `ticket-dev-workhorse`, `ticket-dev-pawn`) and `ticket-reviewer`: one subagent per stage, each writing one file (dev: commits and `dev-report.md`). A further agent, `ticket-retrospective`, belongs to the retrospective, not to a ticket. |
| `/claude-md-review` skill, `claude-md-steward` agent | Reviews the project's CLAUDE.md once a week in a maintenance session of its own: corrects it only with evidence, never touches protected sections, and delivers a PR (or, opt-in, a merge commit). Triggered by `/ticket` and `/ticket-flow`. See [CLAUDE.md review](#claude-md-review). |
| `/ticket-flow` skill | Works through the ticket files of `ticketsDir` (or, with Jira, the subtasks of one parent; with GitHub, the sub-issues of an issue, a milestone or a label) by launching a `/ticket` session for each. |
| `/ticket-init` skill, `ticket-bootstrap` agent | The cold-start bootstrap, once per project: seeds the stage-agent guidance and proposes config values from what the repository already holds, delivered as a PR. See [Bootstrap](#bootstrap-ticket-init). |
| Launcher (`scripts/launch.py`) | Opens one Claude Code session per ticket in a new Orca or iTerm2 tab. |
| Run record (`scripts/run_record.py`) | `write` records the committed `run.json` of a finished run (version 2: stage times, tokens when known, the guidance rules each stage applied); later tools read it through `RunRecord`. `outcome` reads what happened to a merged ticket afterwards, for the retrospective. `telemetry` sends the anonymous numbers of a merged run, off by default (see [Telemetry](#telemetry)). |
| `/ticket-retro` skill | The retrospective: every `retro.every` finished tickets (the first time after `retro.firstAfter`) it reads the run records and stage files of the window, writes a report and adjusts the project guidance, delivered as one merge commit or a PR. See [Retrospective](#retrospective). |
| Maintenance CLI (`scripts/maint.py`) | The base of the maintenance sessions (retrospective, CLAUDE.md review, bootstrap): due check, ticket corpus, committed log and local state of past runs, the check of a CLAUDE.md review, the merged PRs and config proposal of a bootstrap; `launch.py --maint KIND` opens a session in its own worktree. `telemetry` sends the anonymous numbers of a closing session, off by default (see [Telemetry](#telemetry)). See [Maintenance sessions](#maintenance-sessions). |
| PR watcher (`scripts/watch_pr.py`) | Polls the PR in the background and wakes the session on feedback, merge or close. |
| `Notification` hook | Desktop notification when a launched session needs you. |

## How it works

### The pipeline

`/ticket <KEY>` creates (or adopts) a worktree on branch `<KEY>/<slug>`, then
runs one subagent per stage. Each agent reads the files of the stages before
it and ends with `RESULT: OK <file>` or a `NEEDS_DECISION` block; a
`NEEDS_DECISION` stops the run and asks you. The orchestrator records every
answer in `decisions.md` and the stage in `state.json`, so `--resume` can
re-enter any stage.

```mermaid
flowchart TD
    T["ticket.md<br/>(file, pasted text, Jira or GitHub issue)"] --> K["Kickoff: worktree + branch<br/>KEY/slug"]
    K --> S["ticket-spec agent<br/>writes spec.md"]
    S -->|"blocking questions"| Q1(["You answer"])
    Q1 --> S
    S -.->|"UI/UX ticket (optional)"| DS["ticket-designer agent<br/>writes design.md + mockups"]
    DS --> Q4(["You choose a concept (H8)"])
    Q4 -->|"revise"| DS
    Q4 --> P
    S --> P["ticket-planner agent<br/>writes plan.md"]
    P --> A{{"Plan approval<br/>a stop point unless auto-approved"}}
    A -->|"changes requested"| P
    A -->|"approved"| C["Commit ticket, spec, plan, decisions"]
    C --> D["ticket-dev-&lt;tier&gt; agent<br/>Plan-Step commits + dev-report.md"]
    D -->|"verification failed /<br/>blocker"| Q2(["You: Retry, Skip or Abort"])
    Q2 --> D
    D --> R["ticket-reviewer agent<br/>writes review.md"]
    R -->|"CHANGES_REQUIRED<br/>(up to 2 rounds)"| F["ticket-dev-&lt;tier&gt; MODE=fix-review<br/>Review-Fix commits"]
    F --> R
    R -->|"still failing after 2 rounds"| Q3(["You: Accept, One more round,<br/>or Take over"])
    R -->|"PASS"| V["Complete: run plan's verification,<br/>push branch, open PR with gh"]
    V --> W["Watch the PR"]
```

The design stage is optional. A ticket that changes what a user sees or does
(screens, components, on-screen text, user flow) can get it between spec and
plan: `ticket-designer` writes two or three UI/UX concepts to `design.md` (and,
with `design.mockups`, one static HTML sketch per concept under `design/`), and
you choose one at **H8**, or type what to change and it runs again. The
planner, the dev agents and the reviewer then work against the chosen concept.
Whether a ticket gets a design is decided by front matter `design:`, the
`design` config, the spec's `## Design` section (heavy) or the session's
judgement at kickoff (medium, light), and the planner can still ask for one
after the plan; see [Configuration](#configuration).

Stop points (where the run waits for you): blocking spec questions, the
**design choice** (H8, only when a design runs; `design.autoApprove` skips it),
**plan approval** (unless you turn on [auto-approval](#plan-auto-approval)), decisions an agent escalates (for example anything in
`riskPaths` or the escalation list), verification failures and other
blockers, the review-loop limit, and agent failures. A prompt or denial from
an approval gate such as `destructive-guard` is treated the same way: as a
checkpoint, never something to work around.

The stages move through these states in `state.json`:

```mermaid
stateDiagram-v2
    [*] --> spec
    [*] --> design: medium or light, design needed
    spec --> design: design needed
    design --> awaiting_design_choice
    awaiting_design_choice --> design: revise
    awaiting_design_choice --> plan: concept chosen
    plan --> design: design needed (once)
    spec --> plan
    plan --> awaiting_plan_approval
    awaiting_plan_approval --> plan: changes requested
    awaiting_plan_approval --> dev: approved
    dev --> review
    review --> dev: CHANGES_REQUIRED
    review --> complete: PASS or accepted
    complete --> done: PR open
    done --> addressing_review: new PR feedback
    addressing_review --> done: replies posted
    done --> merged: PR merged
    merged --> [*]
    spec --> aborted
    design --> aborted
    awaiting_design_choice --> aborted
    plan --> aborted
    dev --> aborted
    review --> aborted
    awaiting_plan_approval --> aborted
    aborted --> [*]
```

### After the PR opens

The session starts `scripts/watch_pr.py` in the background. It polls the PR
with `gh` once a minute and exits on the first event, which wakes the
session.

```mermaid
sequenceDiagram
    participant O as /ticket session
    participant W as watch_pr.py
    participant GH as GitHub PR
    participant Dev as ticket-dev-<tier>
    participant Rev as ticket-reviewer
    O->>W: start in background
    loop every minute
        W->>GH: gh: comments, reviews, state
    end
    alt new human feedback
        W-->>O: feedback
        O->>O: classify items in pr-feedback-n.md<br/>(change / question / decline)
        O->>Dev: MODE=fix-pr
        Dev-->>O: PR-Fix commits
        O->>Rev: review the fixes
        O->>GH: push, reply to every item (gated-dev marker)
        O->>W: watch again
    else merged
        W-->>O: merged
        O->>O: notify, remove clean worktree (branch kept)
    else closed
        W-->>O: closed, watch stops
    end
```

### With a tracker

When `tracker` is set in `.claude/gated-dev-simple-workflow/config.json`, the orchestrator (never the
stage agents) fetches the issue into `ticket.md` at kickoff and moves it forward
at fixed events: with `jira` through the session's own Jira tools, with `github`
through `gh`. The diagram shows the Jira statuses.

```mermaid
flowchart LR
    TD["To Do"] -->|"kickoff<br/>assign to you"| IP["In Progress"]
    IP -->|"PR opened"| IR["In Review"]
    IR -->|"PR merged"| DN["Done"]
```

Each stage transition also posts a short `Pipeline:` comment. Statuses only
move forward, and a failed tracker call after kickoff is a warning, not a stop.
With GitHub the steps set the issue's native status (In progress, In review,
Done), and the merge also closes the issue; see [GitHub issues](#github-issues).

### Running many tickets: `/ticket-flow`

`/ticket-flow [PARENT]` is a driver session for a set of tickets. By default
they are the ticket files of `ticketsDir`; with a Jira tracker they are the
subtasks of one Jira parent; with a GitHub tracker the sub-issues of an issue, a
milestone or a label. It reads tickets and launches sessions; all writes stay in
the launched `/ticket` sessions. The diagram shows the Jira flow; a file or
GitHub flow lists its candidates with `flow.py candidates` instead.

```mermaid
flowchart TD
    S["/ticket-flow PARENT"] --> L["List candidates<br/>flow.jql, ranked"]
    L --> F["Hard filter: To Do, not in flow state,<br/>no open 'is blocked by' link"]
    F --> J["Judge with flow.pickRules<br/>and the description"]
    J --> Q{"Free slot and<br/>a ready ticket?"}
    Q -->|"yes"| LA["launch.py: new /ticket KEY session<br/>in Orca or iTerm2"]
    LA --> Q
    Q -->|"no slot / nothing ready"| WT["flow.py wait<br/>(background)"]
    WT -->|"slot freed, lost watch,<br/>stale run"| L
    Q -->|"nothing left"| E["Done"]
```

A run holds a slot from launch until its PR is open (plan approval included);
`flow.max` sets the number of slots. Flow state lives in the git common dir,
so every worktree sees the same picture.

## Usage

```text
/ticket PROJ-1                       # ticket.md must exist, or paste a description:
/ticket add-csv-export Users want to export reports as CSV ...
/ticket PROJ-1 --status
/ticket PROJ-1 --resume
/ticket PROJ-1 --address-review      # address new PR feedback now
/ticket PROJ-1 --mode light          # fix the mode instead of letting the session decide
/ticket PROJ-1 --auto-approve        # approve the plan without asking (see below)
/ticket PROJ-1 --auto-merge          # no PR: merge into the base branch after review (see below)
```

Before a new run starts you are asked about unanswered
[config proposals](#retrospective) of the retrospective, if there are any.
The run stops for you only at fixed points: blocking spec questions, the
**design choice** (only when a design runs), **plan approval** (unless auto-approved), important decisions an agent escalates,
verification failures, review-loop limits and agent failures. After the plan
is approved it commits, pushes the ticket branch and opens a PR with `gh`
(or, with [auto-merge](#auto-merge-no-pr), merges into the base branch).

### Plan auto-approval

Off by default. Turn it on for every run with `"autoApprovePlan": true` in
`.claude/gated-dev-simple-workflow/config.json`, or for one run with
`/ticket PROJ-1 --auto-approve` (also with `--resume`; the launcher passes it
on with `launch.py --auto-approve`). The run then goes
from the plan straight to dev without asking you, and prints the plan
summary it would have shown. It still asks at plan approval when:

- the plan's `## Gated operations` table lists a call;
- the planner gave no valid `## Mode` line;
- you already asked for changes to the plan in this run.

Only plan approval is skipped: escalated decisions, gate prompts,
verification failures, the review-loop limit and agent failures still stop
the run. The approval is recorded in `decisions.md` (committed with the plan)
and the PR summary says `Plan: auto-approved`. `/ticket-flow` sessions read
the same config, so a parent can run without plan stops.

### Auto-merge (no PR)

Off by default: a run opens a PR and watches it. Turn auto-merge on for every
run with `"autoMerge": true` in `.claude/gated-dev-simple-workflow/config.json`,
or for one run with `/ticket PROJ-1 --auto-merge` (also with `--resume` while
no PR exists; the launcher passes it on with `launch.py --auto-merge`). Plan
approval shows `Delivery: merge into <base> after review, no PR`.

After the review passes (or you accept open findings at the review-loop
limit) and the plan's verification passes, the run:

1. merges the ticket branch into `origin/<base>` (the branch the worktree was
   created from) with one `--no-ff` merge commit carrying the trailer
   `Ticket-Merge: <KEY>`, on a detached HEAD in the worktree;
2. re-runs the verification on the merge commit when the base moved since
   the branch was created;
3. pushes the merge commit to `<base>` with a plain push (never forced) and
   fast-forwards the local `<base>` when that is safe;
4. closes as after a PR merge: the tracker issue to Done (a GitHub issue is
   also closed), a notification, the worktree removed, the branch kept.

A light run is raised to medium so a review always runs first (R5). A merge
conflict, a failing verification of the merge or a rejected push (a
protected branch, a gate denial) asks **Open a PR instead** · **Take over
manually** (or **Retry**) · **Abort**; nothing is forced for you.

With `"autoResolveConflicts": true` in the config (off by default, no flag) the
run resolves a merge conflict itself, keeping the intent of both sides (two
rows added at the same spot are both kept). It always re-runs the verification
before the push and names the resolved paths in the merge commit and the final
report. It still asks when the two sides contradict each other or the
resolution needs a decision that is yours. For a run already stopped on a
conflict, turn the key on and run `/ticket PROJ-1 --resume`.

With `destructive-guard`, the push to the base branch may ask as usual.

### After the PR is open

The session keeps watching the PR (`scripts/watch_pr.py` in the background,
one `gh` poll a minute):

- **New review feedback** from a person (bots and the pipeline's own replies
  are ignored) starts a follow-up round: each item is classified as change,
  question or decline in `pr-feedback-<n>.md` (you confirm every decline and
  decide anything ambiguous or out of scope), the dev agent fixes the changes
  (`PR-Fix: <comment id>` commits), the reviewer checks them, the branch is
  pushed and every item gets a reply marked `<!-- gated-dev -->`. Threads stay
  unresolved and no review is re-requested; that is up to you.
- **Merged**: you get a notification and the worktree is removed when it is
  clean and at the merged commit. The branch is kept.
- **Closed** without a merge: the watch stops; nothing else changes.

Closing the session stops the watch; `/ticket <KEY> --resume` (or the
launcher) restarts it, and catches up on a merge that happened meanwhile.

Worktrees go to `.claude/worktrees/<key>-<slug>` on branch `<KEY>/<slug>`.
In Orca they are created with `orca worktree create`; in iTerm2 and other
terminals with `git worktree add`. A session that already runs in a linked
worktree adopts it.

## Running a whole parent

`/ticket-flow` works through a set of tickets without you choosing each next
ticket.

**File flow (default, no tracker).** The tickets are the
`<ticketsDir>/<KEY>/ticket.md` files of the main checkout. The optional front
matter orders and links them:

```markdown
---
parent: export        # the flow that takes it (/ticket-flow export)
rank: 2               # lowest first; unranked tickets come last, then by key
blockedBy: [EXP-1]    # picked only once these are done
status: done          # never picked (also counts as done for blockedBy)
---

# Export reports as CSV
```

```text
/ticket-flow                                # every ticket of ticketsDir (the flow "all")
/ticket-flow export                         # the tickets with parent: export
/ticket-flow --max 1 --dry-run              # show the pick, launch nothing
```

A ticket is not picked when it says `status: done`, is already in the flow
state, has a run or a `<KEY>/*` branch from an earlier run, or has a
`blockedBy` ticket that is not done (merged by this flow, `status: done`, or a
`Ticket-Merge:` commit on `origin`). `flow.py candidates --parent all` prints
the list in pick order with the reason for each ticket that is not ready.

**Jira flow.** With a Jira [tracker](#jira) in
`.claude/gated-dev-simple-workflow/config.json`, `PARENT` is a Jira issue (an
epic, or a story with subtasks) and the flow takes its subtasks:

```text
/ticket-flow PROJ-100                       # pick, launch, wait, repeat until nothing is left
/ticket-flow PROJ-100 --once                # one pass: fill the free slots, then stop
/ticket-flow PROJ-100 --max 2               # up to two runs at once (overrides flow.max)
/ticket-flow PROJ-100 --dry-run             # show the pick and the launch plan, launch nothing
/ticket-flow PROJ-100 --status              # launched, skipped and merged tickets, free slots
/ticket-flow PROJ-100 --skip PROJ-104 needs a vendor contract
/ticket-flow PROJ-100 --retry PROJ-104      # make a skipped or aborted ticket pickable again
```

- **Pick (Jira).** Candidates come from `flow.jql` (default
  `parent = {parent} ORDER BY Rank ASC`, the base priority). A ticket is
  dropped when it is not in a To Do status, is already in the flow state, has
  a run you started by hand (listed, never picked) or has an `is blocked by`
  link to an issue that is not Done. A ticket whose PR the flow saw merged
  counts as Done. Then `flow.pickRules` and the description decide: a ticket
  that needs a person (a meeting, a purchase) or names an unfinished
  dependency is not picked.
- **Launch.** Each pick opens its own `/ticket <KEY>` session through the
  launcher, in the same tabs as [Launching several tickets](#launching-several-tickets).
  The launched session does its own assignment, status changes and comments.
  `/ticket-flow` reads the tracker and launches; it never writes to an issue.
- **Slots.** A run holds a slot from its launch until its PR is open or the
  run ends. A run waiting for plan approval or for the design choice holds a
  slot too. `flow.max`
  (default 1) is the number of slots.
- **Wait.** A background `flow.py wait` wakes the session when a slot frees,
  a PR watch is lost, or a run has been idle for `flow.staleHours`. You get a
  notification for a stale run, a failed launch and a ticket left after its
  relaunch cap.
- **Keep the session open.** Closing the session stops the wait. Running
  `/ticket-flow PROJ-100` again continues from the saved state; it does not
  start over.
- **One driver per parent.** Run one driver session for each parent.
- **Settings.** The `flow` key in `.claude/gated-dev-simple-workflow/config.json` (`max`, `jql`,
  `pickRules`, `pollSeconds`, `staleHours`, `lostWatchMinutes`, `remoteControl`):
  see `skills/ticket/references/config.md`.
- **State.** `$(git rev-parse --git-common-dir)/gated-dev/flow/<PARENT>.json`,
  shared by every worktree and never committed (a GitHub milestone or label
  flow: `<kind>-<slug>-<hash>.json`). Each run's own `state.json` stays in its
  worktree; the flow only reads it.

Known limits:

- The lock is held for each state write, not for a whole driver session, so
  it does not stop a second driver for the same parent from picking the same
  ticket.
- A "nothing ready" pick is reported in chat with its reason, but the flow
  state does not record it. Only launch reasons are recorded.
- A lost PR watch (its session was closed while the PR was open) is reopened
  with `launch.py --resume`, which resumes the run and restarts the watch, and
  refuses a ticket whose run is gone instead of starting it again. After 3
  relaunches the ticket is left to you.
- Not decided yet: whether an open PR should hold a slot (today it frees
  one), whether the driver moves the parent issue, and the relaunch cap of 3
  (a constant, not a setting).

**GitHub flow.** With a [GitHub tracker](#github-issues), `PARENT` names a set
of issues of the repository of `origin`:

```text
/ticket-flow GH-12                          # the sub-issues of issue 12, in their order
/ticket-flow milestone:Version 2 --once     # the issues of a milestone, by number
/ticket-flow label:good first issue         # the issues with a label, by number
```

The other flags, slots, waiting, settings and state are as above; `flow.jql` is
Jira only and an error here. `flow.py candidates` lists the set with the reason
for each issue that is not ready: closed, already in the flow state, a run or a
`<KEY>/*` branch from an earlier run, a status outside `startFrom`, assigned to
someone else, or an open native "blocked by" relation.

The flow picks only issues opened by a repository owner, member or collaborator,
with or without `autoApprovePlan`. Anyone can open an issue on a public
repository, and its title and body become the ticket the agents follow. Other
issues are listed with that reason but without their title, `flow.py launch`
checks the author again, and `/ticket GH-<n>` started by hand still runs them.

## Modes

Not every ticket needs every stage. A run has a **mode**, decided once at
kickoff, that sets which stages run:

| Mode | Stages | Session model (default) | Meant for |
| --- | --- | --- | --- |
| `heavy` | spec → plan → dev → review | `opus` | Unclear or cross-cutting tickets; schema, auth, security, infra, new dependencies |
| `medium` | plan → dev → review | `sonnet` | Clear tickets of normal size |
| `light` | plan → dev | `sonnet` | Small, well-specified changes in one area |

Kickoff and complete (push, PR, PR watch, merge cleanup) run in every mode,
and the **plan approval is a stop in every mode**, light included.

- **Choosing.** `--mode heavy|medium|light` wins; then the config key `mode`
  (anything but `auto`); otherwise the `/ticket` session decides from the
  ticket (escalation list, `riskPaths`, open questions, number of areas,
  size) and takes the heavier mode when unsure. `modeRules` adds your own
  plain-language rules. The session never asks you which mode; you can
  redirect it at plan approval.
- **Raising.** A mode is only ever raised, never lowered: the planner can ask
  for a heavier one, you can ask at plan approval ("use heavy"), and a light
  run whose diff touches `riskPaths` gets a review. Gated operations in the
  plan alone do not raise a light run.
- **`--mode`** works on `/ticket`, on the launcher (`launch.py --mode light
  PROJ-1`, which also starts the session on that mode's model) and on
  `flow.py launch`. `/ticket-flow` decides each subtask's mode itself and
  always launches with `--mode`.
- **Session model.** `modes.<mode>.session` is the model the launcher starts
  the session on. `haiku` is not allowed: the session is the orchestrator and
  needs sonnet or opus. A session you started by hand on a weaker model than
  the mode wants asks you to restart or continue.

The optional design stage (above) adds no mode. A light run that needs a design
is raised to medium (R6), so the review runs after it.

Config keys `mode`, `modes` and `modeRules` are in
[Configuration](#configuration). The rules in full, the records in
`state.json` and the session-model question:
[`skills/ticket/references/modes.md`](skills/ticket/references/modes.md).

## Ticket files and run state

Write `docs/tickets/<KEY>/ticket.md` (the first `# ` heading is the title; it
names the branch and the PR; optional front matter `base:` picks the base
branch), or paste a description after the key and `/ticket` writes the file.
Commit it on the base branch or leave it untracked: kickoff copies it into the
ticket worktree. Every stage works on files next to it:

| File | Written by | Committed |
| --- | --- | --- |
| `ticket.md` | you / kickoff | at plan approval |
| `spec.md` | spec agent | at plan approval |
| `design.md`, `design/` | designer (optional design stage; the orchestrator appends `Chosen: <letter>`) | at plan approval |
| `plan.md` | planner | at plan approval |
| `decisions.md` | orchestrator (your answers at stop points) | at plan approval, then on every append |
| `dev-report.md` | dev agent | by the dev agent |
| `review.md` | reviewer | after each review round |
| `pr-feedback-<n>.md` | orchestrator (PR follow-up round `n`) | at the start of the round |
| `run.json` | orchestrator (run record) | in the complete stage and after each PR feedback round |
| `state.json` | orchestrator | never (ignored through `.git/info/exclude`) |

`run.json` is the small, committed record of a finished run: mode and how it
changed, dev tiers, review rounds with their finding counts and verdicts,
decision counts per stage, skipped checks, PR feedback rounds and the guidance
version. Since 1.8.0 it also holds `stages` (every stage agent run: stage,
round, start and finish time, model, dev tier, and the input and output token
counts when the session reported them, else `null`) and `guidance.applied`
(per role, the rule ids the stage agents named under `## Guidance applied`).
It holds no absolute path, host or user name and no decision texts.
The orchestrator writes it with `scripts/run_record.py` before the push; a
re-run that changes nothing makes no commit. A record written before 1.8.0
(version 1) still reads, as `stages: []` and `guidance.applied: {}`. What
happens to the ticket after the merge is never written to it:
`scripts/run_record.py outcome --key KEY [--days N] [--cwd DIR]` reads it from
the base branch (see [Retrospective](#retrospective)).

`state.json` records the stage, which `--status` prints and `--resume`
re-enters from its start: `spec` → `design` → `awaiting_design_choice` → `plan` → `awaiting_plan_approval` → `dev`
→ `review` → `complete` → `done` ⇄ `addressing_review` → `merged` (or
`aborted`). It also holds the branch, worktree, base, review round,
decisions, warnings, the PR URL (or, after an auto-merge, `merge`: the merge commit), the time of the last PR feedback handled
(`lastAddressedCommentAt`) and the watcher's heartbeat (`watch`).

## Configuration

Optional, per clone, in `.claude/gated-dev-simple-workflow/config.json` of the
main checkout. The file is local and git-ignored: the first run of
`/ticket`, the launcher or `/ticket-flow` adds
`/.claude/gated-dev-simple-workflow/` to `.git/info/exclude` and creates the
file, moving an old `.claude/gated-dev.json` there or copying the template
[`templates/config.json`](templates/config.json), which lists every key with
its default (commit the deletion of the old file afterwards). After a plugin
update that adds an option, the next such run adds the new key with its
default to the existing file and says so; values you set are never changed. A key set to
`null` means the default. Sessions in worktrees, the launcher and
`/ticket-flow` all read the main checkout's copy. Every key is optional; an
invalid file or an unknown key stops the run with a message. Example:

```json
{
  "ticketsDir": "docs/tickets",
  "workflowDir": "docs/workflow",
  "keyPattern": "^[A-Z]+-\\d+$",
  "baseBranch": "develop",
  "setupCommand": "npm ci",
  "formatCommand": "prettier --write",
  "riskPaths": ["**/migrations/**", "src/auth/**"],
  "escalationExtra": ["any change to the public API of packages/sdk"],
  "devTier": "auto",
  "models": { "plan": "opus", "reviewRisk": "opus", "devWorkhorse": "sonnet" }
}
```

`autoApprovePlan` (`false` by default) approves the plan without asking; see
[Plan auto-approval](#plan-auto-approval). `autoMerge` (`false` by default)
merges into the base branch after review instead of opening a PR; see
[Auto-merge](#auto-merge-no-pr). `autoResolveConflicts` (`false` by default)
lets that merge resolve conflicts without asking.

`tracker` (unset by default) takes the tickets from [Jira](#jira) or
[GitHub issues](#github-issues) instead of hand-written files.

The optional design stage has one key, `design`, and a model, `models.design`
(`opus` by default). `design` is an object with `when` (`auto` by default, or
`always` or `never`), `paths` (globs; a plan that touches one gets a design
before it is approved), `rules` (extra plain-language rules for the kickoff
judgement), `systemDocs` (repo-relative paths of your design docs, which the
designer reads), `mockups` (`true` by default: one static HTML sketch per
concept) and `autoApprove` (`false` by default: the recommended concept is
chosen without asking at H8; it answers no other stop point and is independent
of `autoApprovePlan`). A front matter line `design: true` or `design: false` in
`ticket.md` decides for that ticket. Details and the rule order:
`skills/ticket/references/config.md`.

Modes (see [Modes](#modes)) use three more keys: `mode` (`auto` by default, or
a fixed mode), `modes` (`{"light": {"session": "sonnet"}}`, session model per
mode; `opus`, `sonnet` or a `claude-...` id, never `haiku`) and `modeRules`
(a list of extra rules for the mode decision).

`workflowDir` (`docs/workflow` by default) is the committed directory that holds
the [project guidance](#project-guidance) for the stage agents. It must be a
relative path inside the repo, not inside `.claude/gated-dev-simple-workflow/`,
and it and `ticketsDir` must not contain each other or be equal.

The maintenance sessions use `retro`
(`{"enabled": true, "every": 10, "firstAfter": 3, "autoApply": true, "outcomeDays": 14}`),
`claudeMd` (`{"enabled": true, "everyDays": 7, "delivery": "pr", "files": null}`),
`bootstrap` (`{"prs": 30}`, the number of merged pull requests `/ticket-init`
reads), `models.retro` (`opus`), `models.claudeMd` (`sonnet`) and
`models.bootstrap` (`opus`; `haiku` is refused for all three); see
[Maintenance sessions](#maintenance-sessions). An existing config gets these
keys, sub-keys included, with their defaults.

`telemetry` (`{"enabled": false, "endpoint": null, "key": null}`) sends
anonymous numbers about finished runs and maintenance sessions to a collector
you configure; it is off by default, and an existing config gets it with those
defaults. See [Telemetry](#telemetry).

The [retrospective](#retrospective) may propose changes to seven of these keys.
Nothing changes in your file until you accept a proposal, when `/ticket` or
`/ticket-flow` asks or with `launch.py --apply-proposals`.

Regex backslashes are doubled in JSON (`\\d`, not `\d`). Every key, its
default and the ticket file format: `skills/ticket/references/config.md`.

`devTier` picks the developer tier: `auto` (default; the planner advises, the
orchestrator decides at plan approval) or a fixed `godzilla`, `workhorse` or
`pawn`. The dev model per tier is `models.devGodzilla` (default `opus`),
`models.devWorkhorse` (`sonnet`) and `models.devPawn` (`haiku`). `models.dev`
is gone: it stops the run with "`models.dev` was replaced by
`models.devWorkhorse` (and `devGodzilla`, `devPawn`)".

### Project rules

`"orchestratorRules": ".claude/gated-dev-rules.md"` points to a Markdown file
with extra steps the orchestrator runs at fixed events: `intake` (no
`ticket.md` yet: the rules may write it), `started`, `resumed`, `spec-done`,
`plan-approved`, `dev-done`, `review-done`, `pr-body`, `pr-opened`,
`pr-feedback-addressed`, `merged`, `aborted`. One `## <event>` section per
event:

```markdown
Team notifications go through the chat tool; use its MCP tools.

## plan-approved
Add a line for this ticket to CHANGELOG.md under "Unreleased".

## pr-opened
Post the PR link to the team channel with `mcp__chat__send_message`.

## merged
Post "<KEY> merged" to the team channel with `mcp__chat__send_message`.
```

Steps only add to the pipeline: they cannot skip a stop point, change what
the stage agents get, or widen what the approved plan allows. A failing step
is recorded as a warning and the run goes on (except at `intake`). With a
tracker ([Jira](#jira) or [GitHub](#github-issues)), the rules run after the tracker step at each event and may
not define `intake`. Details: `skills/ticket/SKILL.md` section 0a.

### Project guidance

Every stage agent has a fixed part (its agent file in this plugin) and, on
top of it, optional guidance of your project: a short committed file per
role in `<workflowDir>/guidance/` (`workflowDir`: see
[Configuration](#configuration)), with rules such as "run `make lint` before
each commit". The five files are `spec.md`, `design.md`, `plan.md`, `dev.md`
(all three dev tiers; `dev.md` may add `## godzilla`, `## workhorse` and
`## pawn` sections) and `review.md`. A missing or empty file means no guidance for that
role.

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/guidance.py init     # create the missing files with the title and a format hint
bash <plugin>/scripts/run.sh <plugin>/scripts/guidance.py check    # one JSON line per format problem, exit 1 if any
```

Both take `--cwd DIR` (any directory inside a checkout, default the current
one). At kickoff `/ticket` runs `check` in the ticket worktree. A broken file
is never a stop: each problem becomes a warning (shown by `--status` and
listed in the PR under `## Skipped checks`) and the agent of that role runs
without the file. A valid file is passed to its agent as `PROJECT_GUIDANCE=`.
The fixed part, the ticket, the approved plan and the recorded decisions win
over a rule; a rule that would skip a check, answer a stop point, get around
an approval gate, change the agent's final line or widen its scope is ignored
and named under `## Guidance not applied`; every stage file also ends with
`## Guidance applied`, the ids of the rules that changed what the agent did (or
`None`), which the run record collects. Stage agents never write guidance:
in a read-only stage any changed path under `workflowDir` fails the scope
check; in the branch, a changed path in its `guidance/`, `maint/`, `retro/`,
`claude-md/` or `bootstrap/` directory, or a change to its
`config-proposals.json`, is a critical review finding; any other file there,
such as a report the ticket asks for, is reviewed normally. Only two maintenance
sessions write guidance, each on its own branch: the
[bootstrap](#bootstrap-ticket-init), once, and the
[retrospective](#retrospective). Format, limits and the orchestrator side:
[`skills/ticket/references/guidance.md`](skills/ticket/references/guidance.md).

## Jira

Off by default. Without a `jira` tracker nothing in this section applies and no
Jira call is ever made.

**Requirement:** a Jira MCP server or connector in the Claude Code session,
with rights to read issues, list and apply transitions, comment and assign
(and to read the current user). No API tokens and no client of its own.
Without these tools, kickoff stops before creating anything.

Minimal config in `.claude/gated-dev-simple-workflow/config.json`:

```json
{ "tracker": { "type": "jira", "site": "acme.example.net" } }
```

`/ticket PROJ-1` then fetches the issue (summary, description, type, status,
parent, links, the last human comments) and writes it to `ticket.md`. The key
pattern defaults to `^[A-Z][A-Z0-9]*-\d+$`.

| When | Status moves | Only if the status is |
| --- | --- | --- |
| Kickoff | To Do to In Progress | in `startFrom` (default: any To Do category status) |
| PR opened or reused | In Progress to In Review | In Progress (or a `startFrom` status) |
| PR merged | to Done | not already Done |

The pipeline never moves an issue backwards and makes no other status change
(no change on abort, restart, PR feedback rounds or resume).

What lands in Jira: the issue is assigned to you at kickoff (`"assign": false`
turns that off), and a short `Pipeline:` comment (Done / Next / Blockers) is
posted at each stage transition, with the PR link when it opens. Set
`"comments": false` to post none; status changes happen either way.

Customise in the `tracker` object:

- `statuses`: target names, `{"inProgress": "In Progress", "inReview": "In
  Review", "done": "Done"}` by default. `"inReview": null` skips that step for
  workflows without In Review.
- `startFrom`: statuses kickoff may move to In Progress.
- `site`: needed only when the tools reach several Jira sites.
- `baseFromParent`: a branch glob such as `feature/{parent}/*`. If the issue
  has a parent and exactly one matching branch exists on `origin`, it becomes
  the base; none means the normal base rules; several ask you.

A failed Jira call after kickoff is a warning, not a stop: `/ticket KEY
--status` lists it and the run goes on. Kickoff stops only when the issue
cannot be read or the session has no Jira tools.

The stage agents never touch Jira and read only `ticket.md`, which is
generated from the issue and committed with the spec and plan. Every key and
the file format: `skills/ticket/references/config.md`; behaviour:
`skills/ticket/references/jira.md`.

## GitHub issues

Off by default. With a `github` tracker the ticket is an issue of the GitHub
repository of `origin`, with the key `GH-<n>`.

**Requirement:** `gh`, installed, authenticated (`gh auth login`) for the host
of `origin` and able to read that repository. No GitHub MCP server or
connector, and no API tokens of its own. Without it, kickoff stops before
creating anything.

Minimal config in `.claude/gated-dev-simple-workflow/config.json`:

```json
{ "tracker": { "type": "github" } }
```

```text
/ticket GH-12        # also /ticket 12, /ticket #12 or the URL of the issue
```

The run fetches the issue (title, body, type, labels, status, parent, "blocked
by" issues, recent comments) into `ticket.md`. Relations are GitHub's sub-issues
and issue dependencies; task lists and body text are not parsed. Only comments
of repository owners, members and collaborators are copied. The parent and the
blockers are named with their title only when such a person of this repository
opened them, otherwise by key and status. There is no such check on the title
and body of the issue itself: a ticket you start by hand runs an issue by any
author, so read it first. `/ticket-flow` is
[stricter](#running-a-whole-parent).

| When | Status moves | Only if the status is |
| --- | --- | --- |
| Kickoff | to In progress | in `startFrom` (default: category `backlog` or `planned` except `Draft`, or no status) |
| PR opened or reused | to In review | In progress (or a `startFrom` status) |
| PR merged, or auto-merged | to Done, and the issue is closed if still open | not already Done |

What else lands on the issue: it is assigned to you at kickoff, and a short
`Pipeline:` comment is posted at each stage transition, with repo-relative paths
only. The PR body carries `Closes #<n>`, which closes the issue when the PR
targets the default branch; otherwise the pipeline closes it after the merge.

The status is GitHub's **native issue status**, a public preview. GitHub
silently ignores a status it cannot set (an unknown name, a missing permission,
or where statuses are unavailable), so each write is read back, and one that did
not stick is a warning while the run goes on. The pipeline sets no status
labels and does not use GitHub Projects.

Customise in the `tracker` object: `statuses` (target names; `"inReview": null`
skips that step), `startFrom`, `assign`, `comments` and `baseFromParent`
(`{parent}` is the parent issue's `GH-<n>`). There is no `site` key.

A failed `gh` write after kickoff is a warning, not a stop. The stage agents
never call GitHub. Every key and the file format:
`skills/ticket/references/config.md`; behaviour:
`skills/ticket/references/github.md`.

## Launching several tickets

`/gated-dev-simple-workflow:launch` (or the script directly) opens one new
Claude Code session per ticket, each running `/ticket <KEY>`, in a new Orca
or iTerm2 tab:

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --dry-run PROJ-1 PROJ-2   # show what would open
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py PROJ-1 PROJ-2
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --all                     # every ticket.md without a run
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --auto-approve PROJ-1     # /ticket PROJ-1 --auto-approve
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --auto-merge PROJ-1       # /ticket PROJ-1 --auto-merge
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --ensure-config           # only create or complete the config
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --apply-proposals         # answer the config proposals
```

| Case | Where the session starts |
| --- | --- |
| New ticket, Orca, repo registered in Orca | A new Orca worktree on `<KEY>/<slug>` (base: front matter `base:`, `baseBranch`, `origin/HEAD`, `main`), with `ticket.md` and `.claude/settings.local.json` copied in; the session adopts it |
| New ticket, iTerm2 (or a repo Orca does not know) | The main checkout; the session creates its worktree |
| New ticket without `ticket.md`, `orchestratorRules` set | The main checkout; the session's `intake` rules write the ticket, then it creates its worktree |
| New issue key (Jira, or `GH-<n>`) without `ticket.md` (`tracker` set) | The main checkout, titled with the plain key; the session fetches the issue and writes `ticket.md`, then creates its worktree |
| Ticket with a run | Its worktree, with `/ticket <KEY> --resume` (for a finished run, `stage: done`, that restarts the PR watch) |

Sessions are named `<KEY> · <title>` (`<KEY> resume · <title>`) and get
`TICKET_FLOW_KEY`, and start with Remote Control (`claude --remote-control`)
by default: config `remoteControl` (`true`); `--no-remote-control` turns it
off for one call.
`--auto-approve` passes `--auto-approve` to every `/ticket` it starts,
resumes included ([Plan auto-approval](#plan-auto-approval)); `--auto-merge`
likewise passes `--auto-merge` ([Auto-merge](#auto-merge-no-pr)). `--resume`
only resumes: a key without a run is refused instead of starting a new run
(`/ticket-flow` relaunches this way). Outside Orca and iTerm2 only `--dry-run` works.
That is about opening sessions: `--apply-proposals` opens none, works on any
host and takes only `--dry-run`, `--accept ID`, `--decline ID` and `--cwd`
(see [Retrospective](#retrospective)).

### Maintenance sessions

Three kinds of session work on the project as a whole instead of one ticket: a
retrospective over the finished tickets (`retro`, command `/ticket-retro`,
see [Retrospective](#retrospective)), a [review of the project's
CLAUDE.md](#claude-md-review) (`claude-md`, command `/claude-md-review`) and
the [cold-start bootstrap](#bootstrap-ticket-init) (`bootstrap`, command
`/ticket-init`).
All run on `scripts/maint.py` (a deterministic due check, the tickets of a
window, a committed log and a local state of past runs) and the launcher
option:

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/maint.py due                        # one JSON line per kind
bash <plugin>/scripts/run.sh <plugin>/scripts/maint.py corpus --kind retro        # the tickets of the window
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --maint retro --dry-run   # worktree, branch, model, command
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --maint claude-md
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --maint bootstrap --dry-run
```

`--maint KIND` opens a new tab with the kind's command in a new worktree on
`maint/<kind>-<id>` (the next retro number, or the date) created from
`origin/<base>`, with `TICKET_FLOW_KEY=maint-<kind>` and the model of
`models.retro`, `models.claudeMd` or `models.bootstrap`. It is refused while a launch of the kind
is running or its PR is open, and takes no ticket key, `--all`, `--mode`,
`--resume`, `--auto-approve` or `--auto-merge`. Nothing runs by itself: the
due check is called by `/ticket` (after a merge for the retrospective, at
kickoff for the CLAUDE.md review) and `/ticket-flow` (at start, and for the
retrospective when a slot frees), or by a cloud schedule or a CI cron job.
Nothing ever starts a bootstrap: those two only print
`No project guidance yet: run /ticket-init` for a project without guidance.
`due --fetch` runs `git fetch origin <base>` first, so a PR merged on the
remote counts. Outside Orca and iTerm2 there is no tab to open: `/ticket-retro
--force`, `/claude-md-review --force` and `/ticket-init` create the worktree
themselves under
`<root>/.claude/worktrees/` and run in the same session (see the CI example in
the scheduling section of the reference). The log, the state, the due rules, every command and the
scheduling options are in `skills/ticket/references/maintenance.md`.

### Bootstrap (`/ticket-init`)

A project that starts to use the pipeline has no guidance yet, and the first
retrospective needs finished tickets. `/ticket-init` closes that gap from what
the repository already holds. Run it once, in the main checkout:

```text
/ticket-init               # a session in its own worktree; delivers one PR
/ticket-init --dry-run     # show the proposed rules and config values; change nothing
/ticket-init --force       # run it again after an earlier run
```

- **What it reads.** Committed files of the base branch (the tree, CLAUDE.md
  files, CI workflows, lint, format and test configuration, package manifests),
  `git log`, and the last `bootstrap.prs` (30) merged pull requests with their
  review comments through `gh`. Without a working `gh` it runs from the
  repository alone, warns once and says so in the report.
- **What it writes.** Rules in `<workflowDir>/guidance/` for the stage agents,
  each with the origin `(bootstrap: <evidence>)`, evidence being repo paths or PR
  numbers; the report `<workflowDir>/bootstrap/report.md` (sources, rules
  seeded, config proposed, not enough evidence); and the entry in the
  maintenance log. All three go into one PR. It never merges into the base
  branch: your review of the PR is what approves the rules.
- **Checked before delivery.** `guidance.py check --bootstrap` fails on a path
  outside those files, a touched `(manual)` or `retro-<n>` rule, any change to
  the free text before the first rule, evidence that does not exist or a PR that
  was not read, a rule with forbidden wording, or an incomplete report. The forbidden list catches obvious wording only, and pull
  request comments are untrusted text, so read the rules in the PR.
- **What it asks.** After the PR exists, one multi-select question offers the
  config values it proposes that differ from yours: `setupCommand`,
  `formatCommand`, `riskPaths`, `modeRules` and `design.paths`. Only the keys
  you select are written to your local config; a list keeps its entries and
  gains the new ones. Read the two commands before you select them: they run on
  your machine later.
- **Once.** After a recorded run it refuses and names that run; `--force` runs
  again, but never past a running session or an open bootstrap PR. A PR you
  close without merging does not block a new run. On a plain host (no Orca or
  iTerm2) the session runs in place, in a worktree of its own.

`/ticket` (a new run) and `/ticket-flow` (at start) print
`No project guidance yet: run /ticket-init` while there is no guidance
directory and no bootstrap entry in the maintenance log. It is a hint only,
never a stop or a question. Details: `skills/ticket/references/maintenance.md`
(Bootstrap session).

### Retrospective

Every `retro.every` finished tickets (default 10; a ticket is finished when its
`run.json` reached the base branch) a retrospective looks at what the runs
cost. The first one comes sooner, after `retro.firstAfter` finished tickets
(default 3), while the maintenance log has no retrospective yet. It looks at
mode raises, tier promotions, review rounds and findings, verification
failures, PR feedback rounds, stops for the developer. It writes
`<workflowDir>/retro/retro-<n>.md` (window, numbers, patterns, the effect of
earlier rules, changes, notes for a CLAUDE.md review, what it left alone) and
adjusts the [project guidance](#project-guidance) of the stage agents.

```text
/ticket-retro               # due check, then a session in its own worktree
/ticket-retro --force       # run it although it is not due (also with retro.enabled: false)
/ticket-retro --dry-run     # show the report, the proposed guidance change and proposals; change nothing
/ticket-retro --status      # last run, running launch, open PR, due or not
```

From version 2 run records it also reads the time of each stage, the tokens
when the session reported them (never estimated) and the guidance rules each
stage named under `## Guidance applied` (`guidance.applied`). A rule that no
ticket applied in two consecutive windows becomes a removal candidate. For each
ticket of the window the session runs `run_record.py outcome --key KEY`, which
looks at the base branch for `retro.outcomeDays` days (default 14) after the
merge: whether the merge was reverted, how many later fix commits touched the
merged files (an indicator, not proof) and whether CI failed on the merge or a
later commit (`null` without `gh`, with one warning). The result is passed to
the agent and not written to `run.json`.

`/ticket` and `/ticket-flow` start it themselves when it is due, without a
stop and without waiting for it: a failure is one warning line. On a plain host
(no Orca, no iTerm2) there is no tab, so they run it in their own session as
`/ticket-retro --force` instead (and print `Retrospective run in this session:
<branch> (...)`); `/ticket-retro --force` also does this when you start it by
hand there: it creates a worktree on `maint/retro-<id>` under
`<root>/.claude/worktrees/` from `origin/<base>`, never switches your checkout
and records no launch. When nobody can answer a question of the retrospective (a
CI job, a scheduled task), it takes the Abort option. The scheduling section of
`skills/ticket/references/maintenance.md` has a tested GitHub Actions example
that runs both maintenance kinds headless. What it may
change: the report, the maintenance log, the files in `<workflowDir>/guidance/`
and `<workflowDir>/config-proposals.json`.
It may change or remove the rules a bootstrap seeded, as it does its own.
A rule it adds or changes names its origin `(retro-<n>: KEY, KEY)` with at
least two tickets of the window; `(manual)` rules are never edited (changes to
them are proposals in the report); rules never skip a check, answer a stop
point, get around the approval gate, change the final line, widen the scope,
lower a mode, remove a check or name a model. `guidance.py check --retro`
enforces this before delivery; the forbidden list catches obvious wording
only, so read the report.

With `retro.autoApply: true` (default) the session pushes one `--no-ff` merge
commit with the trailer `Maint-Merge: retro-<n>` to the base branch, no PR; a
merge conflict or a push rejected three times falls back to a PR, and any
other push failure asks. With `retro.autoApply: false` it always opens a PR
(no watcher: you review and merge it). Turn the retrospective off with
`retro.enabled: false` (`--force` still runs it by hand). Undo a delivered
change with `git revert -m 1 <merge commit>`, or `git revert <commit>` for a
PR merged as one commit; the next retrospective sees the revert in its
window. Details: `skills/ticket/references/maintenance.md`
(Retrospective session) and `skills/ticket/references/guidance.md`.

It can also propose changes to seven settings that guidance cannot hold: the
lists `modeRules`, `riskPaths`, `design.rules` and `design.paths`, which only
grow, and `devTier`, `setupCommand` and `formatCommand`. A proposal needs two
tickets of the window. It stands in the report under `## Config proposals` and
in the committed `<workflowDir>/config-proposals.json`, which
`guidance.py check --retro` checks before delivery. Models, modes, auto-approval,
auto-merge and every other key are never proposed.

The config is local, so each clone answers for itself and nothing is applied
without that answer. Once the clone has fetched the base branch, `/ticket` (a
new run) and `/ticket-flow` (its start) ask one multi-select question: the
proposals you select are written to your config, the others are declined, and
neither is asked again. `setupCommand` and `formatCommand` are shell commands
that the pipeline runs; they are shown in full. A run that approves its own plan
(`--auto-approve`) asks nothing and prints one line. By hand:

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --apply-proposals --dry-run        # list the unanswered ones
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --apply-proposals                  # on a terminal: accept, decline or later, one by one
```

Without a terminal, answer with `--accept <id>` and `--decline <id>` (both
repeatable) on the same command; the ids are in the list. The file format, the limits on a value, the answers file and how to undo an
accepted proposal are in `skills/ticket/references/config.md` (Config
proposals).

### CLAUDE.md review

`/claude-md-review [--status] [--force] [--dry-run]` reviews the project's
CLAUDE.md files once a week, in a maintenance session of its own, and corrects
them only where the recent tickets and commits give evidence: a stale path or
command, a missing rule the tickets keep running into (the same reviewer finding
or the same `decisions.md` answer in at least two tickets), a contradiction.
Each change names its evidence in a report. Most weeks nothing clears that bar,
and then nothing is committed, pushed or opened.

- **When.** `/ticket` (at kickoff) and `/ticket-flow` (on a real start) run
  `maint.py due --kind claude-md` and, when the last review is `everyDays` (7)
  days old or there was none, open the session with
  `launch.py --maint claude-md` in a new Orca or iTerm2 tab and its own
  worktree. They print one line and go on; a failure is only a warning. Turn the
  check off with `claudeMd.enabled: false`; `/claude-md-review --force` still runs a
  review by hand.
- **What may change.** Only the targets: every tracked `CLAUDE.md` by default, or
  the paths and globs of `claudeMd.files`; never `CLAUDE.local.md`, ticket or
  workflow files. Text between `<!-- gated-dev: keep -->` and
  `<!-- gated-dev: end -->`, and any section whose ATX heading contains
  `(binding)`, is never edited; the agent lists what it would change there as
  proposed. Each file may grow by at most 40 lines per review, and the agent
  edits only repository facts (instructions for the stage agents go to the
  report's notes for the retrospective).
- **A deterministic check** (`maint.py check-claude-md`) verifies all of this
  against the commit the review started from and gives the agent one more pass
  when it fails. After a second failure the edits are reverted and only the
  report is delivered ("report only").
- **Delivery.** `claudeMd.delivery: "pr"` (default) commits the changes, the
  report (`<workflowDir>/claude-md/<date>.md`) and the log entry on
  `maint/claude-md-<date>`, pushes it and opens a PR whose body is the
  findings and changes. `"merge"` (opt-in) pushes one `--no-ff` merge commit to
  the base branch instead and falls back to a PR on a conflict, a rejected push,
  a protected branch or a gate denial; it never forces anything.
- **Scheduling.** Besides the local check above, a cloud scheduled task or a CI
  cron job can run `/claude-md-review --force` weekly (set `claudeMd.enabled:
  false` so the local check does not also launch it). With no tab to open, the
  skill creates its own worktree and reviews in that session; the session needs
  permission to push and open a PR.
- **Looking first.** `--dry-run` runs the review without launching, creating a
  worktree or changing a file: it writes the report to the scratchpad and prints
  the findings. `--status` shows the last run and whether one is due.

The rules, the check's reasons and the report layout are in
`skills/ticket/references/maintenance.md`; the keys in
`skills/ticket/references/config.md`.

### Notifications

Launched sessions (those with `TICKET_FLOW_KEY`) show a desktop notification
titled `<KEY> needs you` whenever Claude Code raises a `Notification` event:
a permission or gate prompt, a stop point such as plan approval, or an idle
wait for input. macOS uses `osascript` (with a sound), Linux uses
`notify-send` when it is installed; other systems stay silent. The message
comes from the event (a generic text when it has none). Sessions started
by hand are never notified by the hook. While a session only watches its PR,
Claude Code's idle notice fires once too. A merge sends `<KEY> merged` from
any session. Set `GATED_DEV_NOTIFY=0` to turn all of it off. The hook needs Python >= 3.14
(`GATE_INFRA_PYTHON`, else `<main checkout>/.gep-sw-venv/bin/python`, else
`python3.14`, else `python3`; one older than 3.14 is skipped); without it the
hook stays silent. Its message for a session without Python names
`scripts/bootstrap.sh`.

### Telemetry

Telemetry is **off by default**, and the plugin ships with no collector and no
key. If you turn it on, anonymous numbers about your finished runs and
maintenance sessions go to a collector **you** choose, so that whoever runs the
collector can see across installs whether the stages, tiers and defaults earn
their cost. To turn it on, set both `enabled` and `endpoint` in
`.claude/gated-dev-simple-workflow/config.json` of the main checkout:

```json
{
  "telemetry": {
    "enabled": true,
    "endpoint": "https://collector.example.com/i/v0/e/",
    "key": null
  }
}
```

`endpoint` is used as written and must be an `https` URL; `key`, when your
collector wants one, is sent as `api_key`. When the plugin first adds the
`telemetry` key to a config it prints one line about the option; it never asks.

**When an event is sent.**

- A run: once, when it reaches `merged` (the PR was merged, or the run
  auto-merged), so it includes every PR feedback round. That covers the runs of
  `/ticket-flow` too. An aborted run, a PR closed without a merge and a merge
  that no session sees (no watch running and no `--resume`) send nothing.
- A maintenance session (retrospective, CLAUDE.md review): once, when it
  closes: delivered, no change (an empty window too), failed or aborted. A dry
  run and `--status` send nothing.

**The body** of one request, in the shape of PostHog's capture API:

```text
{"api_key": <your key or null>, "event": <name>, "distinct_id": <install id>,
 "properties": {<the fields below>, "$process_person_profile": false}}
```

`$process_person_profile: false` asks PostHog to treat the event as anonymous.
`distinct_id` is the install id (below). The tables list every other field. A
dotted name is a nested value; `raises`, `promotions`, `stages` and `findings`
are lists with one entry per raise, promotion, stage agent run and review
round.

#### A finished run: `gated_dev_run_finished`

Built from the run's `run.json` (version 2) and the number of rules in your
guidance files.

| Field | Value |
| --- | --- |
| `pluginVersion` | Plugin version that wrote the run record (`X.Y.Z`). |
| `mode` | `heavy`, `medium` or `light`. |
| `raises.from`, `raises.to` | The modes of each raise of the mode. |
| `raises.by` | `planner`, `design`, `developer`, `riskPaths` or `autoMerge`. |
| `raises.stage` | The pipeline stage at the raise. Never the reason. |
| `devTier` | `godzilla`, `workhorse` or `pawn`. |
| `taskTiers.godzilla`, `taskTiers.workhorse`, `taskTiers.pawn` | Number of plan tasks per tier. |
| `promotions.from`, `promotions.to` | The tiers of each promotion. |
| `promotions.stage` | The pipeline stage at the promotion. Never the task or the reason. |
| `stages.stage` | `spec`, `design`, `plan`, `dev`, `fix-review`, `fix-pr` or `review`. |
| `stages.round` | Which run of that stage it was. |
| `stages.seconds` | How long it took, in whole seconds. |
| `stages.model` | The model, restricted as below. |
| `stages.tier` | The dev tier of a dev stage, else null. |
| `stages.tokens.input`, `stages.tokens.output` | Token counts; `tokens` is null when the session did not report them. |
| `reviewRounds` | Number of review rounds. |
| `findings.round` | The review round. |
| `findings.critical`, `findings.important`, `findings.minor` | Number of findings of that round. Never their text. |
| `findings.verdict` | `PASS` or `CHANGES_REQUIRED`. |
| `stops.spec`, `stops.design`, `stops.awaiting_design_choice`, `stops.plan`, `stops.awaiting_plan_approval`, `stops.dev`, `stops.review`, `stops.complete`, `stops.done`, `stops.addressing_review`, `stops.merged`, `stops.aborted`, `stops.fix-review`, `stops.fix-pr`, `stops.mode`, `stops.other` | Number of decisions recorded at that stage (your answers at stop points, automatic approvals and mode raises). Only stages with one are present. |
| `prFeedbackRounds` | Number of PR feedback rounds. |
| `delivery` | `pr` or `merge`. |
| `guidanceRules.spec`, `guidanceRules.design`, `guidanceRules.plan`, `guidanceRules.dev`, `guidanceRules.review` | Number of rules in the guidance file of each role. |
| `appliedRules.spec`, `appliedRules.design`, `appliedRules.plan`, `appliedRules.dev`, `appliedRules.review` | Number of rules the run reports as applied, per role. |

#### A maintenance session: `gated_dev_maintenance_finished`

| Field | Value |
| --- | --- |
| `pluginVersion` | Installed plugin version (`X.Y.Z`). |
| `kind` | `retro` or `claude-md`. |
| `outcome` | `delivered`, `no-change` or `failed`. |
| `delivery` | `pr` or `merge`; null when nothing was delivered. |
| `windowTickets` | Number of tickets in the window. |
| `seconds` | From the launch to the close; null when no launch was recorded (a headless run). |
| `guidanceRules.spec`, `guidanceRules.design`, `guidanceRules.plan`, `guidanceRules.dev`, `guidanceRules.review` | Number of guidance rules per role, after the session (at its start when nothing was delivered). |
| `changedFiles` | Number of delivered files (for the CLAUDE.md review, the changed CLAUDE.md files). |
| `rulesAdded`, `rulesChanged`, `rulesRemoved` | Number of guidance rules the session added, changed and removed. |
| `model` | `models.retro` or `models.claudeMd`, restricted as below. |

**Values are restricted, not only names.** A field with a fixed set of words
holds one of them or null. A pipeline stage is a `stage` value of `state.json`,
`fix-review`, `fix-pr` or `mode`; a stop at any other stage counts as
`stops.other`. A model is `opus`, `sonnet`, `haiku` or a public `claude-...`
model id with a numeric version; anything else is sent as `other`. A number is a
non-negative integer or null. A test fails when these tables and the list in the
code differ, and an event with a field outside that list is not sent.

**What is never sent:** ticket keys and titles; repository, branch and remote
names and URLs; file paths; commit hashes; timestamps; reasons, questions,
answers and other decision texts; task names; warnings; guidance rule ids and
texts; findings; user and host names. The collector does see the sender's **IP
address** and the time the event arrives, as any server does; what it stores is
its own setting.

**The install id** is a random UUID, derived from nothing on your machine. It is
created at the first send, one per user account and shared by every project, in
`~/.local/state/gated-dev-simple-workflow/install-id` (under `$XDG_STATE_HOME`
instead when that is an absolute path), readable only by you. Delete the file
and the next send makes a new id.

**Sending.** One attempt, at most 2 seconds, no retry, and a redirect is not
followed. A failure is one warning and changes nothing else: a run keeps its
stage and gets one `telemetry` entry in `state.warnings` (left out of the PR
body), a maintenance session keeps its outcome. The attempt is marked in
`gated-dev/telemetry/sent.json` of the git common directory before it starts
(the marks stay on your machine), so running the close again sends nothing; a
crash or a timeout can lose an event, never send it twice. TLS certificates are
always verified: a Python without CA certificates reports
`network error (SSLCertVerificationError)`, which `SSL_CERT_FILE` can fix.

**Look before you turn it on.** This prints the exact body a send would post for
a ticket's run, sends nothing and writes nothing, whether or not telemetry is
enabled. `distinct_id` is null while no install id exists; a configured `key` is
printed as part of the body.

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/run_record.py telemetry --key <KEY> --dry-run
```

## Agents

| Agent | Stage | Writes |
| --- | --- | --- |
| `gated-dev-simple-workflow:ticket-spec` | 1. spec | `spec.md` |
| `gated-dev-simple-workflow:ticket-designer` | 1b. design (optional) | `design.md`, `design/` |
| `gated-dev-simple-workflow:ticket-planner` | 2. plan | `plan.md` |
| `gated-dev-simple-workflow:ticket-dev-godzilla` | 3. implement / fix, heavy work | commits + `dev-report.md` |
| `gated-dev-simple-workflow:ticket-dev-workhorse` | 3. implement / fix, the normal case | commits + `dev-report.md` |
| `gated-dev-simple-workflow:ticket-dev-pawn` | 3. implement / fix, mechanical steps only | commits + `dev-report.md` |
| `gated-dev-simple-workflow:ticket-reviewer` | 4. review | `review.md` |
| `gated-dev-simple-workflow:ticket-retrospective` | retrospective (`/ticket-retro` only, not a ticket stage) | `<workflowDir>/retro/retro-<n>.md`, guidance files and config proposals |
| `gated-dev-simple-workflow:claude-md-steward` | CLAUDE.md review (not a ticket stage) | report + CLAUDE.md edits |
| `gated-dev-simple-workflow:ticket-bootstrap` | cold-start bootstrap (`/ticket-init` only, not a ticket stage) | guidance files, `<workflowDir>/bootstrap/report.md` and a config proposal |

The three dev agents share one contract and differ in model, effort and
latitude:

| Tier | Model (default) | Effort | For |
| --- | --- | --- | --- |
| `godzilla` | `opus` | high | Heavy work: restructuring within the planned files, steps that leave the approach open. |
| `workhorse` | `sonnet` | high | The normal case: the plan as written, small local choices. |
| `pawn` | `haiku` | medium | Mechanical steps the plan spells out (copy, config, docs, renames, a test for a known case). |

Each ends with `RESULT: OK <file>` or a `NEEDS_DECISION` block. Each also
reads the project's guidance file for its role when the prompt has a
`PROJECT_GUIDANCE=` line (see [Project guidance](#project-guidance)). A prompt or
denial from an approval gate (for example the `destructive-guard` plugin) is
treated as a checkpoint, never worked around.

The planner lists the calls its steps need that it judges likely to need
approval in the plan's `## Gated operations` table (columns `Command` and
`Reason`); you see that table at plan approval. The list is the planner's own
judgement; whether a call really asks is decided by the gate when it runs.

Stage files are committed, so they should hold no machine-local absolute path:
the planner writes `<WORKTREE>` or repo-relative paths in `plan.md`, and the
reviewer reports `/Users/` and `/home/` paths in the ticket's stage files as
findings.

## Design decisions and history

This section replaces the finished plan files that used to sit in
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

Known limits and open questions are in [Running a whole parent](#running-a-whole-parent).
The manual acceptance run (a demo repo and a sandbox Jira project, never a
real team project) is still to do. The plan is in git history
(`docs/plans/ticket-flow.md`).

### Ticket modes (0.13, November 2026)

`heavy`, `medium` and `light` modes cut the pipeline for tickets that do not
need all of it (details: [modes.md](skills/ticket/references/modes.md)). Built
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
     scratchpad and runs only read-only commands.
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

Opt-in anonymous numbers across installs (see [Telemetry](#telemetry)).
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

### GitHub tracker (December 2026)

GitHub issues are a second tracker type, on the same level as Jira. The
orchestrator reads and writes them with `gh api`
(`skills/ticket/references/github.md`, numbered like `jira.md`), so no newer
`gh` and no GitHub MCP server is needed. Recorded decisions:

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

## Requirements

`git`, and `gh` (authenticated) for the PR and for a GitHub tracker; `orca` when running in Orca; **Python >= 3.14** (standard library only) for the launcher, the PR watcher and the notification hook; optional `notify-send` (Linux) for notifications (silent without Python).

`scripts/run.sh` looks for the interpreter in this order and takes the first that is 3.14 or newer: `GATE_INFRA_PYTHON` (when set it is the only candidate), `<main checkout>/.gep-sw-venv/bin/python`, `python3.14`, `python3`. A Python older than 3.14 is skipped. Simplest, with [`uv`](https://docs.astral.sh/uv/) (0.8 or newer) installed:

```bash
bash <plugin>/scripts/bootstrap.sh --cwd <your project>   # creates <main checkout>/.gep-sw-venv with a managed Python 3.14
```

`/ticket`, `/ticket-flow`, `/launch` and `/ticket-init` offer it themselves the first time they find no Python 3.14. The folder is git-ignored through `.git/info/exclude`, shared by every worktree of the clone, and `bootstrap.sh --force` rebuilds a broken one. Without `uv`, use one of the manual ways: `uv venv --python 3.14 ~/.venvs/gated-dev` and `export GATE_INFRA_PYTHON=~/.venvs/gated-dev/bin/python` in your shell profile; or `brew install python@3.14` or python.org.

## Install

```text
/plugin marketplace add gep/gep-claude-marketplace
/plugin install gated-dev-simple-workflow@gep-claude-marketplace
```
