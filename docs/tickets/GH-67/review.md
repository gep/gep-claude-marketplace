# Review GH-67

## Critical

None

## Important

None

## Minor

- plugins/gated-dev-simple-workflow/scripts/gated_dev/flow/flow_waiter.py:147 — `orphan` is set only when the waiter itself sees `launched` become `merged`; the new `idle-check` step calls `flow.py status` every source interval, which can save `merged` first, so a run whose watch has just died is then never reported as `merged-orphan` — also run the orphan check for a merged ticket that has a run and no `orphan` key yet
- plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/origin_tickets.py:38 — the unattended wait now runs `git fetch` with no time limit; a stalled connection or a credential prompt blocks the run polls as well as the source check (recorded as a risk in the plan) — give the source-check fetch a timeout and `GIT_TERMINAL_PROMPT=0`, counted as a failed check
- plugins/gated-dev-simple-workflow/skills/ticket/SKILL.md:133 — a ticket read from `origin` is put in the worktree with the Write tool, so the model retypes it and may alter it — redirect `git -C <root> show '...'` into the worktree file for an exact copy
- plugins/gated-dev-simple-workflow/scripts/gated_dev/launch/origin_tickets.py:23 — calls the private `TicketProject._path_parts` from another class — make it public

## Guidance applied

None

VERDICT: PASS
