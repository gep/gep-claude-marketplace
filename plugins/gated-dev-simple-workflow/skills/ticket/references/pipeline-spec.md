# Ticket pipeline: design

## 1. Goal

A developer types `/ticket <KEY>` (or "start working on ticket <KEY>"). The
ticket then runs through **kickoff → spec → (design) → plan → dev → review → complete**,
each stage in its own subagent, in its own git worktree. After the PR is open
the session watches it: new review feedback is addressed in a follow-up round
and merge conflicts with the base branch are resolved (§5a), and a merge
removes the worktree. With auto-merge (`autoMerge` or
`--auto-merge`, off by default) no PR is opened: after the review the ticket
branch is merged into the base branch it was created from, the merge commit
is pushed, and the run closes the same way (SKILL.md §9e). The pipeline works on
its own and stops for the developer only at the points in §3.

How many stages a ticket runs depends on its mode, decided once at kickoff
([modes.md](modes.md)): `heavy` runs spec → plan → dev → review, `medium`
plan → dev → review, `light` plan → dev. A ticket that changes what a user
sees can also get the optional design stage before the plan (UI/UX concepts,
one of which the developer picks at H8; SKILL.md §5a). Plan approval (H2) is a
stop in every mode, unless plan auto-approval is turned on (`autoApprovePlan`
or `--auto-approve`, off by default).

## 2. Principles

| Principle | Meaning |
| --- | --- |
| Files between stages | The ticket is `ticket.md`; context passes between stages only through files in the ticket directory and the recorded decisions. An issue tracker (Jira or GitHub, `tracker` config) is read once at kickoff into `ticket.md` and updated by the orchestrator at fixed events; stage agents never use it. |
| Project steps are additions | A project can add its own steps at fixed events (`orchestratorRules`). Tracker steps run before the project's rules at the same event. They run in the orchestrator, never in a stage agent, and cannot skip an interaction point or widen what the plan authorises. |
| Plan approval always required | No product code is written and no gated action is attempted before the plan is approved (H2): by the developer, or by auto-approval when the developer turned it on (`autoApprovePlan`, `--auto-approve`; off by default). Auto-approval falls back to asking when the plan lists gated operations, and is recorded in `decisions.md` and the PR. |
| Important decisions always escalated | At any stage, including after the plan is approved (§4). |
| Gates are separate | Approval gates are enforced by a `PreToolUse` hook (for example the `destructive-guard` plugin), not by prompt text. The pipeline treats a gate prompt or denial as a checkpoint and never works around it. It runs the same with or without a gate. |
| Project guidance on top of fixed agents | Each stage agent has a fixed part (its shipped agent file) and optional project guidance: a committed file per role under `workflowDir` ([guidance.md](guidance.md)). Guidance adds rules; the fixed part, the ticket, the approved plan and the recorded decisions win over it, and a rule that would skip a check, answer an interaction point, get around a gate, change the final line or widen the scope is ignored and named. Stage agents never write guidance. |
| One ticket per session | Parallel tickets run in separate sessions, each in its own worktree. |

## 3. Human interaction points

The **only** places the pipeline stops. Every stop is an `AskUserQuestion`
from the orchestrator, recommended option first, except H4.

