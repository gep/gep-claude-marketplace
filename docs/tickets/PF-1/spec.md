# PF-1: Preflight checks for /ticket-flow

## Goal

`/ticket-flow` checks logins and tools with commands at its start and before every launch, so an expired login stops the flow before a ticket run starts instead of inside it.

## Context

- Ticket: `docs/tickets/PF-1/ticket.md` (GitHub issue 97, parent issue 96). PF-2 builds on this and adds what `mode: "full"` does.
- The driver is `skills/ticket-flow/SKILL.md`; the deterministic part is `scripts/flow.py` with `scripts/gated_dev/flow/` (all paths under `plugins/gated-dev-simple-workflow/`).
- Flow state: `FlowState` (`scripts/gated_dev/flow/flow_state.py`), version 1, documented in `skills/ticket/references/flow.md`.
- `flow` config is checked in `TicketProject._read_flow` (`scripts/gated_dev/launch/ticket_project.py`): unknown sub-keys are errors, sub-keys of `flow` are not added to existing files, and the template has `"flow": null`.
- `setupCommand` is run by the session itself with `cd <wt> &&`, so the approval gate and the permission rules see the command.
- The version rule in the ticket is superseded by "Versions (binding)" in `CLAUDE.md`.

## In scope

### Config `flow.preflight`

| Key | Default | Valid values |
| --- | --- | --- |
| `mode` | `checks` | `off`, `checks`, `full` (`full` behaves as `checks` until PF-2) |
| `timeoutSeconds` | `30` | integer, 1 to 600 |
| `checks` | `[]` | list of `{name, command, fix?}` |

- `name`: non-empty single line, unique, not equal to a built-in name. `command`: non-empty single line. `fix`: optional string or `null`. Unknown keys and wrong types are config errors.
- A missing or `null` `flow`, `flow.preflight` or sub-key means the default, so existing config files get the built-in checks without being rewritten.
- The template lists `flow.preflight` with these defaults.

### Built-in checks

Unless `mode` is `off`, the list starts with three checks, followed by the declared ones in config order. `<base>` is config `baseBranch`, else the remote default branch, else `main`; `<host>`, `<owner>/<repo>` come from `origin`.

| Name | Command (in the main checkout) | Passes when |
| --- | --- | --- |
| `GitHub CLI login` | `gh auth status --hostname <host>` | exit 0 |
| `fetch origin` | `git fetch origin <base>`, with terminal prompts off | exit 0 |
| `push access to origin` | a read-only `gh` query of the account's permission on `<owner>/<repo>` | the permission is write, maintain or admin |

### Running and recording

- The list (name, exact command, fix, timeout) comes from the flow CLI, which executes none of it.
- The driver runs each command as its own Bash call, verbatim after `cd <root> &&`, with the call's timeout set to `timeoutSeconds`. No script, wrapper or shell string built from several checks runs a check.
- The driver reports each result to the flow CLI, which stores `name`, `ok`, `exitCode` (`null` on a timeout or a denied call) and `at` under `preflight.checks` in the flow state. Command output is not stored. A state file without `preflight` still loads.
- A check that exceeds the timeout is failed and reported as `timed out after <n>s`. A denied call is failed, reported as `denied`, never rephrased, and run again only when the developer picks `Check again`.

### When they run

- At the start of `/ticket-flow`, right after the status call of section 1.
- In section 2 step 4, immediately before every `flow.py launch`, including each launch when several slots are filled. This covers launches that follow a wait.
- `--dry-run`: the checks run once and are reported; no question, no notification, nothing recorded.
- `--status`, `--skip`, `--retry`: no check runs.

### The stop

- Any failed check gives one `AskUserQuestion` listing every failed check: name, command, the last 10 lines of output (or the timeout or denial text) and `fix`. Options: **Check again (recommended)**, **Launch anyway**, **Stop the flow**.
- `Check again` runs the whole list again and records it; a remaining failure asks again, a clean pass goes on.
- `Launch anyway` goes on. The pick reason passed to `launch` then ends with `launched with failed checks: <names>`, so it is in the flow state (`picks` and the ticket entry).
- `Stop the flow` launches nothing more and starts no wait; running sessions are not touched.
- A failed check before a launch in a flow that was waiting unattended (after a wake-up) also sends the section 6 notification.

