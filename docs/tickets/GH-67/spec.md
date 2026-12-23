# GH-67: ticket-flow watches the ticket source for new ready tickets

## Goal

While `/ticket-flow` runs, it checks the configured ticket source on a regular schedule. When a slot is free and a ready ticket appears that the flow has not handled yet (newly added or newly unblocked), the driver wakes, picks it and launches it without the developer running `/ticket-flow` again. With watching switched on, the flow also stays open while idle.

## Context

Paths are relative to `plugins/gated-dev-simple-workflow/`.

- `scripts/gated_dev/flow/flow_waiter.py` (`FlowWaiter`) polls only the runs the flow launched. Outcomes: `slot-free`, `lost-watch`, `merged-orphan`, `stale`, `error`. None reports a new ready ticket.
- A run in review (`done`) holds no slot, so the merge of its PR, which may unblock a ticket, wakes nothing today. When the last such run merges and its watch cleans up, the waiter also has no outcome to end on.
- `skills/ticket-flow/SKILL.md` section 1 step 8 ends the flow when nothing is launched, holds a slot or waits for review. Section 1 step 3 stops at once on a set with no tickets.
- `flow.py wait` needs an existing flow state (`flow_cli.py`, `_wait`); a flow that launched nothing may have none.
- File flow: `FileCandidates` (`flow/file_candidates.py`), `TicketProject.read_ticket`, `TicketLauncher`, `OrcaWorktrees` and `/ticket` (SKILL.md section 3) read `ticket.md` from the main checkout only. A ticket merged on GitHub is invisible until the main checkout is updated.
- GitHub flow: `GithubCandidates` (GET requests through `gh`) applies the hard filter in Python (GH-63).
- Jira flow: the query runs through the session's Jira tools, which Python cannot call.
- Only `flow.py` writes the flow state (`flow/flow_state.py`, in the git common dir).
- `flow` settings are checked in `scripts/gated_dev/launch/ticket_project.py` (`FLOW_KEYS`, `_read_flow`); `templates/config.json` has `"flow": null`.
- References and tests: `skills/ticket/references/flow.md`, `references/config.md`, `README.md`, `tests/test_flow_wait.py`, `tests/test_flow_skill.py`.

## In scope

- A source check inside `flow.py wait` with a new outcome `new-ready`, for file and GitHub flows.
- A timed outcome `idle-check` for Jira flows (no credentials in the plugin), after which the driver runs the candidate query itself.
- An outcome `idle` for the moment nothing is running or in review any more.
- Persisting in the flow state the keys already reported or passed over, including those the driver's judgement step dropped.
- Opt-in idle waiting, switched on by `--watch` or `flow.watchNew: true`.
- New settings `flow.sourcePollSeconds` and `flow.watchNew` with validation.
- File flow: `candidates`, the launcher and `/ticket` read a `ticket.md` from `origin/<base>` when the main checkout lacks it.
- Notifications on going idle and on picking again.
- Updates to `ticket-flow/SKILL.md` (sections 1 to 3 and 6), `ticket/SKILL.md` (where the ticket file is read), `references/flow.md`, `references/config.md`, the README, the `flow.py` usage text and docstrings, and tests.

## Out of scope

- A background service, webhook or any watching after the driver session is closed.
- Credentials or direct REST calls to Jira or GitHub from the plugin (GitHub stays `gh` only).
- Any tracker write by the driver or the waiter.
- Updating, merging into or checking out anything in the developer's main checkout (`git fetch` only).
- Changes to the pick rules (order, hard filter, judgement, mode), slot accounting, or the conditions of the existing wait outcomes.
- `/launch --all`: it keeps listing the main checkout only.
- Re-reporting a passed-over ticket because its text changed.
- Running two drivers for one flow.
- Version numbers.

## Acceptance criteria

All are checked by tests with a fake clock and fake git and `gh`; `uv run pytest plugins/gated-dev-simple-workflow` and `uv run ruff check .` pass.

Source check:

