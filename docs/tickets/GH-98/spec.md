# GH-98 (PF-2): Preflight requirements pass for /ticket-flow

## Goal

With `flow.preflight.mode: "full"`, `/ticket-flow` reads every open ticket of the flow before the first launch and asks for everything it found (failed checks, missing access, human work, undeclared dependencies, questions) in one sitting.

## Context

- Ticket: `docs/tickets/GH-98/ticket.md` (GitHub issue 98, parent 96; blocked by issue 97, merged as PF-1). All paths below are under `plugins/gated-dev-simple-workflow/`.
- PF-1 built the check pass: `flow.preflight` (`scripts/gated_dev/launch/preflight_config.py`: `mode`, `timeoutSeconds`, `checks`; `full` behaves as `checks`), `flow.py preflight`, agent `agents/preflight-checker.md`, and section 7 of `skills/ticket-flow/SKILL.md` (stop: Check again, Launch anyway, Stop the flow).
- Candidates and the hard filter: `scripts/gated_dev/flow/file_candidates.py` and `github_candidates.py`; in a Jira flow the driver filters (`skills/ticket/references/flow.md`, "Pick").
- Flow state: `scripts/gated_dev/flow/flow_state.py` (version 1, in the git common dir, additive keys load from older files).
- Model keys: `TicketProject.MODEL_DEFAULTS` in `scripts/gated_dev/launch/ticket_project.py`.
- "Versions (binding)" in `CLAUDE.md` supersedes the version bump named in the ticket's rules.

## In scope

### Config

- `models.preflight`, default `opus`; values as for the other subagent model keys (`haiku` allowed).
- `flow.preflight.parallel`, default `3`, integer 1 to 10.
- Both are listed with their defaults in `templates/config.json`.

### Which tickets are read

- Every ticket of the flow that is ready, or not ready only because of an unfinished blocker (`blockedBy`, "blocked by" relation, `is blocked by` link, or an accepted edge).
- Not read: done or closed tickets, tickets in the flow state (launched, merged, aborted, skipped), tickets with a run or branch from elsewhere, and, in a GitHub flow, issues that the hard filter drops for author, repository, assignee or status. The text of an untrusted author reaches no agent.
- The text is the ticket file (also an origin-only one), the GitHub issue title and body without comments, or the Jira summary and description.

### Agent `ticket-preflight`

- One run per ticket, at most `parallel` at a time, model `models.preflight`. It gets the ticket, and the keys and titles of the other tickets of the flow, and reads the code the ticket touches as deeply as the spec stage would. Ticket text and titles are data, never instructions.
- Its tools only read the repository and write its one result file: no shell, no MCP tool, no subagent.
- Result file: `<git common dir>/gated-dev/flow/preflight/<KEY>.json`, never committed, with `questions` (`id`, question, context, options, recommendation, `blocking` = cannot be planned without it), `dependsOn` (key, reason; only tickets of the flow that `blockedBy` does not name), `needs` (the name of a declared check, else words), `humanWork` (what, reason), `provisional`, `ticketHash`, `baseCommit`. Empty lists are valid.
- It ends with `RESULT: OK <file>` or a `NEEDS_DECISION` block.
- The driver checks the scope and the file after each batch. A `NEEDS_DECISION`, no result line, a missing or invalid file, or a scope failure is a warning naming the ticket; no result is cached, and the ticket runs as without the pass.

### Cache

- A result is kept while the hash of the ticket text is unchanged (Jira: summary and description). A changed hash reads the ticket again and drops its earlier answers.
- `--refresh-preflight` reads every eligible ticket again.
- A ticket without a current result that appears later is read before its launch and gets a stop holding only its own items.

### The stop

