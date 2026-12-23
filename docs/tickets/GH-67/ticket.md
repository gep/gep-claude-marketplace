---
parent: AD-0
rank: 9
blockedBy: [GH-63]
status: todo
---

# ticket-flow: watch the ticket source for new ready tickets and pick them up

GitHub issue: https://github.com/gep/gep-claude-marketplace/issues/67 (not part of the AD set; run in the AD-0 flow; after GH-63 = #63, which it builds on)

## Problem

`/ticket-flow` only notices new tickets when a slot frees. Today:

- `flow.py wait` (`FlowWaiter`) polls every `flow.pollSeconds` but only for the runs it already launched. Its outcomes are `slot-free`, `lost-watch`, `merged-orphan`, `stale` and `error`. None of them means "a new ticket is ready".
- When nothing is ready and nothing holds a slot (SKILL.md section 1, step 8, and section 2, step 3), the flow prints its final report and **ends**.
- When slots are free but every candidate is blocked or done, the waiter keeps sleeping on the running tickets. A ticket that becomes ready in the meantime is picked only after one of those runs ends.

So a ticket added later (a new `docs/tickets/<KEY>/ticket.md` on the base branch, a new Jira subtask of the parent, or a GitHub issue once #63 lands), or one that becomes unblocked, waits until someone runs `/ticket-flow PARENT` again.

## Goal

While the flow runs, the watcher checks the configured ticket source on a regular schedule. When a free slot exists and a new ready ticket shows up, it wakes the driver so the driver can pick and launch it. No extra command is needed.

## Scope (to be refined in the spec)

- **New waiter outcome**, for example `new-ready`. It is reported when `freeSlots > 0` and the ready set holds a key that the flow has not launched, skipped or already reported. On wake-up the driver runs the pick (section 2) as for `slot-free`.
- **Source-aware check**, chosen by the current config:
  - files (no `tracker`): the ticket corpus read from `origin/<base>` after a fetch, so tickets merged on GitHub count, plus the same hard filter as `flow.py candidates` (`rank`, `blockedBy`, `status`, `parent`).
  - Jira: the candidate query with `{parent}` filled in. The waiter is Python and cannot call the session's Jira tools, so the spec has to decide how to do this. One option is a timed wake-up (`idle-check`) after which the driver runs the query itself.
  - GitHub issues (#63): `gh` query for the configured set.
- **Idle mode instead of ending:** when nothing is ready and nothing runs, the flow keeps waiting for new tickets instead of finishing. Open question: should this be the default, or an opt-in (`flow.watchNew`, `--watch`), with `--once` and the current behaviour still available?
- **Config:** a separate interval for the source check (for example `flow.sourcePollSeconds`, which must be ≥ `pollSeconds` and has bounded limits). This keeps it cheap, because Jira and GitHub calls cost more than the local git and `gh pr` polls.
- **No double picks:** a key the flow already reported or that holds a `foreign` run is not reported again. Restarting the flow resumes from the saved state.
- **Notification:** notify once when the flow goes idle ("waiting for new tickets") and once when it picks a new ticket again (section 6).
- Update SKILL.md (sections 1–3, 6), `references/flow.md`, `references/config.md`, the config template, the README, and the tests (`FlowWaiter` with a fake clock and a fake source, plus the config template test).

## Open questions

- Should idle watching be the default or opt-in? Should it have a maximum idle time, after which the flow ends?
- For Jira: should the driver poll on a timer, or should a waiter call a REST endpoint with credentials? The second option would bring credentials into the plugin, which it avoids today.
- Should a newly unblocked ticket (its `blockedBy` merged) count the same as a newly added one? (Proposed: yes, since both are "ready and not yet seen".)
