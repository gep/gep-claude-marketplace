---
parent: WF-0
status: todo
base: WF-2/committed-run-record-run-json-per-ticket
---

# Maintenance sessions: due check, ticket corpus, launch and log

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/37 (overview: issue #34)

Stacked on WF-2/committed-run-record-run-json-per-ticket (WF-1 and WF-2, PRs #42 and #44)

Decisions D1-D4 of #34 are answered by the developer (they override "Decisions taken as defaults" in #34; no stage should stop to ask about them):
- D1: the designer produces UI/UX concepts only; architecture stays with the planner.
- D2: retrospective changes are applied automatically: `retro.autoApply` defaults to true (a project can set it to false to get a PR instead).
- D3: CLAUDE.md corrections are delivered as a PR (`claudeMd.delivery` default "pr"; "merge" stays opt-in).
- D4: not answered; build the default (local due check when /ticket or /ticket-flow starts; cloud schedule and CI cron documented as options).

_Migrated from `docs/tickets/WF-3/ticket.md`._

Parent: [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34) · rank: 3 · blocked by: [WF-2](https://github.com/gep/gep-claude-marketplace/issues/36)

Foundation C of [WF-0](https://github.com/gep/gep-claude-marketplace/issues/34).

## Why

The retrospective ([WF-5](https://github.com/gep/gep-claude-marketplace/issues/39)) runs "every 10 completed tickets" and the CLAUDE.md
review ([WF-6](https://github.com/gep/gep-claude-marketplace/issues/40)) "once a week". Neither is a ticket run. Both need the same four
things: a way to know they are due that does not depend on a model counting,
a list of the tickets in their window, a session of their own in a worktree,
and a record of what they covered. This ticket builds those, with no
retrospective or CLAUDE.md logic in it.

## What to build

Script entry `scripts/maint.py` (started through `scripts/run.sh`), class code
under `scripts/gated_dev/maint/`, one class per file. Every command prints
JSON lines on stdout, diagnostics on stderr, exit 2 for a usage error, exit 1
with `{"outcome": "error", "message": ...}` for a failure, like `flow.py`.

1. **Kinds.** `retro` and `claude-md`. The kind list and each kind's settings
   live in one class so [WF-5](https://github.com/gep/gep-claude-marketplace/issues/39) and [WF-6](https://github.com/gep/gep-claude-marketplace/issues/40) add only their own behaviour.
2. **Committed log** `<workflowDir>/maint/log.json`:

   ```json
   {
     "version": 1,
     "retro": [{ "n": 1, "at": "ISO-8601", "baseCommit": "sha", "tickets": ["PROJ-1"], "report": "retro/retro-1.md" }],
     "claudeMd": [{ "at": "ISO-8601", "baseCommit": "sha", "report": "claude-md/2026-12-19.md", "changed": ["CLAUDE.md"] }]
   }
   ```

   Written only inside a maintenance worktree and delivered with that
   session's PR or merge. `baseCommit` is the commit of `origin/<base>` the
   session looked at.
3. **Local state** `$(git rev-parse --git-common-dir)/gated-dev/maint/state.json`
   (never committed; atomic writes with a lock, as the flow state): per kind
   the last launch (`launchedAt`, `branch`, `worktree`, `baseCommit`), the
   last finished run (`finishedAt`, `baseCommit`, `outcome`: `delivered`,
   `no-change`, `failed`) and `prUrl` when there is one. It stops a second
   launch while one is running or its PR is still open, and it remembers a
   run that ended without a commit.
4. **Ticket corpus.** A class (suggested `TicketCorpus`) that lists the
   completed tickets between two commits of the base branch: every
   `<ticketsDir>/<KEY>/run.json` added in `<from>..origin/<base>` (first
   commit when `<from>` is absent), with the key, the commit that brought it
   in, and the paths of the ticket files that exist (`ticket.md`, `spec.md`,
   `design.md`, `plan.md`, `decisions.md`, `dev-report.md`, `review.md`,
   `pr-feedback-*.md`, `run.json`). It reads git objects of `origin/<base>`,
   not the working tree, so it works from any worktree. The base branch is
   config `baseBranch`, else the remote default branch, else `main`.
5. **`maint.py due [--kind KIND]`**: one JSON line per kind with `due`
   (boolean), `reason`, and the numbers behind it.
   - `retro`: due when the corpus since the later of the committed log's last
     `baseCommit` and the local state's last `baseCommit` holds at least
     `retro.every` tickets (default 10).
   - `claude-md`: due when the later of the committed log's last `at` and the
     local state's last `finishedAt` is at least `claudeMd.everyDays` days old
     (default 7), or there is no entry at all.
   - Never due while the local state has a launch of that kind that is not
     finished and is younger than a stale limit (default 48 hours), or a PR
     of that kind that `gh` reports as open.
   - `enabled: false` for a kind means never due.
6. **`maint.py corpus --kind KIND`**: the corpus for the kind's window as one
   JSON document (for `claude-md` the window is the last `everyDays` days, or
   since the last run when that is longer).
7. **`maint.py record --kind KIND ...`**: appends the entry to the committed
   log in the current worktree and updates the local state. `maint.py finish
   --kind KIND --outcome no-change|failed` updates the local state only.
8. **Launch.** `launch.py --maint KIND` opens one session in a new Orca or
   iTerm2 tab, in a new worktree on branch `maint/<kind>-<id>` (`<id>`: the
   retro number, or the date) from `origin/<base>`, running the kind's command
   (`/ticket-retro`, `/claude-md-review`; the commands themselves come with
   [WF-5](https://github.com/gep/gep-claude-marketplace/issues/39) and [WF-6](https://github.com/gep/gep-claude-marketplace/issues/40), so this ticket ships a kind table that those tickets fill,
   and a test kind). It sets `TICKET_FLOW_KEY=maint-<kind>` so the
   notification hook covers the session, honours `remoteControl` and
   `--dry-run`, refuses when `due` reports a launch already running, and
   records the launch in the local state. Session model: `models.retro`,
   `models.claudeMd`.
9. **Cleanup.** `maint.py status` shows both kinds: last runs, whether one is
   running, the open PR. A maintenance worktree is removed by its own session
   after delivery (as section 9d of `/ticket` does: only when clean), never
   by this script.
10. **Config keys** (validated, in the template, documented):
    `retro: { enabled: true, every: 10, autoApply: false }`,
    `claudeMd: { enabled: true, everyDays: 7, delivery: "pr", files: null }`,
    `models.retro` (`opus`), `models.claudeMd` (`sonnet`). This ticket reads
    `enabled`, `every`, `everyDays` and the models; the other sub-keys are
    validated here and used by [WF-5](https://github.com/gep/gep-claude-marketplace/issues/39) and [WF-6](https://github.com/gep/gep-claude-marketplace/issues/40). Unlike `tracker` and `flow`,
    missing sub-keys are added with their defaults.
11. **Docs.** A new `skills/ticket/references/maintenance.md` (log, local
    state, due rules, launch), plus README and `config.md`.

## Out of scope

- The retrospective and the CLAUDE.md review themselves, and the places that
  call `due` ([WF-5](https://github.com/gep/gep-claude-marketplace/issues/39), [WF-6](https://github.com/gep/gep-claude-marketplace/issues/40)).
- Any scheduler. Nothing in this ticket runs by itself.

## Acceptance criteria

- `due --kind retro` in a test repository: not due with 9 run records since
  the last log entry, due with 10; a ticket directory without `run.json` does
  not count; with no log, all records on the base branch count.
- `due --kind claude-md`: due with no entry; not due 6 days after the last
  entry; due after 7; a local `no-change` run counts as the last run.
- Neither kind is due while a launch of that kind is recorded as running, or
  its PR is open; a launch older than the stale limit no longer blocks.
- `corpus` lists exactly the tickets whose `run.json` came into the base
  branch in the window, with the files each has, read from `origin/<base>`
  when the working tree is on another branch.
- `record` writes a log that `due` then reads; an invalid or unknown-version
  log is an error, not an empty log.
- `launch.py --maint <kind> --dry-run` prints the worktree, branch, model and
  command it would use and changes nothing; outside Orca and iTerm2 only
  `--dry-run` works, as for tickets.
- The local state is written atomically under a lock; a stale lock (dead pid)
  is taken over.
- Config: the new keys are in the template with their defaults, wrong types
  are config errors, an existing config gets the keys added.

## Files likely touched

`scripts/maint.py`, `scripts/gated_dev/maint/*` (new),
`scripts/gated_dev/launch/{launch_cli.py, ticket_launcher.py,
ticket_project.py, config_fill.py}`, `templates/config.json`,
`skills/ticket/references/{maintenance.md (new), config.md}`, `README.md`,
`tests/` (new `test_maint_*.py`, testkit helpers), `.claude-plugin/plugin.json`,
the catalog.

## Notes

- Mode suggestion: heavy.
- Reuse what the flow code already has for atomic state, locks, the clock in
  tests and `gh` calls, instead of writing a second copy.