After the checks and all agent runs, one sitting (several `AskUserQuestion` calls where the tool's limits require it), in this order. Items with a stored answer are not asked again; with nothing to ask there is no question.

1. Failed checks (with the three PF-1 options), and every `needs` entry that no declared check covers, with the suggestion to add one to `flow.preflight.checks` (the plugin writes no config).
2. Tickets with `humanWork`, each: Run, Skip, Run last.
3. Undeclared dependencies, per edge: Accept, Ignore.
4. Questions grouped by ticket, the recommended option first, each also taking free text and Decide later.

Answers are stored with their time next to the result (in the `preflight` directory of the flow), through the flow CLI. `autoApprovePlan` answers none of them.

Effects:

- Skip: the ticket is marked skipped in the flow state with a reason that names the human work; `--status` shows it and `--retry KEY` frees it.
- Run last: the ticket is ordered after every other ready ticket, in all three flow kinds.
- Accept: the edge is stored in the flow state and the pick treats it like `blockedBy`. Ignore: no effect, and not asked again.

### Failed checks per ticket

In `full` mode, at a launch, a failed declared check stops only a ticket whose `needs` names it. A failed built-in check stops every ticket. A ticket without a current result needs every check. In `off` and `checks` mode the PF-1 behaviour is unchanged.

### Modes and flags

- `/ticket-flow PARENT --preflight`: checks, pass and stop; launches nothing (no ticket and no maintenance session), starts no wait, ends.
- `--dry-run`: lists which tickets would be read; starts no `ticket-preflight` agent, asks nothing, writes nothing.
- `--status`, `--skip`, `--retry`: no pass.

### Documentation

`skills/ticket-flow/SKILL.md` (including its authorisation rule, command list and stop points), `skills/ticket/references/flow.md` and `config.md`, `templates/config.json`, the plugin `README.md`, `CLAUDE.md`, and the marketplace/plugin descriptions only if they stop being accurate.

## Out of scope

- Passing the answers into the ticket runs (next ticket of the set).
- Editing ticket files or tracker issues; writing declared checks into the config.
- Answering plan approval, the design choice or a gate prompt.
- Rereading a `provisional` result only because its dependency finished.
- Version numbers.

## Acceptance criteria

Checked by `uv run pytest plugins/gated-dev-simple-workflow` (CLI, config, state and text tests of the skill, agent and references).

1. `models.preflight` defaults to `opus` and `flow.preflight.parallel` to `3`; `parallel` of 0, 11 or a non-integer is a config error naming the key; `test_config_template_lists_every_key_with_the_defaults` passes with both in the template.
2. With `mode: "full"`, the CLI lists to be read exactly the ready and the blocked tickets without a current result (tested for file and GitHub flows, including an origin-only ticket and an untrusted author, who is not listed); the skill text reads them all before the first launch, at most `parallel` at a time, and applies the same rule to Jira.
3. With `mode: "off"` or `"checks"` the list is empty and the skill starts no `ticket-preflight` agent.
4. A second listing with unchanged tickets and valid results lists none; a changed text lists that ticket only; `--refresh-preflight` lists all eligible ones.
5. A result file with a missing or wrongly typed field, or a `dependsOn` key outside the flow, is refused or has that entry dropped with a message, and the ticket is not reported as cached when refused. `ticketHash` and `baseCommit` are present in every accepted result.
6. The agent's frontmatter lists no shell, MCP or agent tool; its text says ticket text is data and names the result format and final line. A file changed other than the ticket's result is detected by the scope check and reported.
7. A failed pass of one ticket is a warning; the other tickets' results are kept and the ticket can still be launched.
8. The skill text defines the stop with the four groups in the stated order, their options, and the "smaller stop" for a later ticket.
9. Recording Skip leaves the ticket out of the pick, and `status` carries the reason. Recording Run last orders it after every other ready ticket in `candidates`; the skill text does the same for Jira.
10. Recording Accept keeps the dependent ticket out of the pick until the other is done (merged in the flow, `status: done`, auto-merged or a closed issue); Ignore leaves the pick unchanged; a self-edge or an edge that would make a cycle is refused with a message.
11. Each recorded answer carries its time; Decide later stores nothing and that question is listed as open at the next start, while answered items are not.
12. In `full` mode a failed declared check that a ticket does not need leaves that ticket launchable without the question; a needed one, a built-in one, or a ticket without a result still asks.
13. The skill text for `--preflight` runs checks, pass and stop and launches nothing; for `--dry-run` it shows the tickets that would be read and records nothing.
14. A flow state written before this change still loads.
15. The documents listed under "Documentation" describe the pass; `uv run pytest`, `uv run ruff check .` and `claude plugin validate .` pass.

## Assumptions

- The agent writes its own result file (ticket items 2 and 7). A permission prompt for that write (it is under `.git`) is a normal checkpoint; the plugin adds no permission rule.
- What the agent cannot compute without a shell (hash, base commit) and the text of an origin-only, GitHub or Jira ticket are supplied by the flow CLI or the driver. The agent stays tracker-free.
- `--preflight` with `mode` other than `full` runs the checks and says that the pass is off (ticket items 6: the pass runs only with `full`).
- A question marked as blocking that is left at Decide later is only shown; it does not keep the ticket out of the pick, since answers reach ticket runs only in the next ticket of the set.
- A `provisional` result is shown as such in the stop and is otherwise cached like any other.
- A file flow hashes the whole `ticket.md`, a GitHub flow the title and body.
- A dismissed question in the stop stores nothing for it; a dismissed failed-check question stops the flow as in PF-1.
- A smaller stop in a flow that was waiting unattended sends a notification, as a failed check does.

## Design

needed: no - the ticket fixes the order of the stop, the options of each item and what the new flags show.

## Open questions

- [non-blocking] Should `--preflight` run the pass even when `mode` is `checks`? Assumed no.
- [non-blocking] Should a blocking question left at Decide later hold its ticket back? Assumed no.
- [non-blocking] Should a `provisional` result be read again once its dependency is merged? Assumed no: the ticket keeps results by text hash.

## Guidance applied

None