| # | When | Shown | Options |
| --- | --- | --- | --- |
| H1 | Spec stage finds a blocking question (heavy only; in medium and light the planner's `NEEDS_DECISION` with `stage: plan`, asked as H3, takes this role) | Question, context, recommendation | An option or free text |
| H2 | **Plan ready (every mode; skipped only by auto-approval, see SKILL.md §6)** | Plan summary, path to `plan.md`, the gated operations table, open decisions, the mode and its reason (and a raise the planner made), the delivery (PR or auto-merge, and whether merge conflicts, of the PR or of the auto-merge, are resolved without asking) | Approve · Request changes (free text, then re-plan; the text may raise the mode, [modes.md §5](modes.md#5-raising-the-mode-d3)) · Abort |
| H3 | Any stage raises `NEEDS_DECISION` (§4) | Question, options, trade-offs, recommendation | An option or free text |
| H4 | A gated tool call | The permission prompt with the exact call and the gate's reason | Allow · Deny |
| H5 | Review loop limit (no review stage in light mode unless raised) (2 fix rounds) with critical or important findings open | Remaining findings | Accept as is · One more round · Take over manually |
| H6 | Verification still fails after 2 dev fix attempts on the top tier (§5b), or an infrastructure blocker | Failing command and output excerpt | Retry · Skip this check (listed in the PR) · Abort |
| H7 | Subagent failure (crash, empty result, missing file) after 1 automatic retry, or a scope-check failure | Error summary | Retry · Abort |
| H8 | **Design ready (optional design stage; skipped only by `design.autoApprove`, see SKILL.md §5a)** | The concepts with a one-line summary each, the recommendation and why, open questions, paths of `design.md` and the mockups | The concepts (recommended first) · Abort; free text is Revise (the designer runs again with the text) |

The question about the unanswered config proposals of the retrospective
(SKILL.md §2a, [config.md](config.md#config-proposals)) is not an H-point: it
comes before a new run starts, concerns the clone's config and not the run, and
a run that approves its own plan skips it with one line. No stage asks it.

The question about a PR merge conflict that the session does not resolve
(stage `done`, SKILL.md §9f) is a stop too and has no H number. It shows the
reason, the conflicting paths and the rounds used, and offers
**Take over manually (recommended)** · **Retry** ·
**Leave the PR as it is**. Neither `--auto-approve` nor `autoApprovePlan`
answers it. It is asked when the two sides contradict each other or the
resolution needs a decision of §4, when verification fails on the merged
result, when the worktree is in use or a git call of the resolution fails, and
at the limit of `maxConflictRounds`.

Approving the plan also authorises the run's normal actions afterwards: local
commits, pushing the ticket branch and opening the PR (and, while that PR is
open, with `resolvePrConflicts`, on by default, the merge commit that resolves
a conflict with the base branch, its push to the ticket branch and the marked
PR comment, SKILL.md §9f), or with auto-merge
the one merge commit pushed to the base branch (and a fast-forward of the
local base branch). Force pushes and other pushes to other branches are never
done; with auto-merge, a merge conflict, a failed verification of the merge
or a rejected push asks Open a PR instead · Take over manually (or Retry) · Abort. With
`autoResolveConflicts` (off by default) the orchestrator resolves a conflict
itself and asks only when both intents cannot be kept or the resolution needs
a decision of §4 (SKILL.md §9e). Rejecting the plan sends the feedback to the
planner and H2 is asked again, without a round limit.

With a `tracker`, `/ticket <KEY>` itself authorises reading the issue,
assigning it, the three forward transitions of section 4 of its reference
(`jira.md` or `github.md`) and the `Pipeline:` comments; with GitHub also
closing the issue after the merge. Reading and assigning happen before H2.
Nothing else in the tracker is ever changed.

## 4. Important decisions and `NEEDS_DECISION`

A subagent must escalate instead of choosing when a decision changes scope or
acceptance criteria, departs from the approved plan in more than a trivial
way, touches the data model or schema, security, auth, tenant isolation or
secrets, adds a dependency, service, cloud resource or recurring cost, picks
between approaches with long-term trade-offs, would leave the work partly
done, or matches a project rule (`escalationExtra`). Not escalated: naming,
file placement that follows conventions, test structure, local refactors,
fixes for review findings within the plan. When unsure, escalate.

Subagents cannot ask the developer. They save their work (commit it or write
their stage file) and end with:

```
NEEDS_DECISION
stage: spec|design|plan|dev|review
question: <one sentence>
context: <at most 5 lines>
options:
  - label: <short> | <consequence>
  - label: <short> | <consequence>
recommendation: <label> - <why>
```

The orchestrator asks H1/H3, records the answer in `state.json` and
`decisions.md`, and runs the same stage again with the answer under
`DECISIONS:`. Output with both a result and this block counts as needing a
decision. A dev question starting with `verification failed: ` is H6 (after
promotion, §5b); one starting with `tier too low: ` promotes the dev tier.
Two more prefixes belong to the preflight answers (SKILL.md section 4), and
both are asked as H1 or H3: `preflight reopened:` (the code a stage reads
contradicts a provisional answer; the new decision gets `reopens`) and
`preflight question <id>:` (a question that was left without an answer; once
answered, it leaves `state.preflightOpen`).

## 5. Stages

Every file lives in `<ticketsDir>/<KEY>/` in the ticket worktree.

Stages per mode ([modes.md §1](modes.md#1-the-modes)):

| Stage | heavy | medium | light |
| --- | --- | --- | --- |
| kickoff | yes | yes | yes |
| spec | yes | no | no |
| design | when the rules of SKILL.md §5a say so: after the spec (its `## Design` section) | when the rules say so, at kickoff | as medium, and the mode is raised to medium (R6) |
| plan | yes, from `spec.md` | yes, from `ticket.md`, writes the acceptance criteria | as medium |
| dev | yes | yes | yes |
| review | yes | yes | no, unless the mode is raised (`riskPaths` in the diff, or an explicit raise) |
| complete, done, addressing_review, merged | yes | yes | yes (addressing_review without the reviewer unless raised) |

The mode can be raised during the run, never lowered
([modes.md §5](modes.md#5-raising-the-mode-d3)).

| Stage | Who | Reads | Writes | Exit |
| --- | --- | --- | --- | --- |
| kickoff | orchestrator | `ticket.md`, config, the collected preflight result of the ticket | worktree, `state.json`, `decisions.md`, both with the preflight answers when there are some (SKILL.md section 3c) | worktree exists, setup ran |
| spec (heavy) | spec agent (read-only) | `ticket.md`, repo docs, code | `spec.md` (goal, context, in/out of scope, testable acceptance criteria, assumptions, open questions tagged blocking/non-blocking) | no blocking questions left |
| design (optional) | designer (writes only `design.md` and `design/`) | `spec.md` (heavy) or `ticket.md`, `decisions.md`, repo UI code and design docs (`design.systemDocs`) | `design.md` (context, two or three concepts, recommendation, open questions; `Chosen: <letter>` appended by the orchestrator), with `design.mockups` one static `design/concept-<letter>.html` per concept | **H8 choice** (or `design.autoApprove`); a Revise runs the designer again |
| plan | planner (read-only) | `spec.md` (heavy) or `ticket.md` (medium, light), `design.md` (when it exists, the chosen concept), `decisions.md`, repo | `plan.md` (steps with files and checks, gated operations table, verification, risks, `## Mode`; in medium and light also `## Acceptance criteria`) | **H2 approval**; then `ticket.md`, `spec.md` and `design.md` (with `design/`) when they exist, `plan.md`, `decisions.md` are committed |
| dev | `ticket-dev-godzilla` / `-workhorse` / `-pawn` (all tools), one agent per task of the plan's `## Tasks`, in order, tier per task (§5b) | `plan.md`, `spec.md` (when it exists), `decisions.md` | one commit per step (`Plan-Step: N`), `dev-report.md` (a `## Task T<n>` section per task) | steps done, verification passes (2 fix attempts, then promotion or H6) |
| review (heavy, medium) | reviewer (read-only) | diff vs base, `spec.md` (when it exists), `plan.md`, `dev-report.md` | `review.md`: critical / important / minor findings, `VERDICT: PASS|CHANGES_REQUIRED` | PASS, or H5 after 2 fix rounds |
| complete | orchestrator | `plan.md`, `review.md` (every committed round), `state.json` | `run.json` (own commit, before the push or the auto-merge), push, PR; with auto-merge a `--no-ff` merge commit (`Ticket-Merge: <KEY>`) pushed to the base branch, no PR (conflicts: asked, or resolved in that commit with `autoResolveConflicts`) | PR open, stage `done`; auto-merge: stage `merged` |
| done | orchestrator + `watch_pr.py` (background) | the PR | `watch` heartbeat in `state.json`; on a conflict `prConflicts`, a merge commit pushed to the ticket branch and a marked PR comment | feedback → `addressing_review`, merged → `merged`, closed → stop, conflict → resolved, back to the watch |
| addressing_review | orchestrator, dev (`MODE=fix-pr`), reviewer (`REVIEW_SINCE`) | PR reviews and comments | `pr-feedback-<n>.md`, `PR-Fix: <id>` commits, updated `run.json`, push, replies | back to `done` |
| merged | orchestrator | the PR, or the merge commit (auto-merge) | notification | worktree removed (branch kept) |

Read-only stages may change only the ticket directory (`<workflowDir>`, the
project guidance, is outside it like any other path); the orchestrator checks
`git status --porcelain` after them (scope check → H7). The design stage may
write only `design.md` and `design/` in it: the orchestrator fingerprints the
other files of the ticket directory before the designer runs and fails the stage
when one of them, or any path outside the directory, changed. Review fix rounds run
the dev agent with `MODE=fix-review` (critical and important only, commits
with `Review-Fix: <n>`; tier per §5b). Minor findings go into the PR. The reviewer runs on a
stronger model when the diff touches `riskPaths`; in light mode that diff
raises the run to medium, so the review runs; so does auto-merge (R5), so
nothing reaches the base branch without a review. Acceptance criteria are read
from `spec.md` when it exists, otherwise from `plan.md`.

Project guidance ([guidance.md](guidance.md)): at kickoff the orchestrator
runs `guidance.py check` on the worktree's `<workflowDir>/guidance/` when it
exists; each problem is a `guidance` warning (never a stop), and a flagged
file is not used in the run. Every stage prompt then carries
`PROJECT_GUIDANCE=<abs path>` when the file of the stage's role (`spec`,
`design`, `plan`, `dev` for every dev tier and mode, `review`) is usable; otherwise the
line is absent. The reviewer prompt carries `WORKFLOW_DIR=<workflowDir>` when
the branch changes files in its `guidance/`, `maint/`, `retro/`, `claude-md/` or
`bootstrap/` directory or its file `config-proposals.json`, and the reviewer
names each such path as a critical finding.

First-use hint: at the start of a new run (not for `--resume`, `--status` or
`--address-review`), when the worktree has no guidance directory, the
orchestrator runs `maint.py due --kind bootstrap` and, when there is also no
`bootstrap` entry in the maintenance log, prints
`No project guidance yet: run /ticket-init`
([maintenance.md](maintenance.md#bootstrap-session)). It is never a stop or a
question, starts nothing, records nothing, and a failing check prints nothing.

With a `tracker` (details in `jira.md` or `github.md`), the orchestrator runs these steps at
the stage boundaries. Each posts a `Pipeline:` comment; a failed call is a
warning and never stops the run.

| Event | Where | Comment | Transition |
| --- | --- | --- | --- |
| intake | kickoff, before the worktree | none | none; `ticket.md` is generated, the issue is assigned |
| `started` | end of kickoff | yes | to In Progress |
| `spec-done` | spec exit (heavy) | yes | none |
| `design-done` | H8 answered: a concept chosen (by the developer or by `design.autoApprove`) | yes | none |
| `plan-approved` | after H2 | yes | none |
| `dev-done` | dev exit | yes | none |
| `review-done` | review exit (not in light unless raised) | yes | none |
| `pr-opened` | PR opened or reused | yes, with the PR link | to In Review |
| `pr-feedback-addressed` | end of a round (§5a) | yes | none |
| `merged` | merge cleanup (PR merged, or auto-merge) | yes, once | to Done (GitHub: also close the issue if it is still open) |
| `aborted` | abort | yes | none |

### 5a. PR follow-up

In stage `done` the session starts `scripts/watch_pr.py` in the background.
It polls the PR with `gh` once a minute and exits on new human feedback (not
from a bot, not one of the pipeline's own replies, which carry
`<!-- gated-dev -->`, newer than `lastAddressedCommentAt`), a merge, a close,
or 5 failed polls in a row. Feedback starts a round (`--address-review` does
the same by hand): the orchestrator classifies every item as change, question
or decline in `pr-feedback-<n>.md` (asking the developer for declines,
ambiguous items and anything the escalation list of §4 covers), the dev agent
fixes the change items, the reviewer checks the new commits, then the branch is
pushed (never forced) and every item gets a marked reply. Threads are not
resolved and reviews not re-requested. A merge notifies the developer and
removes the worktree when it is clean and at the merged commit; the branch is
kept. Closing the session stops the watch; `--resume` restarts it. With a
`tracker` the issue stays In Review during feedback rounds; each round only
posts its comment.

**PR merge conflicts** (`resolvePrConflicts`, on by default; SKILL.md §9f).
The watcher also ends with `conflict` when GitHub reports the open PR as
`CONFLICTING` (`UNKNOWN` is not a conflict); in one poll the order is merged,
closed, conflict, feedback. A conflict is reported once per base head (the
commit at the tip of the base branch), so a base head that was handled,
whatever the answer, does not wake the session again. The orchestrator
resolves it itself, by the rules of §9e: a `--no-ff` merge of `origin/<base>`
into the ticket branch (never a rebase), built on a detached HEAD, then the
plan's verification, a plain push of the ticket branch, one marked PR comment
and back to the watch. At most `maxConflictRounds` (default 5) resolved rounds
per PR: the next conflict is not resolved but asked, as is one that cannot be
resolved by the rules or fails verification (the question of §3); then
nothing is pushed. It is the same in every mode: light mode resolves without asking
too, with the verification as the only check (no review stage runs over a
resolution). With `resolvePrConflicts: false` the watcher is started with
`--no-conflicts` and reports none. A tracker gets nothing.

### 5b. Dev tiers

Three dev agents share one contract and differ in weight: `ticket-dev-godzilla`
(opus, heavy), `ticket-dev-workhorse` (sonnet, normal), `ticket-dev-pawn`
(haiku, mechanical steps spelled out in the plan). The planner advises in a
`## Dev tier` section of `plan.md` and a `Tier:` line per task of `## Tasks`. The orchestrator decides at H2, shows the
choice in the H2 summary and records it in `state.json` (`devTier`,
`devTierReason`). Rules, in order:

1. config `devTier` other than `auto` wins;
2. a tier the developer names in the H2 free text wins;
3. never `pawn` when the plan has gated operations, the diff will touch
   `riskPaths`, or a step is marked as a risk;
4. otherwise the planner's tier; without one, `workhorse`.

The mode ([modes.md](modes.md)) then bounds the tier of every dev run:
heavy → at least `workhorse`, light → at most `workhorse` (a light plan that
needs `godzilla` raises the mode instead). Promotion is not bounded by the
mode.

| Dev run | Tier |
| --- | --- |
| `MODE=implement` | the task's tier (`taskTiers`), `devTier` without tasks |
| `MODE=fix-review`, round 1 | `devTier` |
| `MODE=fix-review`, round 2 and later | one tier up |
| `MODE=fix-pr` | per round from `pr-feedback-<n>.md`: `pawn` when every `change` item is mechanical, else `devTier`; at least `workhorse` when an item touches `riskPaths` |

Models come from `models.devGodzilla` / `devWorkhorse` / `devPawn`
(defaults `opus` / `sonnet` / `haiku`), the fixed tier from `devTier`.

A tier out of its depth is promoted automatically, all the way up (`pawn` →
`workhorse` → `godzilla`), at most once per tier, in every dev run
(`implement`, `fix-review`, `fix-pr`), before the developer is asked:

| Agent result | Action |
| --- | --- |
| `NEEDS_DECISION` with `tier too low: <reason>` | Re-run the stage one tier up; no H-point |
| `tier too low:` from `godzilla` | H3 |
| `verification failed: ...` from `pawn` or `workhorse` (also after a promotion) | Re-run one tier up, continuing from the committed trailers |
| `verification failed: ...` from `godzilla` | H6 |
| Any other `NEEDS_DECISION` | H3; the tier does not change |
| Crash, no marker | 1 retry on the same tier, then H7 |

Each promotion is appended to `state.devTierHistory` and to `state.warnings`
with `stage: "dev-tier"`; the PR lists it nowhere under "Skipped checks".

## 6. Hosts

| Host | Detected by | Worktree created with | Removed with |
| --- | --- | --- | --- |
| Orca | `TERM_PROGRAM=Orca`, or `ORCA_TERMINAL_HANDLE` without `TERM_PROGRAM=iTerm.app`, and the repo is registered in Orca (`orca repo show --repo path:<root>`) | `orca worktree create --repo path:<root> ... --json` | `orca worktree rm`, from a terminal in the main checkout's workspace when Orca refuses to stop the calling terminal (`caller_terminal_in_target_workspace`) |
| iTerm2 | `TERM_PROGRAM=iTerm.app` or `ITERM_SESSION_ID` | `git worktree add --no-track -b` | `git worktree remove` |
| other | anything else (including Orca with an unregistered repo) | `git worktree add --no-track -b` | `git worktree remove` |

A session that already runs in a linked worktree (opened by a launcher or by
Orca) adopts it instead of creating one, when its branch is the ticket's or is
clean, unused and behind the base. A run started from any other checkout
adopts an existing worktree whose branch is the ticket's (`<KEY>/*`) as well,
so a key never gets a second worktree. Sessions started by hand get a `/rename`
hint; launched sessions carry `TICKET_FLOW_KEY` and are already named.

## 7. State and resume

`state.json` (ignored through `.git/info/exclude`, never committed):

```json
{
  "ticket": "PROJ-1",
  "title": "Export reports as CSV",
  "baseBranch": "main",
  "baseRef": "origin/main",
  "branch": "PROJ-1/export-reports-as-csv",
  "worktree": "/abs/repo/.claude/worktrees/proj-1-export-reports-as-csv",
  "host": "orca | iterm | plain",
  "stage": "spec | design | awaiting_design_choice | plan | awaiting_plan_approval | dev | review | complete | done | addressing_review | merged | aborted",
  "mode": "heavy | medium | light",
  "modeReason": "light: one area (apps/web copy), clear result, one file",
  "startedAt": "ISO-8601 (kickoff)",
  "guidanceCommit": "sha | null",
  "guidanceFiles": ["plan.md"],
  "stageRuns": [{ "stage": "spec | design | plan | dev | fix-review | fix-pr | review", "startedAt": "ISO-8601", "finishedAt": "ISO-8601", "model": "sonnet", "tier": "godzilla | workhorse | pawn | null", "tokens": { "input": 1200, "output": 340 } }],
  "modeHistory": [{ "from": "light", "to": "medium", "by": "planner | design | developer | riskPaths | autoMerge", "stage": "awaiting_plan_approval | design", "reason": "...", "at": "ISO-8601" }],
  "abortedFrom": "dev",
  "reviewRound": 0,
  "design": { "needed": true, "reason": "adds a settings screen", "by": "frontMatter | config | spec | kickoff | fallback", "concept": "A | B | C | null", "revisions": 0, "autoApproved": false },
  "devTier": "godzilla | workhorse | pawn",
  "devTierReason": "planner: 6 steps, one schema change already decided",
  "devTierHistory": [{ "from": "pawn", "to": "workhorse", "reason": "tier too low: step 3 needs a choice", "stage": "dev", "at": "ISO-8601" }],
  "decisions": [{ "stage": "plan", "question": "...", "answer": "...", "at": "ISO-8601" }, { "stage": "preflight", "question": "...", "answer": "...", "at": "ISO-8601", "provisional": false }, { "stage": "dev", "question": "preflight reopened: ...", "answer": "...", "at": "ISO-8601", "reopens": "the question of the preflight entry" }],
  "preflightOpen": [{ "id": "q1", "question": "...", "context": "...", "options": [{ "label": "...", "consequence": "..." }], "recommendation": "...", "blocking": true }],
  "warnings": [{ "stage": "dev | dev-tier | guidance | preflight | telemetry", "command": "...", "reason": "...", "file": "docs/workflow/guidance/plan.md (guidance only)", "at": "ISO-8601" }],
  "prUrl": null,
  "autoMerge": false,
  "autoMergeSource": "--auto-merge | config | null",
  "merge": { "commit": "sha", "branchHead": "sha", "base": "main", "at": "ISO-8601", "conflictsResolved": ["docs/index.md"] },
  "lastAddressedCommentAt": "ISO-8601 (newest PR feedback handled)",
  "prConflicts": {
    "handledBaseHead": "sha | null",
    "rounds": [{ "base": "main", "baseHead": "sha", "commit": "sha", "paths": ["docs/index.md"], "at": "ISO-8601" }],
    "current": { "status": "resolving | asking | manual", "baseHead": "sha", "commit": "sha, set just before the push", "at": "ISO-8601" }
  },
  "watch": { "pid": 123, "startedAt": "ISO-8601", "heartbeatAt": "ISO-8601" },
  "tracker": { "type": "jira", "site": "...", "url": "...", "status": "In Review", "statusAt": "ISO-8601", "pending": [] },
  "updatedAt": "ISO-8601"
}
```

A decision with `stage: "preflight"` is an answer the developer gave in the
requirements pass of `/ticket-flow`, taken over at kickoff (SKILL.md section
3c); `at` is the time of that answer. `reopens` is on a decision that answers a
reopened preflight answer and repeats the question of that entry.
`preflightOpen` holds the questions of the pass that had no answer. The key
`preflightOpen` is absent without open questions, an entry is removed when it
is answered, and every write of `state.json` keeps it, so a resumed run still
has it. A warning with `stage: "preflight"` says why nothing was taken over.

`startedAt` is the kickoff time (UTC). `guidanceCommit` is the last commit that
changed `<workflowDir>/guidance/` in the worktree at kickoff (`null` when there
is none). `guidanceFiles` lists the guidance files passed to a stage agent
(`plan.md`, ...). A state without them counts as `startedAt: null`,
`guidanceCommit: null` and `guidanceFiles: []`.

`stageRuns` has one entry per spawn of a stage agent, appended by the
orchestrator (SKILL.md section 4, **Stage runs**): `stage` (`dev` is
`MODE=implement`; `fix-review` and `fix-pr` are the other dev modes), the
`startedAt` of the Agent call and `finishedAt`, the time the agent's result
arrived (for a background agent the completion notification), the `model`
passed, the dev `tier` (`null` for the other stages) and `tokens` (`null`
unless the Agent result or the completion notification reports input and output
counts separately). No `round` is recorded; the
run record derives it. A state without `stageRuns`, or with one that is not a
list, counts as `[]`.

`design` exists only once the design question is settled for the run (a rule
said yes, or front matter or config said no); a state without it means no
design stage ran, and leaves the post-plan fallback open (SKILL.md §5a).
`concept` is `null` until H8 is answered, `revisions` counts the Revise
rounds and `autoApproved` is true when `design.autoApprove` chose the concept.

`tracker` exists only when a tracker is configured; every writer of
`state.json` keeps it, as it keeps `watch`. `mode`, `modeReason` and
`modeHistory` are described in [modes.md §9](modes.md#9-records); a state
without `mode` counts as `heavy`. `merge.conflictsResolved` exists only when
the auto-merge resolved conflicts.

With a GitHub tracker, `tracker` is
`{ "type": "github", "host": "github.com", "repo": "owner/repo", "url": "...", "status": "In review", "statusAt": "ISO-8601", "pending": [] }`:
`host` and `repo` (the repository of `origin`) instead of `site`, and `status` is `null`
where the issue has no native status.

`prConflicts` is written only by the orchestrator (SKILL.md §9f); the watcher
reads `handledBaseHead` and `/ticket-flow` reads `current`. Absent means
nothing handled, no rounds and nothing open. The rounds used are the entries
of `rounds`, and `current` is `null` when no conflict is open.

`--resume` re-enters the recorded stage from its start, with the recorded
mode (a `--mode` that differs is refused). Stages are safe to run
again: they overwrite their own file, and dev skips steps whose `Plan-Step: N`
commit already exists. In stage `done` it restarts the PR watch, in
`addressing_review` the feedback round, in `merged` the cleanup. Only the
watcher writes `watch`. Abort keeps the worktree and branch. With
`prConflicts.current.status` `resolving`, stage `done` first drops the
session's own unpushed merge and starts it again (or records the round when
the push already happened), without a question. A merge in progress on the
ticket branch itself is the developer's and is never aborted without asking.

### Run record (`run.json`)

`<ticketsDir>/<KEY>/run.json` is committed (state.json is not) and is written
only by the orchestrator, in stage `complete` and after each PR feedback round,
with `scripts/run_record.py write --state <TICKET_DIR>/state.json`. Shape (keys
in this order; `version` is 2):

```json
{
  "version": 2,
  "ticket": "PROJ-1",
  "title": "Export reports as CSV",
  "baseBranch": "main",
  "startedAt": "2026-12-01T10:00:00Z",
  "completedAt": "2026-12-01T12:30:00Z",
  "mode": "heavy",
  "modeHistory": [{ "from": "light", "to": "medium", "by": "planner | design", "stage": "awaiting_plan_approval | design", "reason": "..." }],
  "planAutoApproved": false,
  "design": { "ran": true, "concept": "A", "revisions": 0, "autoApproved": false },
  "delivery": "pr",
  "devTier": "workhorse",
  "tasks": [{ "task": "T1", "tier": "pawn" }],
  "devTierHistory": [{ "from": "pawn", "to": "workhorse", "stage": "dev", "task": "T1", "reason": "..." }],
  "reviewRounds": 1,
  "findings": [{ "round": 1, "critical": 0, "important": 1, "minor": 2, "verdict": "PASS" }],
  "decisions": { "count": 2, "byStage": { "plan": 2 } },
  "preflight": { "seeded": 3, "provisional": 1, "reopened": 0 },
  "warnings": [{ "stage": "dev", "command": "...", "reason": "...", "file": "..." }],
  "prFeedbackRounds": 0,
  "stages": [{ "stage": "dev", "round": 1, "startedAt": "2026-12-01T10:20:00Z", "finishedAt": "2026-12-01T11:05:00Z", "model": "sonnet", "tier": "workhorse", "tokens": { "input": 1200, "output": 340 } }],
  "guidance": { "commit": null, "files": [], "applied": { "dev": ["G-dev-2"] } },
  "pluginVersion": "1.3.0"
}
```

Sources: `mode`, `modeHistory`, `devTier`, `devTierHistory`, `decisions`,
`warnings`, `startedAt` and the guidance fields come from `state.json`;
`planAutoApproved` is `state.planAutoApproved`; `design` comes from
`state.design`: `ran` is true when the design stage ran and a concept was chosen
(`concept` is its letter, else `null`), `revisions` counts the Revise rounds at
the design choice and `autoApproved` is true when it was approved without
asking; a run without `state.design` records `{ "ran": false, "concept": null,
"revisions": 0, "autoApproved": false }`, and a record without the `design` key
(written before it existed) is still valid and reads as that default;
`delivery` is `merge` when
`state.autoMerge` is true, else `pr`; `tasks` come from `taskTiers` in natural
task order; `findings` and `reviewRounds` come from the git history of
`review.md` in `<baseRef>..HEAD` (one entry per commit that adds or changes it,
counts of the `## Critical`, `## Important` and `## Minor` bullets and the
final `VERDICT:`); `prFeedbackRounds` counts the tracked `pr-feedback-<n>.md`
files; `pluginVersion` is the version of the plugin manifest.

`preflight` comes from `state.decisions` too: `seeded` counts the entries with
`stage: "preflight"`, `provisional` those of them with `provisional: true`, and
`reopened` the distinct questions of seeded entries that the `reopens` of
another entry names. A seeded entry is not counted in `decisions`, which counts
the other entries, one with `reopens` under its own stage. A run without seeded
entries records three zeros, and a record without the `preflight` key (written
before it existed) is still valid and reads as three zeros.

`stages` comes from `state.stageRuns`, cleaned by the writer and never
computed: an entry that is not an object, has an unknown `stage`, a missing or
unparsable time, or `finishedAt` before `startedAt` is dropped; times are
normalised to UTC (`YYYY-MM-DDTHH:MM:SSZ`); entries are sorted by `startedAt`;
`round` is the place of the entry among the runs of the same `stage` in that
order (a `round` in the state is ignored); `model` is a non-empty string or
`null`; `tier` is kept only for the dev stages (`dev`, `fix-review`, `fix-pr`)
and only when it is a tier, else `null`; `tokens` is `{input, output}` when both
are non-negative integers, otherwise `null`. `guidance.applied` comes from the
`## Guidance applied` sections of `spec.md`, `design.md`, `plan.md`,
`dev-report.md` and `review.md` as committed at HEAD, plus every committed round
of `review.md`: by role (`spec`, `design`, `plan`, `dev`, `review`), the ids
`G-<role>-<n>` found there, unique and sorted, roles without ids left out
(`{}` when none). An uncommitted stage file is not read.

Left out: `worktree`, `host`, `watch`, `tracker`, `merge`, `prUrl`, the
decision texts and every `at` timestamp. Every string is scrubbed: the
worktree path becomes repo-relative, the home directory becomes `~`, any other
absolute path becomes `<path>`.

Idempotence: the writer compares the new record with the existing file as
parsed data, ignoring `completedAt`. Equal: the file is not touched (outcome
`unchanged`, no commit). Different, missing or unreadable: it is written with
`completedAt` set to now (outcome `written`). A writer failure is a
`run-record` warning, not a stop. Later tools read the file through
`RunRecord`, which reads versions 1 and 2 and rejects any other version and any
unknown key. A version 1 record (written before `stages` and `guidance.applied`
existed) reads as `stages: []` and `guidance.applied: {}`; it has no `stages`
and no `applied` key, and a version 1 record that has one is rejected. A
version 2 record has both keys.

Outcome after the merge: `run_record.py outcome` (`--key KEY [--days N] [--cwd DIR]`;
read-only, started by the retrospective, never written to `run.json`) prints
one JSON line `{"reverted": bool, "followUpFixes": int, "ciFailedAfterMerge":
bool | null}` for a ticket already merged into `origin/<base>`. The merge is the
newest first-parent commit with the `Ticket-Merge:` trailer naming the key, else the
newest first-parent commit that adds `<ticketsDir>/<KEY>/run.json` (a PR merge
or a squash). The period is `--days`, else `retro.outcomeDays` (default 14), from
the merge time. `reverted` is true when a commit in the period names the merge
commit in a revert message; `followUpFixes` counts the later non-merge commits
of the period, not reverts of the merge, that touch a file of the merge and
whose subject starts with `fix` or whose message names the key (an indicator,
not proof); `ciFailedAfterMerge` is true when a `gh` CI run on the merge commit
or a later first-parent commit of the period failed, false when runs exist and
none failed, `null` when there are none or `gh` is missing or fails (the
command then prints one `warning:` line on stderr and still exits 0). No merge
of the key, or a usage error, exits 2.

### Telemetry

Off by default (config key `telemetry`, [config.md](config.md#telemetry)). When
a run reaches `merged` (SKILL.md section 9d) the orchestrator runs
`run_record.py telemetry --key <KEY> --cwd <root>`, which sends one anonymous
event built from the committed `run.json` to the configured collector, at most
once per run, and does nothing while telemetry is off. A failed send adds one
`{ "stage": "telemetry", "command", "reason", "at" }` entry to
`state.warnings`, without the key or the body; the command writes it itself, and
the orchestrator adds it only when the command could not run. It is never a
stop or a stage change and is left out of the PR body's `## Skipped checks`.
`--dry-run` prints the body and writes nothing. `run.json` is unchanged: no new
key, and nothing about the send is recorded in it.

## 8. Not in this version

- Running without a developer present, or in CI.
- Trackers other than Jira and GitHub.
