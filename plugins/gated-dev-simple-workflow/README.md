# gated-dev-simple-workflow

`/ticket <KEY>` runs one ticket through **spec → (design) → plan → dev → review → PR**,
one subagent per stage, in its own git worktree. The pipeline is file-based:
by default the ticket is a Markdown file (`docs/tickets/<KEY>/ticket.md`), and
every stage reads and writes files next to it. A project can **switch to Jira
issues** instead (see [Jira](#jira)); the stages still work on files.

What ships:

| Part | What it does |
| --- | --- |
| `/ticket` skill | The orchestrator. Runs in your main session, never writes product code (except to resolve a merge conflict when you [opt in](#auto-merge-no-pr)), drives the stage agents and talks to you at stop points. |
| Stage agents | `ticket-spec`, `ticket-designer` (optional), `ticket-planner`, three dev tiers (`ticket-dev-godzilla`, `ticket-dev-workhorse`, `ticket-dev-pawn`) and `ticket-reviewer`: one subagent per stage, each writing one file (dev: commits and `dev-report.md`). A further agent, `ticket-retrospective`, belongs to the retrospective, not to a ticket. |
| `/claude-md-review` skill, `claude-md-steward` agent | Reviews the project's CLAUDE.md once a week in a maintenance session of its own: corrects it only with evidence, never touches protected sections, and delivers a PR (or, opt-in, a merge commit). Triggered by `/ticket` and `/ticket-flow`. See [CLAUDE.md review](#claudemd-review). |
| `/ticket-flow` skill | Works through the ticket files of `ticketsDir` (or, with Jira, the subtasks of one parent) by launching a `/ticket` session for each. |
| Launcher (`scripts/launch.py`) | Opens one Claude Code session per ticket in a new Orca or iTerm2 tab. |
| Run record (`scripts/run_record.py`) | `write` records the committed `run.json` of a finished run (version 2: stage times, tokens when known, the guidance rules each stage applied); later tools read it through `RunRecord`. `outcome` reads what happened to a merged ticket afterwards, for the retrospective. `telemetry` sends the anonymous numbers of a merged run, off by default (see [Telemetry](#telemetry)). |
| `/ticket-retro` skill | The retrospective: every `retro.every` finished tickets it reads the run records and stage files of the window, writes a report and adjusts the project guidance, delivered as one merge commit or a PR. See [Retrospective](#retrospective). |
| Maintenance CLI (`scripts/maint.py`) | The base of the maintenance sessions (retrospective, CLAUDE.md review): due check, ticket corpus, committed log and local state of past runs, the check of a CLAUDE.md review; `launch.py --maint KIND` opens a session in its own worktree. `telemetry` sends the anonymous numbers of a closing session, off by default (see [Telemetry](#telemetry)). See [Maintenance sessions](#maintenance-sessions). |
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
    T["ticket.md<br/>(file, pasted text or Jira issue)"] --> K["Kickoff: worktree + branch<br/>KEY/slug"]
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

### With a Jira tracker

When `tracker` is set in `.claude/gated-dev-simple-workflow/config.json`, the orchestrator (never the
stage agents) uses the session's own Jira tools: it fetches the issue into
`ticket.md` at kickoff and moves it forward at fixed events.

```mermaid
flowchart LR
    TD["To Do"] -->|"kickoff<br/>assign to you"| IP["In Progress"]
    IP -->|"PR opened"| IR["In Review"]
    IR -->|"PR merged"| DN["Done"]
```

Each stage transition also posts a short `Pipeline:` comment. Statuses only
move forward, and a failed Jira call after kickoff is a warning, not a stop.

### Running many tickets: `/ticket-flow`

`/ticket-flow [PARENT]` is a driver session for a set of tickets. By default
they are the ticket files of `ticketsDir`; with a Jira tracker they are the
subtasks of one Jira parent. It reads tickets and launches sessions; all
writes stay in the launched `/ticket` sessions. The diagram shows the Jira
flow; a file flow lists its candidates with `flow.py candidates` instead.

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
4. closes as after a PR merge: Jira to Done, a notification, the worktree
   removed, the branch kept.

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
  The launched session does its own Jira assignment, transitions and comments.
  `/ticket-flow` reads Jira and launches; it never writes to an issue.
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
  shared by every worktree and never committed. Each run's own
  `state.json` stays in its worktree; the flow only reads it.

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

The maintenance sessions use `retro` (`{"enabled": true, "every": 10, "autoApply": true, "outcomeDays": 14}`),
`claudeMd` (`{"enabled": true, "everyDays": 7, "delivery": "pr", "files": null}`),
`models.retro` (`opus`) and `models.claudeMd` (`sonnet`; `haiku` is refused for
both models); see [Maintenance sessions](#maintenance-sessions). An existing
config gets these keys, sub-keys included, with their defaults.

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
[tracker](#jira), the rules run after the tracker step at each event and may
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
check; in the branch, a changed path in its `guidance/`, `maint/`, `retro/` or
`claude-md/` directory, or a change to its `config-proposals.json`, is a
critical review finding; any other file there, such as a report the ticket asks
for, is reviewed normally. Only the
[retrospective](#retrospective) writes guidance, in its own session. Format,
limits and the orchestrator side:
[`skills/ticket/references/guidance.md`](skills/ticket/references/guidance.md).

## Jira

Off by default. Without `tracker` nothing in this section applies: `ticket.md`
is the ticket and no Jira call is ever made.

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
| New Jira key without `ticket.md` (`tracker` set) | The main checkout, titled with the plain key; the session fetches the issue and writes `ticket.md`, then creates its worktree |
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

Two kinds of session work on the project as a whole instead of one ticket: a
retrospective over the finished tickets (`retro`, command `/ticket-retro`,
see [Retrospective](#retrospective)) and a [review of the project's
CLAUDE.md](#claudemd-review) (`claude-md`, command `/claude-md-review`).
Both run on `scripts/maint.py` (a deterministic due check, the tickets of a
window, a committed log and a local state of past runs) and the launcher
option:

```bash
bash <plugin>/scripts/run.sh <plugin>/scripts/maint.py due                        # one JSON line per kind
bash <plugin>/scripts/run.sh <plugin>/scripts/maint.py corpus --kind retro        # the tickets of the window
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --maint retro --dry-run   # worktree, branch, model, command
bash <plugin>/scripts/run.sh <plugin>/scripts/launch.py --maint claude-md
```

`--maint KIND` opens a new tab with the kind's command in a new worktree on
`maint/<kind>-<id>` (the next retro number, or the date) created from
`origin/<base>`, with `TICKET_FLOW_KEY=maint-<kind>` and the model of
`models.retro` or `models.claudeMd`. It is refused while a launch of the kind
is running or its PR is open, and takes no ticket key, `--all`, `--mode`,
`--resume`, `--auto-approve` or `--auto-merge`. Nothing runs by itself: the
due check is called by `/ticket` (after a merge for the retrospective, at
kickoff for the CLAUDE.md review) and `/ticket-flow` (at start, and for the
retrospective when a slot frees), or by a cloud schedule or a CI cron job.
`due --fetch` runs `git fetch origin <base>` first, so a PR merged on the
remote counts. Outside Orca and iTerm2 there is no tab to open: `/ticket-retro
--force` and `/claude-md-review --force` create the worktree themselves under
`<root>/.claude/worktrees/` and run in the same session (see the CI example in
the scheduling section of the reference). The log, the state, the due rules, every command and the
scheduling options are in `skills/ticket/references/maintenance.md`.

### Retrospective

Every `retro.every` finished tickets (default 10; a ticket is finished when its
`run.json` reached the base branch) a retrospective looks at what the runs
cost: mode raises, tier promotions, review rounds and findings, verification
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

The decisions behind each feature, and what was tried before them, are in
[docs/history.md](docs/history.md). Read it before you change the plugin.

## Requirements

`git`, and `gh` (authenticated) for the PR; `orca` when running in Orca; **Python >= 3.14** (standard library only) for the launcher, the PR watcher and the notification hook; optional `notify-send` (Linux) for notifications (silent without Python).

`scripts/run.sh` looks for the interpreter in this order and takes the first that is 3.14 or newer: `GATE_INFRA_PYTHON` (when set it is the only candidate), `<main checkout>/.gep-sw-venv/bin/python`, `python3.14`, `python3`. A Python older than 3.14 is skipped. Simplest, with [`uv`](https://docs.astral.sh/uv/) (0.8 or newer) installed:

```bash
bash <plugin>/scripts/bootstrap.sh --cwd <your project>   # creates <main checkout>/.gep-sw-venv with a managed Python 3.14
```

`/ticket`, `/ticket-flow` and `/launch` offer it themselves the first time they find no Python 3.14. The folder is git-ignored through `.git/info/exclude`, shared by every worktree of the clone, and `bootstrap.sh --force` rebuilds a broken one. Without `uv`, use one of the manual ways: `uv venv --python 3.14 ~/.venvs/gated-dev` and `export GATE_INFRA_PYTHON=~/.venvs/gated-dev/bin/python` in your shell profile; or `brew install python@3.14` or python.org.

## Install

```text
/plugin marketplace add gep/gep-claude-marketplace
/plugin install gated-dev-simple-workflow@gep-claude-marketplace
```
