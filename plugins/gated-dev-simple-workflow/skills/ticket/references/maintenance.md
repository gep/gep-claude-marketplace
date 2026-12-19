# Maintenance sessions: due check, corpus, launch and log

The shared base of the project maintenance sessions: the retrospective over
finished tickets and the review of the project's CLAUDE.md. This file covers
what both kinds need and nothing of either kind's own logic: a deterministic
**due check**, the **ticket corpus** of a window, a committed **log** and a
local **state** of past runs, the **launcher** that opens a session in its own
worktree, and the config keys. There is no scheduler: nothing here runs by
itself. The deterministic part is `scripts/maint.py` and
`scripts/gated_dev/maint/`; the launch is `launch.py --maint KIND`. Stage
agents and `/ticket` never read this file. Settings: the `retro` and `claudeMd`
keys in [config.md](config.md#maintenance).

## Kinds

One class (`MaintKinds`) holds the settings of every kind, so a later kind or
command changes one table.

| Kind | Session command | Model key | Config key | Log key | Branch id | Window |
| --- | --- | --- | --- | --- | --- | --- |
| `retro` | `/ticket-retro` | `models.retro` (`opus`) | `retro` | `retro` | next number of the log (`maint/retro-3`) | tickets completed since the last run |
| `claude-md` | `/claude-md-review` | `models.claudeMd` (`sonnet`) | `claudeMd` | `claudeMd` | UTC date (`maint/claude-md-2026-11-22`) | the last `everyDays` days, or since the last run when that is longer |

The two commands arrive with later releases; this release ships the base they
run on. An unknown kind is a usage error.

## The committed log

`<workflowDir>/maint/log.json` is committed and shared by every clone. It
records what each delivered run covered:

```json
{
  "version": 1,
  "retro": [
    { "n": 1, "at": "2026-11-22T09:00:00Z", "baseCommit": "4f1c2ab", "tickets": ["PROJ-1", "PROJ-2"], "report": "retro/retro-1.md" }
  ],
  "claudeMd": [
    { "at": "2026-11-22T09:30:00Z", "baseCommit": "4f1c2ab", "changed": ["CLAUDE.md"], "report": "claude-md/2026-11-22.md" }
  ]
}
```

- Every entry has `at` (ISO 8601), `baseCommit` (the head of `origin/<base>`
  when the run started, 7 to 40 hex characters) and `report` (a repo-relative
  path). A `retro` entry also has `n` (integer, 1 or more) and `tickets`; a
  `claudeMd` entry also has `changed`.
- **Written only by `maint.py record`, and only in a maintenance worktree**
  (a branch `maint/<kind>-*`); the session commits the file with its result.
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
   asked.
2. A kind is not due while a launch of it is running (reason `running`) or its
   recorded PR is open (reason `pr-open`; `gh pr view <url> --json state`). When
   `gh` cannot answer, the PR does not block and one warning line goes to
   stderr, so a missing `gh` never keeps a kind blocked.
3. `retro`: due when at least `retro.every` tickets were completed since the
   window start. A ticket is completed when its
   `<ticketsDir>/<KEY>/run.json` was **added** to `origin/<base>` (a ticket
   directory without `run.json` does not count, and a later change of the file
   does not count it again). The window starts at the later of the log's last
   `baseCommit` and the state's `covered.baseCommit`; with neither, the whole
   history counts. A start commit that git does not know is an error, never a
   silent full count.
4. `claude-md`: due when there is no run, or the last run is at least
   `claudeMd.everyDays` days old. The last run is the later of the log's last
   `at` and the state's `covered.finishedAt`, so a `no-change` run counts.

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
longer.

## `maint.py`

Started as `bash scripts/run.sh scripts/maint.py <command> [options]` (plugin
root), from any directory inside the repository (`--cwd DIR` picks one). JSON
lines on stdout, diagnostics on stderr. Exit 0; exit 1 with
`{"outcome": "error", "message": ...}` (invalid log, unknown commit, busy
lock, git failure); exit 2 with `{"outcome": "usage", "message": ...}` (no or
unknown command, unknown kind, missing or inapplicable option, bad value).

| Command | Does | Output |
| --- | --- | --- |
| `due [--kind K]` | The due check; one line per kind, or the one named. | `kind`, `due`, `reason`, `enabled`, `running`, `prOpen`; `retro` adds `tickets`, `every`, `since`; `claude-md` adds `lastAt`, `ageDays`, `everyDays`; `staleLaunch` when a launch is stale. |
| `corpus --kind K [--from SHA] [--to SHA]` | The tickets of the window. | One document, see above. |
| `record --kind K --report PATH [--tickets K1,K2] [--n N] [--changed P1,P2] [--base-commit SHA]` | Appends the run to the log in the current worktree and marks it `delivered` in the state. `retro` needs `--tickets`, `claude-md` needs `--changed`; `n` defaults to the last `n` plus one; `--report` is relative and inside the repo. `baseCommit` is `--base-commit`, else the running launch's, else the head of `origin/<base>`. Refuses outside a `maint/<kind>-*` branch. | `command`, `kind`, `outcome`, `log` (the file), `entry`. |
| `finish --kind K --outcome no-change\|failed [--base-commit SHA]` | Ends a run in the local state only; the log is never touched. `delivered` is only set by `record`. | `command`, `kind`, `outcome`, `baseCommit`. |
| `pr --kind K --url URL` | Remembers the PR of the current run (the entry must be committed before the PR exists, so `record` cannot take the URL). | `command`, `kind`, `prUrl`. |
| `status` | One line per kind. | `kind`, `enabled`, `log` (last entry), `state` (`launch`, `finished`, `covered`, `prUrl`), `running`, `staleLaunch`, `prOpen`. |

`due`, `corpus` and `status` write nothing, not even the config file;
`record`, `finish` and `pr` first complete the config like the launcher does.

## Launch

```bash
bash scripts/run.sh scripts/launch.py --maint retro --dry-run
bash scripts/run.sh scripts/launch.py --maint claude-md --no-remote-control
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
  of `models.retro` or `models.claudeMd`, and Remote Control as for tickets
  (config `remoteControl`; `--no-remote-control` or `--remote-control` for one
  call). The launched session shows desktop notifications like a ticket session.
- The launch is recorded in the local state (`launchedAt`, `branch`, `worktree`,
  `baseCommit` = the head of `origin/<base>` after `git fetch origin <base>`),
  under the state lock.
- **Refused** (exit 1, nothing opened, dry run included) while a launch of the
  kind is running or its PR is open. A kind that is merely not due can still be
  launched by hand. Outside Orca and iTerm2 only `--dry-run` works, as for
  tickets.
- `--dry-run` prints the worktree, branch, model, command and
  `TICKET_FLOW_KEY`; it runs only read-only git and Orca commands and writes no
  state, no worktree and no config.
- `--maint` combined with ticket keys, `--all`, `--mode`, `--resume`,
  `--auto-approve`, `--auto-merge` or `--ensure-config` is a usage error.

## Cleanup

The session removes its own worktree after it has delivered, and only when the
worktree is clean. `maint.py` and the launcher never remove a worktree. A
failed or abandoned session leaves its worktree and branch for the developer;
its launch stops blocking after 48 hours, or earlier with
`maint.py finish --kind K --outcome failed`.

## Scheduling

Nothing in the plugin schedules a session. The options:

1. **Default: a local due check** when `/ticket` or `/ticket-flow` starts, which
   runs `maint.py due` and, for a kind with `"due": true`, offers or runs
   `launch.py --maint KIND`. Later releases wire this into the skills; this
   release ships the commands it calls.
2. **A cloud schedule** that runs `maint.py due` in a clone and launches on
   `due: true`.
3. **A CI cron job** that does the same.

Options 2 and 3 are documented only: they need a runner that can open a session
(Orca or iTerm2 are local), so the project provides that part itself.
