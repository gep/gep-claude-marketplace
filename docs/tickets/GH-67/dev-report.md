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

## Task T3

The waiter: `new-ready`, `idle-check`, `idle`.

- Step 6, `e2eb753`: `SourceWatch` checks the source during `flow.py wait` (`new-ready` for file and GitHub flows, `idle-check` for Jira); `GithubCandidates.ready_keys`; `GithubFlowRepo.cli` takes a clock.
- Step 7, `d231c78`: `FlowObserver.active`; outcome `idle`; `wait --watch` and `flow.watchNew`; usage text and docstrings name every outcome.

Checks: the `Check:` of each step and `uv run ruff check .` passed. After step 7, the tests matching `skill or docs or doc_links or named_mcp or first_use or stage_file or entry_stubs or launch or flow or origin or one_class or config` of `plugins/gated-dev-simple-workflow` passed (3653). The plan's `## Verification` runs with the last task.

Existing expectations changed in `test_flow_wait.py`: only those step 7 names (three waits that now end with `idle`, `test_constants`, the settings test).

Deviations from the plan: none in the approach. Two small choices:

- `SourceWatch` checks `free_slots` again on the reloaded state before it records keys, so a slot filled while the source was read gives no `new-ready` (AC 4). It also takes the state lock only when the check found an unseen key.
- The message of a failed source check is put on one line, in the log and in `error`.

## Guidance applied

None

## Task T4

Skills, reference and README.

- Step 8, `6f2f517`: the `/ticket-flow` skill documents `--watch`, origin-only tickets, `new-ready`, `idle-check`, `idle`, the outcome order, the idle notifications and `--retry` of a passed-over key; `/ticket` section 3 reads a missing `ticket.md` from `origin/<base>` and writes it into the worktree.
- Step 9, `a13ab2b`: `flow.md`, the plugin README, `docs/history.md`, both descriptions and `CLAUDE.md`.

## Steps done

- Step 1, `1b4bccc`
- Step 2, `083cec9`
- Step 3, `4aa604e`
- Step 4, `8ccbfca`
- Step 5, `611479a`
- Step 6, `e2eb753`
- Step 7, `d231c78`
- Step 8, `6f2f517`
- Step 9, `a13ab2b`

## Verification

Run on `a13ab2b`.

- `uv run ruff check .`: passed.
- `env -u TICKET_FLOW_KEY -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow`: 3689 passed (8 min 49 s).
- `claude plugin validate .`: passed.
- `jq . .claude-plugin/marketplace.json`: passed.
- `git diff origin/main -- plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json .claude-plugin/marketplace.json`: the two descriptions only, no version.

## Deviations from the plan

None in the approach. The small choices of each task are listed in its section above; the one file outside the plan's lists is the test helper `tests/gd_testkit/second_clone.py` (task T1). In task T4 the README's launcher table also got a row for a ticket that is only on `origin/<base>`.

## Guidance applied

None
