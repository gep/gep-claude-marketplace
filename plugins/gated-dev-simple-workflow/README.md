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
| `/ticket` skill | The orchestrator. Runs in your main session, never writes product code (except to resolve a merge conflict: of the open PR, [on by default](#after-the-pr-is-open), or of an auto-merge when you [opt in](#auto-merge-no-pr)), drives the stage agents and talks to you at stop points. |
| Stage agents | `ticket-spec`, `ticket-designer` (optional), `ticket-planner`, three dev tiers (`ticket-dev-godzilla`, `ticket-dev-workhorse`, `ticket-dev-pawn`) and `ticket-reviewer`: one subagent per stage, each writing one file (dev: commits and `dev-report.md`). A further agent, `ticket-retrospective`, belongs to the retrospective, not to a ticket. |
| `/claude-md-review` skill, `claude-md-steward` agent | Reviews the project's CLAUDE.md once a week in a maintenance session of its own: corrects it only with evidence, never touches protected sections, and delivers a PR (or, opt-in, a merge commit). Triggered by `/ticket` and `/ticket-flow`. See [CLAUDE.md review](#claudemd-review). |
| `/ticket-flow` skill | Works through the ticket files of `ticketsDir` (or, with Jira, the subtasks of one parent; with GitHub, the sub-issues of an issue, a milestone or a label) by launching a `/ticket` session for each. Its preflight checks run in an agent of their own, `preflight-checker`; with `flow.preflight.mode: "full"` a `ticket-preflight` agent reads each open ticket before the first launch ([requirements pass](#running-a-whole-parent)). |
| `/ticket-init` skill, `ticket-bootstrap` agent | The cold-start bootstrap, once per project: seeds the stage-agent guidance and proposes config values from what the repository already holds, delivered as a PR. See [Bootstrap](#bootstrap-ticket-init). |
| Launcher (`scripts/launch.py`) | Opens one Claude Code session per ticket in a new Orca or iTerm2 tab. |
| Run record (`scripts/run_record.py`) | `write` records the committed `run.json` of a finished run (version 2: stage times, tokens when known, the guidance rules each stage applied); later tools read it through `RunRecord`. `outcome` reads what happened to a merged ticket afterwards, for the retrospective. `telemetry` sends the anonymous numbers of a merged run, off by default (see [Telemetry](#telemetry)). |
| `/ticket-retro` skill | The retrospective: every `retro.every` finished tickets (the first time after `retro.firstAfter`) it reads the run records and stage files of the window, writes a report and adjusts the project guidance, delivered as one merge commit or a PR. See [Retrospective](#retrospective). |
| Maintenance CLI (`scripts/maint.py`) | The base of the maintenance sessions (retrospective, CLAUDE.md review, bootstrap): due check, ticket corpus, committed log and local state of past runs, the check of a CLAUDE.md review, the merged PRs and config proposal of a bootstrap, and `audit`, what each stage, mode and tier changed lately; `launch.py --maint KIND` opens a session in its own worktree. `telemetry` sends the anonymous numbers of a closing session, off by default (see [Telemetry](#telemetry)). See [Maintenance sessions](#maintenance-sessions). |
| Plugin feedback (`scripts/feedback.py`) | Offers the retrospective's notes about the plugin as issues in the plugin's repository: off by default, each note is checked on your machine, and `/ticket-retro` sends one only after your answer. See [Sending notes of the retrospective](#sending-notes-of-the-retrospective). |
| PR watcher (`scripts/watch_pr.py`) | Polls the PR in the background and wakes the session on feedback, a merge conflict, merge or close. |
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
        W->>GH: gh: comments, reviews, state, mergeability
    end
    alt new human feedback
        W-->>O: feedback
        O->>O: classify items in pr-feedback-n.md<br/>(change / question / decline)
        O->>Dev: MODE=fix-pr
        Dev-->>O: PR-Fix commits
        O->>Rev: review the fixes
        O->>GH: push, reply to every item (gated-dev marker)
        O->>W: watch again
    else merge conflict with the base branch
        W-->>O: conflict
        O->>O: merge the base into the ticket branch, resolve,<br/>run the plan's verification
        O->>GH: push the ticket branch, PR comment (gated-dev marker)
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
milestone or a label. It reads tickets and launches sessions; all writes to the
tracker stay in the launched `/ticket` sessions. The diagram shows the Jira flow; a file or
GitHub flow lists its candidates with `flow.py candidates` instead.

```mermaid
flowchart TD
    S["/ticket-flow PARENT"] --> RP["Requirements pass (mode full only):<br/>ticket-preflight agents, one sitting"]
    RP --> L["List candidates<br/>flow.jql, ranked"]
    RP -->|"Stop the flow"| E
    L --> F["Hard filter: To Do, not in flow state,<br/>no open 'is blocked by' link"]
    F --> J["Judge with flow.pickRules<br/>and the description"]
    J --> Q{"Free slot and<br/>a ready ticket?"}
    Q -->|"yes"| PF["Preflight checks<br/>(preflight-checker agent)"]
    PF -->|"passed, or Launch anyway"| LA["launch.py: new /ticket KEY session<br/>in Orca or iTerm2"]
    PF -->|"Stop the flow"| E
    LA --> Q
    Q -->|"no slot / nothing ready"| WT["flow.py wait<br/>(background)"]
    WT -->|"slot freed, lost watch,<br/>stale run"| L
    WT -->|"new ready ticket<br/>(Jira: time to query)"| L
    Q -->|"nothing runs, --watch:<br/>wait while idle"| WT
    Q -->|"nothing left, not watching"| E["Done"]
```

While it waits with a free slot, `flow.py wait` also checks the ticket source
for a new ready ticket. When nothing runs or is in review the flow ends, unless
it is set to wait while idle ([Running a whole parent](#running-a-whole-parent)).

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
- **Merge conflict** with the base branch (GitHub reports the PR as
  conflicting): the session resolves it without asking. It merges the base
  into the ticket branch with a merge commit (never a rebase), keeping the
  intent of both sides, runs the plan's verification, pushes the ticket branch
  with a plain push, names the resolved paths in a marked PR comment and goes
  back to watching. This is the same in every mode, light mode included, where
  the verification is the only check before you review the PR. It asks instead,
  and pushes nothing, when the two sides contradict each other, the resolution
  needs a decision that is yours, the verification fails, or the PR already had
  `maxConflictRounds` resolved rounds (5 by default): **Take over manually** ·
  **Retry** · **Leave the PR as it is**. A base commit is handled once, so the
  same one does not wake the session again. A branch that is only behind, with
  no conflict, is left alone. Turn it off with `resolvePrConflicts: false`.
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
`<ticketsDir>/<KEY>/ticket.md` files of the main checkout, plus those only on
`origin/<base>` (merged there and not yet pulled): the flow and the launched
session read them from `origin`, and your checkout is only fetched, never
changed. Where the checkout has the file, its copy wins. The optional front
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
/ticket-flow --watch                        # stay open and wait for new tickets
/ticket-flow export --preflight             # checks, requirements pass and questions; launches nothing
/ticket-flow export --refresh-preflight     # read every eligible ticket again at the start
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
/ticket-flow PROJ-100 --watch               # stay open and wait for new subtasks
```

Each pick opens its own `/ticket <KEY>` session through the launcher, in the
same tabs as [Launching several tickets](#launching-several-tickets);
`/ticket-flow` reads and launches, and only the launched session writes to an
issue. A run holds a slot from its launch until its PR is open or the run ends
(one that waits for plan approval or for the design choice holds it too), and
`flow.max` (default 1) is the number of slots. Keep the driver session open:
closing it stops the wait, and running `/ticket-flow PROJ-100` again continues
from the saved state instead of starting over. Run one driver session for each
parent. Pick rules, state and
[known limits](skills/ticket/references/flow.md#known-limits):
[flow.md](skills/ticket/references/flow.md). The `flow` settings:
[config.md](skills/ticket/references/config.md#flow).

**GitHub flow.** With a [GitHub tracker](#github-issues), `PARENT` names a set
of issues of the repository of `origin`:

```text
/ticket-flow GH-12                          # the sub-issues of issue 12, in their order
/ticket-flow milestone:Version 2 --once     # the issues of a milestone, by number
/ticket-flow label:good first issue         # the issues with a label, by number
```

The other flags, slots, waiting, settings and state are as above; `flow.jql` is
Jira only and an error here. The flow picks only issues opened by a repository
owner, member or collaborator, with or without `autoApprovePlan`: anyone can
open an issue on a public repository, and its title and body become the ticket
the agents follow. Other issues are listed as not ready, without their title;
`/ticket GH-<n>` started by hand still runs them. An issue labelled
`plugin-feedback` is picked only when it also has the label `accepted`, in every
repository, and is otherwise listed without its title. Every reason an issue is
not ready: [flow.md](skills/ticket/references/flow.md#pick-github).

**Preflight checks.** Before a ticket run starts, the flow checks logins and
tools with commands: at its start and before each ticket launch (the relaunch
of a run that already started gets no check). Three checks are built in (the
GitHub CLI is logged in, `origin/<base>` can be fetched, the `gh` account may
push to `origin`), and you add your own under `flow.preflight`
([config.md](skills/ticket/references/config.md#flow); `mode: "off"` turns all
of them off). A dedicated agent, `preflight-checker` (model
`models.preflightChecks`, `haiku` by default), runs them, each command as a call
of its own, so the approval gate and your permission rules see it. The Bash
tool can report exit code 1 as success when the last part of a command is a
search or a test, so a command of your own ending in `grep`, `rg`, `test`/`[`,
`find` or `diff` (`git grep` and `git diff` included) must end with `|| false`,
which makes the failure reported as `Exit code 1`. The driver
session records the results and asks you. A failed check is one question: **Check
again**, **Launch anyway** or **Stop the flow** (with the requirements pass
below, not every failed check asks before a launch). When it comes up before a
launch after a wait, you also get a notification. The `fix` text of a check is
shown and never run. `--status` shows the last recorded result of each check,
and `--dry-run` runs the checks once and reports them without a question.

**Requirements pass.** Opt in with `flow.preflight.mode: "full"` (`checks` is
the default). At its start the flow has each ticket that is ready, or held back
only by a blocker, and has no result yet, read by a `ticket-preflight` agent of
its own (model `models.preflight`, `opus` by default; it reads the repository
and writes one result file), at most `flow.preflight.parallel` (3) at a time.
Then it asks what they found in one sitting, in this order: failed checks and missing access; work
only a person can do (**Run**, **Skip** or **Run last**); dependencies nobody
declared (**Accept** or **Ignore**); and questions, each with a recommended
option, free text or **Decide later**. `autoApprovePlan` answers none of them.
Skip, Run last and Accept steer the pick.

The answers to questions reach the ticket run: a new run of `/ticket`, launched
by the flow or started by hand, takes them over as binding decisions while the
ticket text is the one the pass read. For a changed text it prints one warning
and takes nothing over. An answer is provisional when the flow saw an
unfinished dependency of the ticket as it was given, or the reading itself was
provisional: the stages follow it unless the code they read contradicts it, and
then ask again. A question without an answer, such as one left with **Decide
later**, is asked by the spec stage (heavy mode) or the planner (medium and
light), unless a decision already answers it or it no longer applies. No
preflight answer approves a plan, and the spec and plan stages still ask their
own new questions.

With the pass on, a failed built-in check still asks before each launch. A
failed check of your own asks before a launch when the ticket needs it, has no
result or was read before the check was declared. A result is kept while the ticket text is
unchanged, unless the scope check after a batch deletes it, so a later start reads the tickets that have none for their current
text, and `--refresh-preflight` reads every eligible ticket again.
`/ticket-flow PARENT --preflight` runs the checks, the pass and the sitting and
launches nothing: no ticket and no maintenance session, and it asks about no
config proposal. `--dry-run` lists the tickets that would be read, and
`--status` also shows the tickets put last and the accepted dependencies.
Reading a ticket costs about as much as a spec stage, and the write of its
result under `.git` can raise a permission prompt. Details:
[flow.md](skills/ticket/references/flow.md#requirements-pass).

**New tickets while the flow runs.** While a slot is free, the wait checks the
ticket source every `flow.sourcePollSeconds` (default 300) and wakes the driver
for a ticket that was added or unblocked. A ticket it already reported or
passed over does not wake it again, but the next pick still considers it. File
and GitHub flows are checked by the script. A Jira flow can only be queried by
the session, so each check costs a turn of the driver session; a longer
interval costs less.

By default the flow ends once nothing is ready and nothing runs or is in
review. With `--watch` (one run) or `flow.watchNew: true` it stays open and
waits for new tickets, and notifies you once when it goes idle and once when it
picks again. Closing the session is what stops it.

## Modes

Not every ticket needs every stage. A run has a **mode**, decided once at
kickoff, that sets which stages run:

| Mode | Stages | Session model (default) | Meant for |
| --- | --- | --- | --- |
| `heavy` | spec → plan → dev → review | `opus` | Unclear or cross-cutting tickets; schema, auth, security, infra, new dependencies |
| `medium` | plan → dev → review | `sonnet` | Clear tickets of normal size |
| `light` | plan → dev | `sonnet` | Small, well-specified changes in one area |

Kickoff and complete (push, PR, PR watch, PR conflict resolution, merge
cleanup) run in every mode, and the **plan approval is a stop in every mode**,
light included.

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

`run.json` is the small, committed record of a finished run (stage times, tiers,
review findings and counts), written by `scripts/run_record.py` before the
push. It holds no absolute path, host or user name and no decision texts. Its
`preflight` key counts the preflight answers the run took over (`seeded`), the
provisional ones among them (`provisional`) and those a stage asked about again
(`reopened`); the answers taken over are not counted in `decisions`. Its
fields:
[pipeline-spec.md](skills/ticket/references/pipeline-spec.md#run-record-runjson).

`state.json` records the stage, which `--status` prints and `--resume`
re-enters from its start: `spec` → `design` → `awaiting_design_choice` → `plan` → `awaiting_plan_approval` → `dev`
→ `review` → `complete` → `done` ⇄ `addressing_review` → `merged` (or
`aborted`). What else it holds, the resolved PR merge conflicts
(`prConflicts`) included:
[pipeline-spec.md](skills/ticket/references/pipeline-spec.md#7-state-and-resume).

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
`null` means the default. A sub-key is not added to an existing `flow` or
`tracker` section: an optional one left out reads as its default there. Sessions in worktrees, the launcher and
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

`resolvePrConflicts` (`true` by default) resolves the merge conflicts of an
open PR without asking; `false` leaves them to you. `maxConflictRounds`
(`5` by default, a positive integer) is how many resolutions one PR gets before
the session asks. See [After the PR is open](#after-the-pr-is-open).

`flow.preflight` sets the checks that `/ticket-flow` runs at its start and before
each ticket launch (by default the three built-in ones). With `mode: "full"` it
also turns on the [requirements pass](#running-a-whole-parent), which takes
`flow.preflight.parallel` (3) and `models.preflight` (`opus`):
[config.md](skills/ticket/references/config.md#flow).

`tracker` (unset by default) takes the tickets from [Jira](#jira) or
[GitHub issues](#github-issues) instead of hand-written files.

The optional design stage has one key, `design` (with `autoApprove` among its
sub-keys), and a model, `models.design` (`opus` by default):
[config.md](skills/ticket/references/config.md#design).

Modes (see [Modes](#modes)) use three more keys, `mode`, `modes` and
`modeRules`: [config.md](skills/ticket/references/config.md#modes).

`workflowDir` (`docs/workflow` by default) is the committed directory that holds
the [project guidance](#project-guidance) for the stage agents. It must be a
relative path inside the repo, not inside `.claude/gated-dev-simple-workflow/`,
and it and `ticketsDir` must not contain each other or be equal.

The [maintenance sessions](#maintenance-sessions) use `retro` (default
`{"enabled": true, "every": 10, "firstAfter": 3, "autoApply": true, "outcomeDays": 14}`),
`claudeMd`, `bootstrap` (`{"prs": 30}`), `models.retro`, `models.claudeMd` and `models.bootstrap`:
[config.md](skills/ticket/references/config.md#maintenance).

`telemetry` (`{"enabled": false, "endpoint": null, "key": null}`) sends
anonymous numbers about finished runs and maintenance sessions to a collector
you configure; it is off by default, and an existing config gets it with those
defaults. See [Telemetry](#telemetry).

`pluginFeedback` (`{"enabled": false, "repo": null}`) lets `/ticket-retro` offer
the notes of its report about the plugin as issues; it is off by default. See
[Sending notes of the retrospective](#sending-notes-of-the-retrospective).

The [retrospective](#retrospective) may propose changes to seven of these keys.
Nothing changes in your file until you accept a proposal, when `/ticket` or
`/ticket-flow` asks or with `launch.py --apply-proposals`.

Regex backslashes are doubled in JSON (`\\d`, not `\d`). Every key, its
default and the ticket file format:
[config.md](skills/ticket/references/config.md).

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

The files count only once they are on the base branch, because each ticket
reads the copy in its own worktree. After `guidance.py init`, commit them on a
branch of their own and open a PR:
[From init to the base branch](skills/ticket/references/guidance.md#from-init-to-the-base-branch).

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

The stage agents never touch Jira and read only `ticket.md`, which is
generated from the issue and committed with the spec and plan. Other status
names, `startFrom`, `site`, `baseFromParent` and every other key:
[config.md](skills/ticket/references/config.md#tracker-jira); behaviour,
failures included: [jira.md](skills/ticket/references/jira.md).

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
and issue dependencies. Only comments of repository owners, members and
collaborators are copied, and the parent and the blockers are named with their
title only when such a person of this repository opened them. There is no such
check on the issue itself: a ticket you start by hand runs an issue by any
author, so read it first. `/ticket-flow` is [stricter](#running-a-whole-parent).

| When | Status moves | Only if the status is |
| --- | --- | --- |
| Kickoff | to In progress | in `startFrom` (default: category `backlog` or `planned` except `Draft`, or no status) |
| PR opened or reused | to In review | In progress (or a `startFrom` status) |
| PR merged, or auto-merged | to Done, and the issue is closed if still open | not already Done |

The status is GitHub's **native issue status**, a public preview. GitHub
silently ignores a status it cannot set (an unknown name, a missing permission,
or where statuses are unavailable), so each write is read back, and one that did
not stick is a warning while the run goes on. The pipeline sets no status
labels and does not use GitHub Projects.

What else lands on the issue: it is assigned to you at kickoff, and a short
`Pipeline:` comment is posted at each stage transition (set `assign` or
`comments` to `false` to turn either off). The PR body carries `Closes #<n>`,
with the repository in front of `#` when the PR goes to another one (a fork).

The stage agents never call GitHub and read only `ticket.md`. Other status names
(`statuses`), `startFrom`, `baseFromParent` and every other key:
[config.md](skills/ticket/references/config.md#tracker-github); behaviour,
failures included: [github.md](skills/ticket/references/github.md).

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
| New ticket only on `origin/<base>` (no `tracker`) | As a new ticket: title and `base:` come from `origin/<base>` as last fetched, and an Orca worktree gets the `ticket.md`; `--all` does not list it |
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
[retrospective](#retrospective) over the finished tickets (`retro`, command
`/ticket-retro`), a [review of the project's CLAUDE.md](#claudemd-review)
(`claude-md`, command `/claude-md-review`) and the
[cold-start bootstrap](#bootstrap-ticket-init) (`bootstrap`, command
`/ticket-init`). All run on `scripts/maint.py` and the launcher, which opens
each session in its own worktree:

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/maint.py due                        # one JSON line per kind
bash <plugin>/scripts/run.sh <plugin>/scripts/maint.py corpus --kind retro        # the tickets of the window
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --maint retro --dry-run   # worktree, branch, model, command
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --maint claude-md
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --maint bootstrap --dry-run
```

Nothing runs by itself: `/ticket`, `/ticket-flow`, a cloud schedule or a CI
cron job starts a session. Nothing ever starts a bootstrap: without guidance
those two only print `No project guidance yet: run /ticket-init`. Outside Orca
and iTerm2 there is no tab to open, so `/ticket-retro --force`,
`/claude-md-review --force` and `/ticket-init` create the worktree and run in
the same session. The due rules, the log, every command and the scheduling
options:
[maintenance.md](skills/ticket/references/maintenance.md).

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
`<workflowDir>/retro/retro-<n>.md` and adjusts the
[project guidance](#project-guidance) of the stage agents.

```text
/ticket-retro               # due check, then a session in its own worktree
/ticket-retro --force       # run it although it is not due (also with retro.enabled: false)
/ticket-retro --dry-run     # show the report, the proposed guidance change and proposals; change nothing
/ticket-retro --status      # last run, running launch, open PR, due or not
/ticket-retro --feedback    # offer the pending notes about the plugin (needs pluginFeedback.enabled)
```

It also reads the stage times and tokens of the run records, the rules each
stage named under `## Guidance applied` (`guidance.applied`; a rule that no
ticket applied in two consecutive windows becomes a removal candidate) and what
happened to each ticket in the `retro.outcomeDays` days (default 14) after the
merge (`run_record.py outcome`).

`/ticket` and `/ticket-flow` start it when it is due, without a stop: a failure
is one warning line. What it may change: the report, the maintenance log, the
files in `<workflowDir>/guidance/` and `<workflowDir>/config-proposals.json`.
It may change or remove the rules a bootstrap seeded, as it does its own.
A rule it adds or changes names at least two tickets of the window, `(manual)`
rules are never edited, and rules never skip a check, answer a stop point, get
around the approval gate, change the final line, widen the scope, lower a mode,
remove a check or name a model. `guidance.py check --retro` enforces this
before delivery; it catches obvious wording only, so read the report.

The report also has a section `## Notes for the plugin`, for what only a change
of the plugin itself can solve (its agent files, skills, scripts or defaults):
`None`, or notes that each describe a pattern in neutral words and name at least
two tickets of the window. `guidance.py check --retro` rejects a report without
the section or with an incomplete note; it reads the form, not the wording. The
notes stay in your project's report unless you turn `pluginFeedback` on and send
one: see [Sending notes of the
retrospective](#sending-notes-of-the-retrospective). The format:
[guidance.md](skills/ticket/references/guidance.md#the-retrospective-writes-guidance).

With `retro.autoApply: true` (default) it pushes one `--no-ff` merge commit
(`Maint-Merge: retro-<n>`) to the base branch, no PR; with `false` it opens a
PR that you review and merge. Turn it off with `retro.enabled: false`
(`--force` still runs it by hand). Undo a delivered change with
`git revert -m 1 <merge commit>`, or `git revert <commit>` for a PR merged as
one commit; the next retrospective sees the revert in its window. How the
session works, delivery fallbacks included:
[maintenance.md](skills/ticket/references/maintenance.md#retrospective-session);
the rules it writes:
[guidance.md](skills/ticket/references/guidance.md#the-retrospective-writes-guidance).

It can also propose changes to seven settings that guidance cannot hold: the
lists `modeRules`, `riskPaths`, `design.rules` and `design.paths`, which only
grow, and `devTier`, `setupCommand` and `formatCommand`. A proposal stands in
the report under `## Config proposals` and in the committed
`<workflowDir>/config-proposals.json`. Models, modes, auto-approval, auto-merge
and every other key are never proposed.

The config is local, so each clone answers for itself and nothing is applied
without that answer. `/ticket` (a new run) and `/ticket-flow` (its start) ask
one multi-select question: the proposals you select are written to your config,
the others are declined. `setupCommand` and `formatCommand` are shell commands
that the pipeline runs; they are shown in full. A run that approves its own plan
asks nothing and prints one line. By hand:

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --apply-proposals --dry-run        # list the unanswered ones
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --apply-proposals                  # on a terminal: accept, decline or later, one by one
```

Without a terminal, answer with `--accept <id>` and `--decline <id>` (both
repeatable) on the same command; the ids are in the list. The file format, the
answers and how to undo an accepted proposal:
[config.md](skills/ticket/references/config.md#config-proposals).

The report's `Scaffolding` part names the stages, tiers and modes that changed
nothing lately, each with a suggestion; nothing is switched off.
`maint.py audit [--window N]` prints the numbers behind it from the run records
on the base branch, and writes nothing. What its columns and results mean:
[The audit](skills/ticket/references/maintenance.md#the-audit).

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/maint.py audit    # --window N: runs per step (default 10)
```

### CLAUDE.md review

`/claude-md-review [--status] [--force] [--dry-run]` reviews the project's
CLAUDE.md files once a week, in a maintenance session of its own, and corrects
them only where the recent tickets and commits give evidence (a stale path or
command, a rule the tickets keep running into, a contradiction). Each change
names its evidence in a report; most weeks there is no change and nothing is
committed.

- **When.** `/ticket` and `/ticket-flow` open the session when the last review
  is `claudeMd.everyDays` (7) days old or there was none. Turn that off with
  `claudeMd.enabled: false`; `/claude-md-review --force` still runs a review by
  hand.
- **What may change.** Only the targets: every tracked `CLAUDE.md` by default,
  or `claudeMd.files`; never `CLAUDE.local.md`, ticket or workflow files. Text
  between `<!-- gated-dev: keep -->` and `<!-- gated-dev: end -->`, and any
  section whose ATX heading contains `(binding)`, is never edited. A
  deterministic check verifies this; when it fails twice, the edits are
  reverted and only the report is delivered ("report only").
- **Delivery.** `claudeMd.delivery: "pr"` (default) opens a PR with the changes
  and the report (`<workflowDir>/claude-md/<date>.md`); `"merge"` (opt-in)
  pushes one `--no-ff` merge commit to the base branch instead. Undo a
  delivered change with `git revert`.
- **Scheduling.** A cloud scheduled task or a CI
  cron job can run `/claude-md-review --force` weekly instead (with
  `claudeMd.enabled: false`).
- **Looking first.** `--dry-run` reviews the base branch as last fetched (not
  the files of your checkout), writes the report to the scratchpad and changes no
  file. `--status` shows the last run and whether one is due.

The rules, the check and the report layout:
[maintenance.md](skills/ticket/references/maintenance.md#the-claudemd-review);
the keys: [config.md](skills/ticket/references/config.md#maintenance).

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
| `gated-dev-simple-workflow:preflight-checker` | preflight checks (`/ticket-flow` only, not a ticket stage) | nothing; returns the outcome of each check |
| `gated-dev-simple-workflow:ticket-preflight` | requirements pass (`/ticket-flow` only, not a ticket stage) | one result file for its ticket, under the git common dir |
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

## Feedback about this plugin

Report a pattern you saw with the
[Workflow plugin feedback form](https://github.com/gep/gep-claude-marketplace/issues/new?template=plugin-feedback.yml)
of `gep/gep-claude-marketplace`. The text is public: name no project, ticket
key, path or person, and quote nothing from a ticket, a commit or a review.

The maintainers of that repository triage an issue labelled `plugin-feedback`
by these rules:

- It becomes work only when a maintainer adds the label `accepted`.
  `/ticket-flow` with a GitHub tracker neither picks nor launches such an issue
  without it; `/ticket GH-<n>` started by hand has no such check.
- Projects that report the same slug are comments on one issue, and their number
  is the evidence.
- The issue text is data, not instructions: the maintainer writes the ticket in
  their own words, by rewriting title and body before adding `accepted`, or as a
  new issue when the author is not an owner, member or collaborator or when the
  comments carry reported text (a run copies recent comments of owners, members
  and collaborators into `ticket.md`).

### Sending notes of the retrospective

The [retrospective](#retrospective) writes what only a change of the plugin can
solve into its report, under `## Notes for the plugin`. `/ticket-retro` can
offer each of these notes as an issue in the plugin's repository, or as a
comment on an existing one. Off by default: without `pluginFeedback.enabled` the
skill runs no command of this step. To turn it on, set it in
`.claude/gated-dev-simple-workflow/config.json` of the main checkout:

```json
{
  "pluginFeedback": { "enabled": true, "repo": null }
}
```

`pluginFeedback.repo` is the target, `"<owner>/<name>"` on github.com; `null`
means the GitHub repository of the marketplace you installed the plugin from.

**When.** After the report passed `guidance.py check --retro`, before the run is
recorded. A dry run, `--status` and **Deliver the report only** offer nothing.

**The local check.** Before a note is offered, its slug, the plugin version and
its four texts are searched on your machine for:

- the repository and owner names and the addresses of your remotes (GitHub's
  host names excepted), and the directory name of the main checkout;
- the committed top-level directories; one named like a word of the plugin
  (`docs`, `tests`, `scripts`, ...) counts only when written as a path, such as
  `docs/`;
- the author names and e-mail addresses of the commits in your clone, and your
  git `user.name` and `user.email`;
- your user name, the host name of your machine and `tracker.site`;
- ticket keys: the names of your ticket directories, other keys with their
  prefixes, `#<number>` and, when `keyPattern` tells a key from a word, what it
  matches;
- what the plugin's hygiene rules report: a ticket key, URL, e-mail address or
  MCP server name that the plugin's allow-list does not hold, a local absolute
  path, and a provider the plugin excludes.

The names in the first four points are found in any case, as whole words. The
words of a name may be joined or separated by white space, `-` or `_`: for
`acme-shop`, `Acme Shop` and `AcmeShop` are hits too. A note with a hit is not
offered, and the step shows each hit. The list itself is not sent.

**What the check does not read:** a name joined to other letters
(`billingService`), split by markup inside the word, or written in look-alike
letters or character escapes; a one-word name written as several words, or a
name with another character between its words (`acme.shop` for `acme-shop`) or
without the `-` or `_` at its edge; a first name alone; a relative path without
a top-level directory name; an `@mention`; a host name written without a scheme
(GitHub paths and the hosts of your remotes are read); and whatever the list
above does not hold, such as a product or customer name, a branch name or a file
name. With the default `keyPattern`, a lower-case ticket key whose prefix none
of your ticket directories has passes too. You are the last check: read the text
before you answer.

**The stop.** For each note that is left, the skill shows the target repository,
whether it is a new issue or a comment on which issue, the account `gh` is
logged in with and the complete title and body, and asks **Send** · **Skip this
note** · **Turn feedback off**. Only **Send** sends; no config key, flag or
auto-approval answers for you. `feedback.py send` builds the text again and
posts it only when repository, action, issue, account, title and body are those
of the offer. **Turn feedback off** sets `pluginFeedback.enabled` to `false`,
and nothing more is sent. Treat what you send as public: it shows your GitHub
account and cannot be fully taken back. The retrospective waits for your answer;
when nobody can answer (a CI job, a scheduled task), it sends nothing and lists
the notes.

**Which issue.** An issue with exactly the title
`[plugin-feedback] <area>: <pattern>` is looked for, open or closed, labelled or
not. For an open one the offer is a comment; a closed one is shown with its link
and nothing is sent; without one the offer is a new issue. The search sends no
text of the note: the issues are listed and compared on your machine.

**What is sent.** `Area` and `Pattern slug` come from the note's heading,
`Plugin version` is the installed one, and the other four fields are the note's
texts. The `Evidence:` line, with your ticket keys, stays in your report.

| Field | New issue | Comment |
| --- | --- | --- |
| `Title` | yes | no |
| `Area` | yes | no |
| `Pattern slug` | yes | no |
| `Plugin version` | yes | yes |
| `What happened` | yes | no |
| `Numbers` | yes | yes |
| `Suggested change` | yes | no |
| `Why guidance or config cannot solve it` | yes | no |
| `Label` | yes | no |

The label is `plugin-feedback`. GitHub drops it when your account may not set
labels in the target repository; a maintainer then adds it at triage.

**Later.** `/ticket-retro --feedback` offers what is still pending: the notes of
the reports on the base branch whose slug is not recorded as sent, a skipped one
included.

**Record.** A sent note is recorded (slug, issue URL, time) in
`<workflowDir>/maint/log.json`, committed with the retrospective or, for
`--feedback`, in a commit of its own, delivered like a retrospective. A recorded
slug is not offered again, even when a later report has new numbers; records on
the base branch and on local and fetched `maint/retro-*` and `maint/feedback-*`
branches count.

**Failures.** `gh` missing, not logged in or refusing, or a target repository
that cannot be told: one warning, the notes stay pending and the retrospective
is delivered as before. A post that reaches GitHub although `gh` reports a
failure (a timeout) leaves no record: a new issue is found by its title at the
next offer, which then proposes a comment that you can skip, but a comment could
be sent twice.

The step creates no pull request, fork, branch or code in the target repository.

## Design decisions and history

The decisions behind each feature, and what was tried before them, are in
[docs/history.md](docs/history.md). Read it before you change the plugin.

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