### Status and documentation

- `--status` shows the last stored result of each check (name, ok, exit code, time), or says there is none.
- Updated: `skills/ticket-flow/SKILL.md` (sections 1, 2, 4, 5, 6 and the authorisation rule, which must allow running the checks), `references/flow.md`, `references/config.md`, `templates/config.json`, the plugin README, `CLAUDE.md`.

## Out of scope

- A login that expires inside a running ticket session.
- Checks chosen per ticket, and the requirements pass of `mode: "full"` (PF-2).
- Any login, token refresh or credential storage; running or acting on `fix`.
- Checks before `/ticket` started by hand, before `launch.py --resume` relaunches, and before maintenance sessions (retrospective, CLAUDE.md review).
- Version numbers.

## Acceptance criteria

Checked by `uv run pytest plugins/gated-dev-simple-workflow` (CLI, config and state tests, plus text tests of the skill and references) unless said otherwise.

1. With no `flow.preflight` config, and with `"flow": null`, the CLI lists exactly the three built-in checks with the commands above; declared checks follow them in config order.
2. `mode: "off"` lists no check; `mode: "full"` lists the same checks as `checks`.
3. Each invalid value of the config table (unknown `mode` or key, `timeoutSeconds` 0, 601 or not an integer, a check without `name` or `command`, a multi-line command, a duplicate or built-in name) is a config error that names the key.
4. Recording results writes `name`, `ok`, `exitCode` and `at` to `preflight.checks`, stores no output, and a state file written without `preflight` loads.
5. A result recorded as timed out is `ok: false` and is reported as `timed out after <timeoutSeconds>s`; the skill text sets the Bash call timeout from `timeoutSeconds`.
6. No CLI command executes a check `command` or `fix`: with a declared `command` and a `fix` that would each create a marker file, listing, recording and `status` leave no marker. The skill text says `fix` is shown and never run.
7. The `status` JSON line carries the stored results, and the skill's section 5 shows them.
8. The skill text places a check pass after the status call of section 1 and immediately before the launch in section 2 step 4, and none for `--status`, `--skip` and `--retry`.
9. The skill text defines the stop with the three options in that order, the listed fields, `Check again` running the list again and then launching on a pass, the `Launch anyway` reason text, the notification for an unattended flow, and no stop or record with `--dry-run`.
10. `test_config_template_lists_every_key_with_the_defaults` passes with `flow.preflight` in the template and asserts its defaults; a template config and an empty config still read the same.
11. `references/config.md`, `references/flow.md` and the README describe `flow.preflight`, the built-in checks and the stored results.
12. `uv run pytest`, `uv run ruff check .` and `claude plugin validate .` pass.

## Assumptions

- "As `setupCommand` does" means the driver session runs each command with its own tool call. A permission prompt for a check is a normal checkpoint; a developer who wants unattended launches allows those commands in their own permission settings. The plugin adds no permission rule.
- The timeout is enforced by the Bash tool call, whose maximum is 600 seconds, hence the upper limit of `timeoutSeconds`. Tests cover the recording and the skill text, not the tool's own timer.
- Push access is read from the GitHub permission of the `gh` account, not by `git push --dry-run`, which runs local hooks and is likely to raise a gate prompt at every launch. It does not prove that the git credential or a branch rule allows the push.
- Check commands come only from the developer's local config, never from ticket or tracker text.
- `Launch anyway` covers the launch at hand. Picked at the start stop, it also covers the first launch after it if no other check fails then. Later launches ask again.
- With nothing to launch, only the start pass runs.

## Design

needed: no - the ticket fixes the question's options and fields and what `--status` and `--dry-run` show.

## Open questions

- [non-blocking] Should `Launch anyway` waive a failed check for the rest of the driver session? Assumed no: the ticket checks before every launch.
- [non-blocking] Should a relaunch with `launch.py --resume` be preceded by the checks? Assumed no: the ticket names section 2 step 4 only.

## Guidance applied

None