1. File flow: with a free slot, a ticket that appears on `origin/<base>` after the wait started makes `flow.py wait` exit 0 with `outcome: "new-ready"` and that key in `tickets`, within one source interval. The check fetches the base first.
2. A ticket that becomes ready because its blocker is done (the flow saw it merged, or a `Ticket-Merge:` commit is on `origin`; in a GitHub flow the blocker is closed) is reported the same way. This includes a blocker merged while it was only in review.
3. GitHub flow: a newly ready issue of the set is reported as `new-ready`; an issue that fails the hard filter (untrusted author included) is not, and no title of an untrusted or foreign issue appears in the output. Only GET requests are made.
4. `new-ready` is not reported when `freeSlots` is 0 (no source call is made), nor for a key that is in the flow state (any status), has a run or `<KEY>/*` branch the flow did not create, or was already reported or passed over.
5. A key that was reported, or that the driver's pick passed over in the judgement step (at flow start as well), stays unreported after the wait is restarted, read back from the flow state. A state file written before this change still loads.
6. A ready ticket that was not judged because no slot was free is still considered by the pick once a slot is free. The record of criterion 5 suppresses wake-ups only, not the pick on `slot-free` or at flow start.
7. When several outcomes are due in one poll, `slot-free`, `lost-watch`, `merged-orphan` and `stale` come before `new-ready`, and `new-ready` comes before `idle`.
8. The source is checked no more often than every `sourcePollSeconds`; run polling stays at `pollSeconds` (assert call counts).
9. Jira flow: with a free slot, `wait` exits 0 with `outcome: "idle-check"` after `sourcePollSeconds` when no other outcome is due, and calls no Jira. SKILL.md says the driver then runs the candidate query, judges only keys not in the flow state, foreign or passed over, records those it passes over, and waits again.
10. Five source checks in a row that fail give `outcome: "error"` with the message and exit 1; a single failure is logged to stderr and the wait goes on, even when run polls succeed in between.

Idle behaviour and settings:

11. `flow.sourcePollSeconds`: integer from 60 to 3600, default 300 (raised to `pollSeconds` when that is larger). A non-integer, an out-of-range value or an explicit value below `pollSeconds` is a config error naming the key.
12. `flow.watchNew` is a boolean, default `false`; any other type is a config error. `--watch` turns watching on for one run.
13. Watching on, nothing ready and nothing running or in review: `flow.py wait` keeps polling, also for a flow that has launched nothing and for a set with no tickets yet, and returns `new-ready` (Jira: `idle-check`) when due.
14. Watching off: with nothing launched, in a slot or in review, the flow ends with its final report as today. When that state is reached during a wait, `wait` exits 0 with `outcome: "idle"`, and SKILL.md says the driver runs one last pick and ends if nothing was launched.
15. Watching on: `idle` is returned once per change from "something running or in review" to "nothing", not on every poll; the driver notifies and waits again.
16. `--once` and `--dry-run` start no wait and behave as today; `--status`, `--skip` and `--retry` are unchanged, except that `--retry KEY` also makes the key reportable again.

File flow reading from origin:

17. With a ticket that exists only on `origin/<base>`, `flow.py candidates` fetches and lists it with the same rank, `blockedBy`, `status`, `parent` and branch rules; `flow.py launch` (also `--dry-run`) takes its title and `base:` and opens the session; SKILL.md of `/ticket` says to read it from `origin/<base>` and to put it in the ticket worktree. The main checkout's files, index and HEAD are unchanged.
18. When the main checkout has the file, it is used, also if `origin/<base>` differs (untracked and locally edited tickets work as today). Without an `origin` remote the behaviour is as today; a failed fetch in `candidates` is a warning on stderr and the last fetched refs are used.

Documentation:

19. SKILL.md section 3 describes `new-ready` (run the pick of section 2 as for `slot-free`), `idle-check` and `idle`. Section 6 sends one notification when the flow goes idle with watching on ("waiting for new tickets") and one when it next launches a ticket, not one per source check.
20. `references/flow.md` (outcomes table, flow state, file pick), `references/config.md` (both keys) and the README describe the behaviour; `tests/test_flow_skill.py` or a sibling checks the text, and the config template test passes.

## Assumptions

- A newly unblocked ticket counts the same as a newly added one.
- There is no maximum idle time; the developer ends the flow by closing the session.
- The interval bounds (60 to 3600, default 300) are chosen here; the ticket asks only for bounded limits and a value not below `pollSeconds`.
- `--watch` is not stored in the flow state; a continued flow needs the flag again or `flow.watchNew`.
- `<base>` for listing tickets is config `baseBranch`, else the remote default branch. A ticket's own `base:` decides only where its run starts.
- Since the main checkout's copy wins, a change made on `origin` to a file that the main checkout already has (`status: done`, `blockedBy`) is seen only after the developer updates the checkout.
- Each `idle-check` costs a model turn of the driver session; this is accepted for Jira flows.

## Design

needed: no - command flags, config keys and notification lines of a CLI skill; the ticket and existing conventions settle them.

## Open questions

- [non-blocking] A ticket already finished elsewhere (merged without `status: done`, its branch absent in this clone) is ready under today's file hard filter, and reading from `origin` with watching can launch it without anyone looking. Should a committed `run.json` also count as done? Assumed no change to the hard filter.

## Guidance applied

None
