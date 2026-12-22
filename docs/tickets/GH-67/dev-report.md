# Dev report GH-67

## Task T1

Tickets that exist only on origin.

- Step 1, `1b4bccc`: `OriginTickets` reads the ticket files of `origin/<base>`; `TicketProject.parse_ticket`.
- Step 2, `083cec9`: `flow.py candidates` fetches and lists origin-only tickets (`originFile`); `FileCandidates.ready_keys`; `FileFlowRepo`.
- Step 3, `4aa604e`: the launcher starts a ticket from `origin/<base>`; the Orca worktree gets its `ticket.md`.

Checks: the `Check:` of each step and `uv run ruff check .` passed. After step 3, the tests matching `skill or docs or doc_links or named_mcp or first_use or stage_file or entry_stubs or launch or flow or origin` of `plugins/gated-dev-simple-workflow` passed (3559). The plan's `## Verification` runs with the last task.

Deviations from the plan:

- New test helper `tests/gd_testkit/second_clone.py` (not in the file lists): pushes files to the test origin, used by `test_origin_tickets.py` and `test_launch_cli.py`.

## Guidance applied

None

## Task T2

Settings, flow state and `flow.py pass`.

- Step 4, `8ccbfca`: config keys `flow.sourcePollSeconds` and `flow.watchNew` with validation; `references/config.md`.
- Step 5, `611479a`: the flow state keeps `seen` and `idleReported`; `flow.py pass`; `retry` also forgets a seen key; `status` prints `seen`; `ticket-flow/SKILL.md` records dropped tickets and failed launches with `pass`.

Checks: the `Check:` of each step and `uv run ruff check .` passed. After step 5, the tests matching `skill or docs or doc_links or named_mcp or first_use or stage_file or entry_stubs or launch or flow or origin or one_class or config` of `plugins/gated-dev-simple-workflow` passed (3602). The plan's `## Verification` runs with the last task.

Deviations from the plan: none. A choice the plan left open: a state file whose `idleReported` is not a boolean is refused, like an invalid `seen`.

## Guidance applied

None
