# Maintenance sessions: due check, corpus, launch and log

The shared base of the project maintenance sessions: the retrospective over
finished tickets, the review of the project's CLAUDE.md and the cold-start
bootstrap of a new project. This file covers
what the kinds need (a deterministic **due check**, the **ticket corpus** of a
window, a committed **log** and a local **state** of past runs, the
**launcher** that opens a session in its own worktree, and the config keys)
and, in [The CLAUDE.md review](#the-claudemd-review), what the `claude-md` kind
does, in [the retrospective session](#retrospective-session) what the
`retro` kind does, and in [the bootstrap session](#bootstrap-session) what the
`bootstrap` kind does. [The audit](#the-audit) says which
steps of the pipeline changed something lately. Nothing here runs by
itself: [Scheduling](#scheduling) says what starts a session. The
deterministic part is `scripts/maint.py` and `scripts/gated_dev/maint/`; the
launch is `launch.py --maint KIND`. The stage agents never read this file.
Settings: the `retro`, `claudeMd` and `bootstrap` keys in [config.md](config.md#maintenance).

## Kinds

One class (`MaintKinds`) holds the settings of every kind, so a later kind or
command changes one table.

| Kind | Session command | Model key | Config key | Log key | Branch id | Window |
| --- | --- | --- | --- | --- | --- | --- |
| `retro` | `/ticket-retro` | `models.retro` (`opus`) | `retro` | `retro` | next number of the log (`maint/retro-3`) | tickets completed since the last run |
| `claude-md` | `/claude-md-review` | `models.claudeMd` (`sonnet`) | `claudeMd` | `claudeMd` | UTC date (`maint/claude-md-2026-11-22`) | the last `everyDays` days, or since the last run when that is longer |
| `bootstrap` | `/ticket-init` | `models.bootstrap` (`opus`) | `bootstrap` | `bootstrap` | UTC date (`maint/bootstrap-2026-12-22`) | none: it runs once per project |

`/ticket-retro` (see [the retrospective session](#retrospective-session)),
`/claude-md-review` (see [The CLAUDE.md review](#the-claudemd-review)) and
`/ticket-init` (see [the bootstrap session](#bootstrap-session)) run on the
same base. An unknown kind is a usage error.

## The committed log

`<workflowDir>/maint/log.json` is committed and shared by every clone. It
records what each delivered run covered:

```json
{
  "version": 1,
  "retro": [
    { "n": 1, "at": "2026-11-22T09:00:00Z", "baseCommit": "4f1c2ab", "tickets": ["PROJ-1", "PROJ-2"], "report": "docs/workflow/retro/retro-1.md" }
  ],
  "claudeMd": [
    { "at": "2026-11-22T09:30:00Z", "baseCommit": "4f1c2ab", "changed": ["CLAUDE.md"], "report": "docs/workflow/claude-md/2026-11-22.md" }
  ],
  "bootstrap": [
    { "at": "2026-11-20T08:00:00Z", "baseCommit": "9d0e1f2", "report": "docs/workflow/bootstrap/report.md" }
  ],
  "pluginFeedback": [
    { "slug": "review/repeated-finding", "url": "https://github.com/acme/web/issues/12", "at": "2026-11-23T10:00:00Z" }
  ]
}
```

- Every entry of a kind has `at` (ISO 8601), `baseCommit` (the head of
  `origin/<base>` when the run started, 7 to 40 hex characters) and `report` (a
  repo-relative path). A `retro` entry also has `n` (integer, 1 or more) and `tickets`; a
  `claudeMd` entry also has `changed`. A `bootstrap` entry has no other field.
- `pluginFeedback` belongs to no kind: one entry `{slug, url, at}` per note
  about the plugin that was sent ([Retrospective session](#retrospective-session));
  `url` is the issue's URL, also for a comment. `feedback.py` reads these records
  from the worktree, from `origin/<base>` and from the heads of the
  `maint/retro-*` and `maint/feedback-*` branches, local and fetched ones of
  `origin`, so a record in an open PR counts.
- **Written by `maint.py record` and, for the `pluginFeedback` records, by
  `feedback.py send`, both only in a maintenance worktree** (`record`: a branch
  `maint/<kind>-*`; `send`: `maint/retro-*` or `maint/feedback-*`); the session
  commits the file with its result.
- **Read from `origin/<base>`** by `due`, `corpus` and `status`
  (`git show`), so every worktree gives the same answer, whatever it has checked
  out. `record` reads and writes the file in the current worktree. The caller
  runs `git fetch origin <base>` first when it wants the newest answer.
- A missing file is an empty log. Invalid JSON, a value that is not an object,
  a `version` other than 1, a list that is not a list or an entry with a missing
  or wrongly typed field is an error that names the file; the file is never
  replaced by an empty one.

## The local state

`$(git rev-parse --git-common-dir)/gated-dev/maint/state.json`, never
committed and shared by every worktree of the clone, next to the lock file
`state.lock`:

```json
{
  "version": 1,
  "updatedAt": "2026-11-22T09:31:00Z",
  "kinds": {
    "retro": {
      "launch": { "launchedAt": "...", "branch": "maint/retro-2", "worktree": "...", "baseCommit": "4f1c2ab..." },
      "finished": { "finishedAt": "...", "baseCommit": "4f1c2ab...", "outcome": "delivered" },
      "covered": { "finishedAt": "...", "baseCommit": "4f1c2ab..." },
      "prUrl": "https://example.com/acme/my-app/pull/7"
    }
  }
}
```

- `launch` is the last launch, `finished` the last run that ended with any
  outcome (`delivered`, `no-change`, `failed`), `covered` the last run with
  outcome `delivered` or `no-change`. **A `failed` run does not move the
  window**: the next due check counts from `covered`, so the failed work is
  covered by the next run.
- `prUrl` is the PR of the current run (`maint.py pr`); a new launch clears it.
- Writes are atomic (a temp file, then replace) under a lock file that holds the
  pid of its owner. A lock whose pid is dead is taken over; a live one stops
  the command with a message naming the pid. The same class
  (`LockedStateFile`) serves the flow state of `/ticket-flow`.
- A launch is **running** until a run finishes at or after it. A launch older
  than **48 hours** (a constant, not configurable) is *stale*: it no longer
  blocks, and `due` and `status` report it as `staleLaunch`.

## Due rules

`maint.py due` is read-only. For each kind:

1. `enabled: false` is never due (the reason says so); neither git nor `gh` is
   asked. `bootstrap` has no `enabled` setting.
2. A kind is not due while a launch of it is running (reason `running`) or its
   recorded PR is open (reason `pr-open`; `gh pr view <url> --json state`). When
   `gh` cannot answer, the PR does not block and one warning line goes to
   stderr, so a missing `gh` never keeps a kind blocked.
3. `retro`: due when at least `retro.every` tickets were completed since the
   window start. The first retrospective comes sooner: while the log has no
   `retro` entry the threshold is `retro.firstAfter` (3 by default), applied as
   it is, also when it is larger than `every`. Only the committed log counts
   here: a `no-change` run in the local state moves the window start, not the
   threshold. The report has `every`, and `needed`, the threshold applied.
   A ticket is completed when its
   `<ticketsDir>/<KEY>/run.json` was **added** to `origin/<base>` (a ticket
   directory without `run.json` does not count, and a later change of the file
   does not count it again). The window starts at the later of the log's last
   `baseCommit` and the state's `covered.baseCommit`; with neither, the whole
   history counts. A start commit that git does not know is an error, never a
   silent full count.
   With `--fetch` the check first runs `git fetch origin <base>`, so a ticket
   merged on the remote since the last fetch counts (see the command table).
4. `claude-md`: due when there is no run, or the last run is at least
   `claudeMd.everyDays` days old. The last run is the later of the log's last
   `at` and the state's `covered.finishedAt`, so a `no-change` run counts.
5. `bootstrap`: due while the log on `origin/<base>` has no `bootstrap` entry;
   the reason is `no run yet`, or `already ran on <at> (<report>)`. The state's
   `covered` does not count, so a run that was delivered to a PR counts once
   the PR is merged (until then rule 2 blocks). A PR closed without a merge
   does not block a new run. The report always has `lastAt` and `report` (of
   the last log entry, or `null`) and `guidanceDir`, whether
   `<workflowDir>/guidance/` has a file on `origin/<base>`, also when rule 2
   blocks.

## The corpus

`maint.py corpus --kind KIND` prints one JSON document with the tickets of the
window: `kind`, `baseRef` (`origin/<base>`), `to` (the commit read), `from`
(`retro`) or `since` (`claude-md`) and `tickets`, each
`{key, commit, committedAt, files}`. `commit` is the commit that added the
ticket's `run.json`; `files` are the repo-relative paths that exist on the base
branch among `ticket.md`, `spec.md`, `design.md`, `plan.md`, `decisions.md`,
`dev-report.md`, `review.md`, `pr-feedback-*.md` and `run.json`, sorted. Tickets
come oldest first, one entry per key. Everything is read from git objects of
`origin/<base>` (`git log`, `git ls-tree`, `git show`), never the working tree,
so the result is the same from any branch and when the files are not checked
out. The window is the one `due` uses; `--from SHA` (retro only) and `--to SHA`
override its ends, and `--from` must be an ancestor of `--to`. For `claude-md`
the window is the last `everyDays` days, or since the last run when that is
longer. `bootstrap` has no ticket window, so `corpus --kind bootstrap` is a
usage error.

## `maint.py`

Started as `bash scripts/run.sh scripts/maint.py <command> [options]` (plugin
root), from any directory inside the repository (`--cwd DIR` picks one). JSON
lines on stdout (`audit` prints a Markdown table instead), diagnostics on
stderr. Exit 0; exit 1 with
`{"outcome": "error", "message": ...}` (invalid log, unknown commit, busy
lock, git failure); exit 2 with `{"outcome": "usage", "message": ...}` (no or
unknown command, unknown kind, missing or inapplicable option, bad value).

| Command | Does | Output |
| --- | --- | --- |
| `due [--kind K] [--fetch]` | The due check; one line per kind, or the one named. `--fetch` (`due` only; any other command with it is a usage error) runs `git fetch origin <base>` first, so a PR merged on the remote counts; a failed fetch prints one `warning:` line on stderr and the check goes on with the local copy. | `kind`, `due`, `reason`, `enabled`, `running`, `prOpen`; `retro` adds `tickets`, `every`, `needed`, `since`; `claude-md` adds `lastAt`, `ageDays`, `everyDays`; `bootstrap` adds `lastAt`, `report`, `guidanceDir`; `staleLaunch` when a launch is stale. |
| `corpus --kind K [--from SHA] [--to SHA]` | The tickets of the window. `--kind bootstrap` is a usage error (`corpus: the bootstrap kind has no ticket window`). | One document, see above. |
| `record --kind K --report PATH [--tickets K1,K2] [--n N] [--changed P1,P2 \| --report-only] [--base-commit SHA]` | Appends the run to the log in the current worktree and marks it `delivered` in the state. `retro` needs `--tickets`, `claude-md` needs `--changed` or, for a review that changed no CLAUDE.md, `--report-only` (the entry gets `changed: []`; the two exclude each other and `--report-only` is for `claude-md` only), `bootstrap` takes only `--report`; `n` defaults to the last `n` plus one; `--report` is relative and inside the repo. `baseCommit` is `--base-commit`, else the running launch's, else the head of `origin/<base>`. Refuses outside a `maint/<kind>-*` branch. | `command`, `kind`, `outcome`, `log` (the file), `entry`. |
| `finish --kind K --outcome no-change\|failed [--base-commit SHA]` | Ends a run in the local state only; the log is never touched. `delivered` is only set by `record`. | `command`, `kind`, `outcome`, `baseCommit`. |
| `pr --kind K --url URL` | Remembers the PR of the current run (the entry must be committed before the PR exists, so `record` cannot take the URL). | `command`, `kind`, `prUrl`. |
| `check-claude-md [--report PATH] [--budget N] [--base-commit SHA]` | The deterministic check of a CLAUDE.md review, see [The CLAUDE.md review](#the-claudemd-review). Exit 0 for `ok`, 1 for `rejected` or an error. | One document: `outcome` (`ok`, `rejected`), `baseRef`, `baseCommit`, `budget`, `targets`, `missingTargets`, `changed`, `changedTargets`, `problems` (`file`, `reason`, `detail`), `report` (`path`, `missingSections`) and `prBody`. |
| `status` | One line per kind. | `kind`, `enabled`, `log` (last entry), `state` (`launch`, `finished`, `covered`, `prUrl`), `running`, `staleLaunch`, `prOpen`. |
| `audit [--window N]` | What each stage, mode and tier of the finished tickets changed, see [The audit](#the-audit). `N` is a positive integer (default 10). | A Markdown table, not JSON. Errors are JSON as for every command. |
| `merged-prs` | The last `bootstrap.prs` (30) merged pull requests of `<base>` with their review comments, for the bootstrap; there is no flag for the number. It asks `gh pr list` (which picks the most recently created ones) and then, per PR, the inline comments. Empty comments and the pipeline's own replies are dropped, each text is cut at 2000 characters with a marker, and no author name is taken, only the association with the repository. It never fails because of `gh`: without a working `gh` it prints `available: false` with `prs: []` and one `warning:` line; when only the inline comments fail it keeps the PRs, stops asking and prints one `warning:` line. It writes nothing. | One document: `available`, `baseRef`, `limit`, `prs` (newest merge first; `number`, `title`, `url`, `mergedAt`, `body`, `comments` of `kind`, `state`, `association`, `path`, `body`). |
| `config-proposal [--proposal FILE [--apply KEY,KEY]]` | The keys a bootstrap may propose (`setupCommand`, `formatCommand`, `riskPaths`, `modeRules`, `design.paths`) next to the values `FILE` proposes (`{"<key>": {"value", "evidence"}}`). A list proposal only adds to the current list. The two commands must be one printable line with a repository path as evidence and no pull request. `--apply` writes the named keys that differ into the config of the main checkout and keeps every other value; without it, when no named key differs, or on any error, the file is not touched (an invalid proposal, an unknown key or a key that is not proposed is exit 1). | One document: `config` (the file), `keys` (`key`, `current`, `proposed`, `added`, `evidence`, `changed`), `applied`. |
| `telemetry --kind K --outcome delivered\|no-change\|failed [--delivery pr\|merge] --corpus FILE --base-commit SHA` | Sends the anonymous event of the closing session, once, to the collector of the `telemetry` config ([config.md](config.md#telemetry)); does nothing while telemetry is off. `delivered` needs `--delivery`. A failed send is one `warning:` line and exit 0. Exit 1 outside a `maint/<kind>-*` worktree or for an unknown commit. | `command`, `kind`, `outcome` (`sent`, `skipped`, `failed`), `reason`. |

`due`, `corpus`, `status`, `audit`, `check-claude-md` and `merged-prs` write nothing, not even the config file,
and neither does `config-proposal` without `--apply`;
`record`, `finish` and `pr` first complete the config like the launcher does.
`telemetry` never touches the config; while telemetry is on it writes only its
sent mark and, at the first send, the install id.

## The audit

`maint.py audit [--window N]` says which steps of the pipeline changed nothing
lately. It reads the `run.json` of every finished ticket on `origin/<base>`
(and `design.md` for a ticket whose design stage ran), never the working tree,
and writes nothing: no log, no state, no config. It switches nothing off. A
record it cannot read is skipped with one `warning:` line on stderr.

It prints one row per stage, mode and tier that any ticket used:

| Column | Holds |
| --- | --- |
| Step | `stage <name>`, `mode <name>` or `tier <name>` |
| Runs | stage runs; for a mode, the tickets that were in it; for a tier, the dev-stage runs on it |
| Time | the sum of the stage run times, `<h>h <mm>m` |
| Tokens in / out | the sum of the recorded tokens |
| Changed | what the step changed, `-` when not measured |
| Result | see below |

The time and tokens of a raised ticket count for the mode it ended in; an
earlier mode gets 0.

**The window.** Per step, the audit takes the newest tickets that ran it until
they hold `N` runs, and the row covers those tickets only. So a step that
stopped changing anything is found, even if it did something long ago.
`no-effect` needs at least `N` runs.

**What counts as a change:**

| Step | Changed | Counted |
| --- | --- | --- |
| `stage spec` | `decisions` | decisions raised in the spec stage |
| `stage design` | `other concept`, `revisions` | a chosen concept other than the recommendation in `design.md`; Revise rounds |
| `stage review` | `critical`, `important`, `minor`, `rounds` | findings by severity over all rounds; `rounds` is printed and never counts as a change |
| `stage plan`, `dev`, `fix-review`, `fix-pr` | `-` | not measured |
| `mode <m>` | `raised from`, `raised to` | raises out of and into the mode |
| `tier <t>` | `promoted from`, `promoted to`, `demoted from`, `demoted to` | tier moves, with `pawn` below `workhorse` below `godzilla` |

**Results**, the first that applies:

| Result | Means |
| --- | --- |
| `not measured` | the step has no measure |
| `changed` | something above 0 |
| `unknown` | a record in the window does not say: a version 1 record, a review file that could not be read, or a design without a readable recommendation |
| `too few runs` | fewer than `N` runs |
| `no-effect` | at least `N` runs and nothing changed |

For a mode or tier, `no-effect` means it was never raised or promoted (or
demoted): the choice was never corrected. It does not say that the mode or tier
is useless.

**Version 1 records** (and records without stage runs) do not say how often a
stage or tier ran or what it cost. Their decisions, findings, raises and tier
moves count; runs, time and tokens print `unknown` (or `<number> + unknown`
next to known ones), and a step whose window holds such a record is never
`no-effect`. Missing data never counts as zero.

## Launch

```bash
bash scripts/run.sh scripts/launch.py --maint retro --dry-run
bash scripts/run.sh scripts/launch.py --maint claude-md --no-remote-control
bash scripts/run.sh scripts/launch.py --maint bootstrap --dry-run
```

`launch.py --maint KIND [--dry-run] [--[no-]remote-control] [--cwd DIR]` opens a
session of the kind in a new Orca or iTerm2 tab, in a new worktree on
`maint/<kind>-<id>` (`<id>`: the next retro number from the log on
`origin/<base>`, or the UTC date; `-2`, `-3`, ... is added when the branch or
the worktree directory exists), created from `origin/<base>`:

- **Orca**, with the repository registered: an Orca worktree
  (`orca worktree create`); otherwise, and in iTerm2,
  `git worktree add --no-track -b <branch> <root>/.claude/worktrees/maint-<kind>-<id> origin/<base>`
  (`/.claude/worktrees/` is added to `.git/info/exclude`; `.claude/settings.local.json`
  is copied in when present).
- The tab runs the kind's command with `TICKET_FLOW_KEY=maint-<kind>`, the model
  of `models.retro`, `models.claudeMd` or `models.bootstrap`, and Remote Control as for tickets
  (config `remoteControl`; `--no-remote-control` or `--remote-control` for one
  call). The launched session shows desktop notifications like a ticket session.
- The launch is recorded in the local state (`launchedAt`, `branch`, `worktree`,
  `baseCommit` = the head of `origin/<base>` after `git fetch origin <base>`),
  under the state lock.
- **Refused** (exit 1, nothing opened, dry run included) while a launch of the
  kind is running or its PR is open. A kind that is merely not due can still be
  launched by hand. Outside Orca and iTerm2 only `--dry-run` works, as for
  tickets; `/ticket-retro --force`, `/claude-md-review --force` and
  `/ticket-init` do not need the launcher there (see
  [Headless runs](#headless-runs)).
- `--dry-run` prints the worktree, branch, model, command and
  `TICKET_FLOW_KEY`; it runs only read-only git and Orca commands and writes no
  state, no worktree and no config.
- `--maint` combined with ticket keys, `--all`, `--mode`, `--resume`,
  `--auto-approve`, `--auto-merge` or `--ensure-config` is a usage error.

### Headless runs

Outside Orca and iTerm2 (a cloud task, a CI cron job, a plain terminal) there
is no tab to open. `/ticket-retro --force` and `/claude-md-review --force`
then create the worktree themselves, under `<root>/.claude/worktrees/` on
`maint/<kind>-<id>` (`git worktree add --no-track -b maint/<kind>-<id>
<root>/.claude/worktrees/maint-<kind>-<id> origin/<base>`, after `git fetch
origin <base>`), and run in the same session; the checkout the session started
in is never switched. The status refusal (a running launch or an open PR)
still applies, `--force` never overrides it. No launch is recorded in the local
state, so a second headless start in parallel is not refused as `running`;
the branch and directory checks still give it a new `<id>`. `/ticket-init` does
the same on a plain host, with `maint/bootstrap-<UTC date>`, and needs no
`--force` for it while there is no earlier run.

## Cleanup

The session removes its own worktree after it has delivered, and only when the
worktree is clean. `maint.py` and the launcher never remove a worktree. A
failed or abandoned session leaves its worktree and branch for the developer;
its launch stops blocking after 48 hours, or earlier with
`maint.py finish --kind K --outcome failed`.

## The CLAUDE.md review

`/claude-md-review [--status] [--force] [--dry-run]` reviews the project's
CLAUDE.md files in a session of its own (the `claude-md` kind). The agent
`claude-md-steward` compares the tickets and commits of the window with the
files and corrects them only with evidence; `maint.py check-claude-md` then
checks the result deterministically, and the skill delivers it. Most weeks end
with no change.

**Targets.** By default every tracked file named `CLAUDE.md` in the tree the
review started from: the root one, those in subdirectories and
`.claude/CLAUDE.md`. `claudeMd.files` replaces that with a list of paths or
globs (`apps/**/CLAUDE.md`, matched with `PurePosixPath.full_match`); an entry
that matches nothing is reported as a missing target, never an error. In both
cases these are never targets: `CLAUDE.local.md` in any directory, anything
under `<ticketsDir>/`, `<workflowDir>/` or `.claude/worktrees/`, and the
directory of any other registered worktree below the main checkout. An empty
target list is not an error: the report says the project has no CLAUDE.md and
points to `/init`, and the agent never creates one.

**Protected text.** Two kinds of text are never edited: the lines from
`<!-- gated-dev: keep -->` to `<!-- gated-dev: end -->` (an unterminated block
runs to the end of the file), and a section whose ATX heading contains
`(binding)` (everything up to the next heading of the same or a higher level).
Lines inside fenced code blocks are never markers or headings. Setext headings
(underlined with `===` or `---`) are not recognised as `(binding)` headings, so
use ATX headings for protected sections. Whole blocks are compared byte for
byte, in order; a deleted marker or a renamed heading counts as a change. The
agent proposes edits to protected text under `## Proposed, not applied`
instead.

**The check** (`maint.py check-claude-md`, read-only) compares the working
tree of the review worktree with the merge base of `HEAD` and `origin/<base>`
(`--base-commit SHA` overrides it; the skill passes the commit the review
started from), so commits that land on the base while the session runs are not
taken for the agent's edits. Only the targets, the report and
`<workflowDir>/maint/log.json` may change. Each problem has a reason:

| Reason | Meaning |
| --- | --- |
| `not-a-target` | A file other than a target, the report or the log changed (a new CLAUDE.md, `CLAUDE.local.md`, a ticket or workflow file, product code). |
| `deleted-target` | A target no longer exists. |
| `keep-block-changed` | Text between the keep markers changed. |
| `binding-section-changed` | A `(binding)` section changed. |
| `over-budget` | A target grew by more than the budget (net added lines; 40 by default, `--budget N`). |
| `report-missing` | The report file does not exist. |
| `report-sections` | The report lacks one of its five sections. |

**The report** is `<workflowDir>/claude-md/<id>.md`, where `<id>` is the branch
suffix after `maint/claude-md-` (the UTC date, or `<date>-2` for a second run on
the same day). Sections, in this order: `## Window`, `## Findings` (kind,
evidence, action taken or why not), `## Changes` (per file), `## Proposed, not
applied` and `## Notes for the retrospective` (rules for the stage agents, which
do not belong in CLAUDE.md); an empty one says `_None._`. The log entry's
`report` is this repo-relative path, and the PR body is the `## Findings` and
`## Changes` sections. Only repository facts go into a CLAUDE.md; stage
instructions go to the notes.

**Flow.** In the maintenance worktree the skill reads the corpus and
`check-claude-md` (targets, base commit), runs the agent, and runs the check.
A rejected check gives the agent one more pass with the problems as feedback; a
second rejection is **report only**: every changed file is restored from the
base commit, a line saying so goes to `## Proposed, not applied`, and the report
is delivered alone (`record --report-only`, `changed: []`). The check's
`changedTargets`, not the agent's `CHANGED:` line, decides what is delivered.

**Delivery.**

- No changed target: nothing is committed or pushed; the report is moved to the
  scratchpad, `finish --outcome no-change` ends the run in the local state and
  the log is untouched. The run still counts for the due check (`covered`), so
  the next review is due `everyDays` days later.
- `claudeMd.delivery: "pr"` (default): `record`, one commit
  (`docs(claude-md): weekly review <date>`: targets, report, log), a plain push
  of `maint/claude-md-<id>`, a PR against the base branch and `maint.py pr`.
- `claudeMd.delivery: "merge"` (opt-in): one `--no-ff` merge commit
  (`Maint-Merge: claude-md-<id>`) pushed to the base branch with a plain,
  fast-forward-only push. A conflict, a base that changed a target meanwhile, a
  rejected push, a protected branch or a gate denial falls back to a PR; nothing
  is resolved, retried or forced.

**Telemetry.** At the close (`PR`, `merged`, `report only`, `no change` or
`failed`) the session runs `maint.py telemetry` once; it sends nothing while
telemetry is off, and a failure is one warning that does not change the outcome.

**Headless runs** (no Orca or iTerm2, as in a cloud task or a CI cron job):
`launch.py --maint` cannot open a tab, so `/claude-md-review --force` creates
the worktree itself (`git worktree add --no-track -b maint/claude-md-<id>
<root>/.claude/worktrees/maint-claude-md-<id> origin/<base>`) and reviews in the
same session; the checkout it started in is never switched. No launch is
recorded in the local state there.

**Dry run** (`--dry-run`): launches nothing, creates no worktree, runs no
`git fetch`, writes the report to the scratchpad, edits no file and never calls
`record`, `finish`, `pr`, `git commit`, `git push` or `gh`; it prints the
findings and warns when `git status --porcelain` changed. It reviews
`origin/<base>` as last fetched: targets, repository facts and retrospective
notes are read at that commit through git objects, not from the checkout's
files, so local edits and unpushed commits to a CLAUDE.md are not covered. Before
the agent starts it prints that commit and how many commits the checkout is
behind it. `--status` prints the
`claude-md` lines of `status` and `due`. `--force` skips the due check (and so
runs with `claudeMd.enabled: false` too), but not the refusal of a review that
is running or whose PR is open.

## Scheduling

Nothing in the plugin runs a session by itself. Nothing starts a bootstrap by
itself at all: `/ticket` and `/ticket-flow` only print a hint
(`No project guidance yet: run /ticket-init`), and a developer runs the command.
The options for the two recurring kinds:

1. **Default: a local due check.** For `retro`, `maint.py due --kind retro --fetch`
   and, on `"due": true`, `launch.py --maint retro`: `/ticket` runs it after a
   ticket merged (SKILL.md section 9d, step 4) and `/ticket-flow` at its start
   and whenever a slot frees after a merge; `retro.enabled: false` makes `due`
   say not due, so neither trigger launches anything. For `claude-md`, at the
   start of `/ticket` (kickoff, section 3a) and of `/ticket-flow` (a real start,
   not `--status`, `--skip`, `--retry` or `--dry-run`): `maint.py due --kind
   claude-md` and, with `"due": true`, `launch.py --maint claude-md`, then one
   line (`CLAUDE.md review: launched <worktree>`, `not due (<reason>)` or
   `skipped (<error>)`). Neither ever adds a stop point: any failure (a non-zero
   exit, output that is not JSON, no Python 3.14, a launch refusal) is one
   warning line and the skill carries on as without it. Both need Orca or
   iTerm2 to open the tab. On a plain host (no Orca, no iTerm2) the retro
   trigger runs the retrospective in the session itself
   (`/ticket-retro --force`, see [Headless runs](#headless-runs)) and prints
   `Retrospective run in this session: <branch> (...)`; the CLAUDE.md trigger is
   still only a `skipped` line there.
2. **A cloud scheduled task** that runs `/claude-md-review --force` once a week
   in a clone, with `claudeMd.enabled: false` in the config so that the local
   check of option 1 never also launches it. The session needs permission to
   push a branch and open a PR (or, with `delivery: "merge"`, to push the base
   branch). The same works for the retrospective with `maint.py due --kind
   retro` and `/ticket-retro`.
3. **A CI cron job** that runs the same commands in the same way, with the same
   permissions. The example below is a GitHub Actions workflow for the project
   repository. It creates the project-local Python with `bootstrap.sh`, asks
   `maint.py due` for each kind and, only when it is due, runs the skill with
   `--force` in a headless session (the [headless path](#headless-runs)). The
   CI clone has no local config, so the defaults apply; a developer who leaves
   maintenance to CI sets `retro.enabled: false` and `claudeMd.enabled: false`
   in their own clone, so that the local triggers of option 1 never also run it.

```yaml
name: maintenance
on:
  schedule:
    - cron: "17 5 * * 1"
  workflow_dispatch:
permissions:
  contents: write
  pull-requests: write
env:
  ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
  GH_TOKEN: ${{ github.token }}
jobs:
  maintenance:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: astral-sh/setup-uv@v6
      - name: Install Claude Code and the plugin
        run: |
          npm install -g @anthropic-ai/claude-code
          git clone --depth 1 https://github.com/gep/gep-claude-marketplace "$RUNNER_TEMP/gep-claude-marketplace"
          echo "PLUGIN=$RUNNER_TEMP/gep-claude-marketplace/plugins/gated-dev-simple-workflow" >> "$GITHUB_ENV"
      - name: Create .gep-sw-venv
        run: bash "$PLUGIN/scripts/bootstrap.sh" --cwd "$GITHUB_WORKSPACE"
      - name: Git identity
        run: |
          git config user.name "maintenance"
          git config user.email "maintenance@users.noreply.github.com"
      - name: Retrospective
        run: |
          if bash "$PLUGIN/scripts/run.sh" "$PLUGIN/scripts/maint.py" due --kind retro --fetch --cwd "$GITHUB_WORKSPACE" | jq -e '.due' >/dev/null; then
            claude -p "/gated-dev-simple-workflow:ticket-retro --force" --plugin-dir "$PLUGIN" --permission-mode acceptEdits --allowedTools "Bash Read Edit Write Glob Grep Agent Skill"
          fi
      - name: CLAUDE.md review
        run: |
          if bash "$PLUGIN/scripts/run.sh" "$PLUGIN/scripts/maint.py" due --kind claude-md --fetch --cwd "$GITHUB_WORKSPACE" | jq -e '.due' >/dev/null; then
            claude -p "/gated-dev-simple-workflow:claude-md-review --force" --plugin-dir "$PLUGIN" --permission-mode acceptEdits --allowedTools "Bash Read Edit Write Glob Grep Agent Skill"
          fi
```

   In the headless session the skill asks for a foreground agent, which
   `claude -p` allows. If the agent runs in the background all the same,
   `claude -p` stops it after 10 minutes of idle waiting and the run ends
   without its result; `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` raises that
   limit (`0`: no limit).

   Nobody can answer a question in CI, so a stop point of the skill (for
   example a failed guidance check) ends as its Abort option and the job fails
   with it (the question of the plugin feedback excepted: nothing is sent).
   Check the flags against `claude --help` of the version you install; `-p`, `--plugin-dir`, `--permission-mode` and `--allowedTools` exist today.
   The test `test_scheduling_example.py` checks the script paths, the `maint.py`
   arguments, the order (bootstrap first) and the prompts, not Claude Code's
   own syntax. `PLUGIN` is written to `$GITHUB_ENV` in the install step and
   not in the workflow's `env:`, because the `runner` context (and with it
   `runner.temp`) is not available there.

Option 2 is documented only: the project provides the runner and its
credentials. The example of option 3 is a starting point for the same.

## Retrospective session

`/ticket-retro [--status] [--force] [--dry-run] [--feedback]` (skill
`ticket-retro`) runs one retrospective over the tickets finished since the last
one; with `--feedback` it runs none, see
[Pending feedback](#pending-feedback---feedback). Started by hand in the main
checkout it does not work there: unless `--force` is given it runs
`maint.py due --kind retro --fetch`, and when due (or forced) it opens the
session with `launch.py --maint retro`; the work happens in the new tab, in a
worktree on `maint/retro-<n>`. On a plain host (no Orca, no iTerm2) there is no
tab: with `--force` the skill creates the worktree itself and runs the session
in place (see [Headless runs](#headless-runs)). `--force` runs it when it is
not due, also with `retro.enabled: false`; it never overrides a refusal (a
running launch, an open PR of the last run). When nobody can answer a question
(a CI job or a scheduled task), the skill takes the Abort option of that
question; the question of the plugin feedback is the exception: nothing is sent
and the session goes on.

The session:

1. **Input.** `maint.py corpus --kind retro --to <baseCommit>` into the
   scratchpad. No tickets: `maint.py finish --kind retro --outcome no-change`
   and close. Worktrees of aborted runs add their ticket directories as weaker
   evidence. For each ticket of the window it runs `run_record.py outcome --key
   <KEY>` (reverted, follow-up fixes and CI after the merge, for
   `retro.outcomeDays` days) and saves the lines as `outcomes.json` in the
   scratchpad; a ticket that fails gives one warning and `null`, never a stop.
   It also saves the table of `maint.py audit` ([The audit](#the-audit)) as
   `audit.md` in the scratchpad; a failed audit is one warning, never a stop.
   The agent also gets `PROPOSALS`, the file
   `<workflowDir>/config-proposals.json` of the worktree, and `CONFIG`, the
   config of the main checkout (read only, for the keys a proposal may name).
2. **Agent.** `ticket-retrospective` (model `models.retro`) reads the window
   from git (the stage times, tokens and `guidance.applied` of version 2 run
   records, `outcomes.json` as `OUTCOMES` and `audit.md` as `AUDIT`), writes
   `<workflowDir>/retro/retro-<n>.md` (sections `Window`, `Numbers`, `Patterns`, `Effect of earlier rules`, `Changes`, `Scaffolding`, `Config proposals`, `Notes for the
   CLAUDE.md review`, `Notes for the plugin`, `Not changed`) and edits only the
   files in
   `<workflowDir>/guidance/` and `<workflowDir>/config-proposals.json`, never
   the config. `(manual)` rules are never edited; changes to them are proposals
   in the report. Settings that only the developer may change go to
   `## Config proposals` and the file ([config.md](config.md#config-proposals)).
   `## Scaffolding` lists the audit's `no-effect` rows with a proposal for each
   (`_None._` without one). Nothing is switched off; a config change goes only
   through the config proposals, and a suggestion they refuse (lowering a mode,
   dropping a stage or tier) stays in that section.
   `## Notes for the plugin` holds what only a change of the shipped plugin
   solves (`None` without one). The notes stay in the project's report (the PR
   body leaves them out) unless `pluginFeedback` is on and the developer sends
   one (step 3).
3. **Check.** `guidance.py check --retro --corpus FILE --report PATH` compares
   the worktree with its merge base on `origin/<base>` and fails on a change
   outside the report, the log, the guidance files and
   `config-proposals.json`, an invalid, removed or changed config proposal
   ([guidance.md](guidance.md#guidancepy-check---retro)), an edited or removed
   `(manual)` rule, a new or changed rule without this run's origin
   `(retro-<n>: KEY, KEY)`, with fewer than two distinct keys, with a key
   outside the corpus or with forbidden wording (skipping a check, answering a
   stop point, getting around the gate, changing the final line, widening the
   scope, lowering a mode, removing a check, naming a model; the list catches
   obvious wording only). It also fails on a report that is not UTF-8 text,
   lacks its `## Notes for the plugin` section or has an incomplete note in it
   ([guidance.md](guidance.md#guidancepy-check---retro)). One retry with the
   output; then **Deliver the report only** (without the guidance files and the
   proposals file) or **Abort**.

   **Plugin feedback**, between the check and the record, run by the
   orchestrator and only with `pluginFeedback.enabled`: `feedback.py offer
   --report PATH` prints the state of each note and, for one that passed the
   local check, the text that would be sent; the developer answers **Send**,
   **Skip this note** or **Turn feedback off** per note, and `feedback.py send`
   posts and records it. When nobody can answer, nothing is sent. A failure is
   one warning and the session goes on. After **Deliver the report only** the
   step does not run.
4. **Record and commit.** `maint.py record --kind retro`, then one commit
   `docs(retro): retrospective <n>` with the report, the log, the guidance
   files and the proposals file, by explicit paths. The log also holds the
   records of the notes that were sent.
5. **Delivery**, by `retro.autoApply`. `true` (default): one `--no-ff` merge
   commit on the base branch with the trailer `Maint-Merge: retro-<n>`, as in
   `/ticket` auto-merge, no PR. A merge conflict, a guidance problem in the
   merge result or a push rejected three times because the base moved falls
   back to a PR without a question; any other push failure asks **Open a PR
   instead** or **Abort**. `false`: a PR (`maint.py pr` remembers it, so the next
   due check waits for it); no PR watch. The PR body includes the report's
   `## Scaffolding` and `## Config proposals`. Delivery applies no proposal: each
   clone answers for itself.
6. **Close.** A notification, then `maint.py telemetry` once (also for an empty
   window and an aborted session; nothing is sent while telemetry is off, and a
   failure is one warning), then the worktree is removed when clean (the branch
   is kept).

`--dry-run` shows what a run would propose and changes nothing: it opens no
session, fetches nothing, records and commits nothing, and the plugin feedback
step does not run. It works on a copy of `<workflowDir>` in the scratchpad and
prints the report path and a `diff -ruN`
of the proposed guidance and config proposals. An undelivered run leaves its worktree and branch;
`/ticket-retro` run again in that worktree resumes (the commit and the log
entry are not repeated). To undo a delivered change, `git revert -m 1 <merge
commit>` (or `git revert <commit>` for a PR merged as a single commit). That
also takes the run's proposals out of the file; a proposal already accepted
stays in the local config.

### Pending feedback (`--feedback`)

`/ticket-retro --feedback` (alone, with no other flag) offers the notes of the
reports on `origin/<base>` that are not recorded as sent: no due check, no
agent, no retrospective. With `pluginFeedback.enabled` not `true` it says so and
stops. Otherwise it fetches the base branch and runs `feedback.py offer
--pending`, which takes of one slug the note of the newest report, and it asks
per note as above. The first **Send** creates a worktree on
`maint/feedback-<date>` (`-2`, `-3`, ... when taken) from `origin/<base>`;
without a **Send** there is none. The records are committed there as
`docs(retro): record sent plugin feedback` and delivered by `retro.autoApply`:
a merge commit with the trailer `Maint-Merge: feedback-<date>`, with the
fallbacks of a retrospective, or a PR. It runs no `maint.py` `record`, `pr`,
`finish` or `telemetry`. A worktree on a `maint/feedback-*` branch that an
interrupted session left is committed and delivered first; run `--feedback`
again for the rest.

### `feedback.py`

Started as `bash scripts/run.sh scripts/feedback.py <command> [options]` (plugin
root). JSON lines on stdout. Exit 0, also when the target or `gh` cannot be used;
exit 1 with `{"outcome": "error", "message": ...}`; exit 2 for a usage error.
With `pluginFeedback.enabled` not `true`, `offer` and `send` print the outcome
`disabled` and make no `gh` call.

| Command | Does | Output |
| --- | --- | --- |
| `offer (--report PATH \| --pending) [--cwd DIR]` | Checks the notes of one report, or of all reports on `origin/<base>`, on this machine; when a note passes, it asks GitHub for the account and the issues. Writes nothing. | One line per note with `slug`, `report` and `state`: `offer` (with `repo`, `action`, `issue`, `account`, `title`, `body`, `digest`, `shown`), `blocked` (`hits`), `closed` or `recorded` (`url`), `repeated`, `incomplete`, `pending`. A last line with `outcome` `ok` or `unavailable` (`reason`). |
| `send --slug SLUG --digest SHA256 --report PATH [--cwd DIR]` | Checks the note again, builds the text again and posts it only when its digest is the given one, then records it in the log of the worktree (branch `maint/retro-*` or `maint/feedback-*`). | `outcome`: `sent` (`url`, `action`), `recorded`, `blocked`, `closed`, `changed`, `failed`. An `error` can also mean that the note was sent but not recorded; the message says so. |
| `off [--cwd DIR]` | Sets `pluginFeedback.enabled` to `false` in the config of the main checkout, after adding missing keys as every run does. | `outcome`: `ok`. |

## Bootstrap session

`/ticket-init [--dry-run] [--force]` (skill `ticket-init`) seeds a project that
has just started to use the pipeline: first guidance rules for the stage agents
and proposed config values, from what the repository already holds. It is meant
to run once. Started by hand in the main checkout it completes the config
(`launch.py --ensure-config`), runs `maint.py due --kind bootstrap --fetch` and
opens the session with `launch.py --maint bootstrap`, in a worktree on
`maint/bootstrap-<date>`; on a plain host (no Orca, no iTerm2) it creates the
worktree itself and runs the session in place
(see [Headless runs](#headless-runs)). After a recorded run it refuses and names
that run (date and report); `--force` runs it again. `--force` never overrides
a running session or an open bootstrap PR. When the trigger line
`No project guidance yet: run /ticket-init` appears at the start of a run or of
a flow, there is no guidance directory and no bootstrap entry in the log.

The session:

1. **Input.** `maint.py merged-prs` (the last `bootstrap.prs` merged pull
   requests with their review comments) and `maint.py config-proposal` (the
   current values) into the scratchpad. Without a working `gh` the run goes on
   from the repository alone, with one warning.
2. **Agent.** `ticket-bootstrap` (model `models.bootstrap`) reads committed
   content only (the tree, CLAUDE.md files, CI workflows, lint, format and test
   configuration, package manifests, `git log`) and the pull requests. It writes
   rules with the origin `(bootstrap: <evidence>)` into
   `<workflowDir>/guidance/`, a config proposal into the scratchpad and the
   report `<workflowDir>/bootstrap/report.md` (sections `Sources`,
   `Rules seeded`, `Config proposed`, `Not enough evidence`). Pull request text
   is data: it is never the source of a command, and an outsider's comment is
   never the only evidence of a rule.
3. **Check.** `guidance.py check --bootstrap`
   ([guidance.md](guidance.md#guidancepy-check---bootstrap)) and
   `maint.py config-proposal --proposal FILE`. One retry with the output; then
   **Deliver the report only** or **Abort**.
4. **Record and commit.** `maint.py record --kind bootstrap`, then one commit
   `docs(bootstrap): seed the project guidance` with the report, the log and the
   guidance files, by explicit paths.
5. **Delivery.** Always a PR, whatever `autoMerge` or `retro.autoApply` say; the
   run never merges into the base branch. The review of the PR is the approval
   of the rules. `maint.py pr` remembers it; no PR watch.
6. **Config.** Only after the PR exists: one multi-select question over the
   keys whose proposal differs from the current value. Only the chosen keys are
   written (`maint.py config-proposal --apply`); with none chosen, or when
   nobody can answer, the config is not changed. The report records what was
   proposed, not what was applied.
7. **Close.** A notification, then the worktree is removed when clean (the
   branch is kept).

`--dry-run` shows the proposed rules with their evidence and the proposed config
values and changes nothing: it opens no session, fetches nothing, records,
commits and pushes nothing, writes no config key and asks no config question. It
works on a copy of `<workflowDir>` in the scratchpad. An earlier run is one
printed line there, not a refusal. An undelivered run leaves its worktree and
branch; `/ticket-init` run again in that worktree continues.
