---
name: ticket-flow
description: Run a set of tickets through /ticket one after another without choosing the next ticket yourself. By default the tickets are the ticket files in ticketsDir (docs/tickets/<KEY>/ticket.md); with a Jira tracker in .claude/gated-dev-simple-workflow/config.json they are the subtasks of one Jira parent. Use when the user invokes /ticket-flow [PARENT] (optionally with --max N, --once, --dry-run, --status, --skip KEY [reason] or --retry KEY), or says "run all the tickets", "work through the tickets in docs/tickets", "work through the subtasks of <PARENT>", "run the epic <PARENT>" or "pick the next ticket of <PARENT>".
---

# /ticket-flow: driver for a set of tickets

You are the driver. You run in the main session, never write product code, and never run the pipeline yourself: you choose the next ready ticket, open its own `/ticket` session through the launcher, wait, and repeat.

The flow has two sources, chosen by the config:

- **Files (default, no `tracker`).** The tickets are the ticket files `<ticketsDir>/<KEY>/ticket.md` of the main checkout. `PARENT` names the flow: `/ticket-flow` alone (or `/ticket-flow all`) takes every ticket; `/ticket-flow PARENT` takes the tickets whose front matter says `parent: PARENT`. Order, dependencies and done tickets come from the front matter (`rank`, `blockedBy`, `status: done`; `references/flow.md`, "Pick: files"). If the user names a folder ("the tasks in docs/tasks") that is not `ticketsDir` and holds no `<KEY>/ticket.md` directories, stop and say so: `ticketsDir` in the config sets the folder, and each ticket is `<ticketsDir>/<KEY>/ticket.md`.
- **Jira (`tracker` set).** The tickets are the subtasks of the Jira parent `PARENT` (required). Each launched session does its own Jira assignment, transitions and comments (`references/jira.md`).

Usage: `/ticket-flow [PARENT] [--max N] [--once] [--dry-run] [--status] [--skip KEY [reason]] [--retry KEY]`. Below, `PARENT` means the flow's name: the given one, or `all` in a file flow without one. `--max` and `--once` override the config for this run; `--max` is stored in the flow state, so a continued flow keeps it.

The pick rules and the flow state are in `references/flow.md` (next to the `ticket` skill, `${CLAUDE_PLUGIN_ROOT}/skills/ticket/references/flow.md`); the settings (`flow` key) are in `references/config.md`. Read the section you are acting on instead of working from memory.

Rules that hold everywhere:

- **Authorisation.** `/ticket-flow` authorises reading the tickets (the ticket files, or Jira reads: read issue, search by JQL) and launching sessions (the tickets' own, the CLAUDE.md review session of section 1 step 5 and the retrospective session of section 1 step 6), nothing else. Never edit a ticket file; never create, edit, assign, comment on or transition an issue; the launched `/ticket` session does that. Never merge a PR or request a review.
- **Gates are checkpoints.** A permission prompt or a gate denial on one of your calls is a stop for the developer, never something to work around.
- **One driver per flow.** Tell the developer to run one driver session per flow. Each write to the flow state is atomic and holds a lock, but nothing stops a second session from picking too.
- Every stop for the developer goes through `AskUserQuestion`, recommended option first.
- The helper is `${CLAUDE_PLUGIN_ROOT}/scripts/flow.py`. Run it with `scripts/run.sh` as below (Python 3.14+). If a script prints `Requires Python 3.14+`, follow the next rule. Always pass `--parent PARENT`. Every command prints JSON lines on stdout and diagnostics on stderr; a usage error exits 2, a failure exits 1 with `{"outcome": "error", "message": ...}`.
- Only the commands `status`, `candidates` (file flow only), `launch`, `skip`, `retry` and `wait` exist. The state is written only by them.
- **No Python 3.14 (first use).** When a script exits 3 with a line starting `Requires Python 3.14+`, do not stop at once. When the line names `GATE_INFRA_PYTHON`, there is nothing to create: show it and stop. Read-only modes (`--status` and `--dry-run`) never ask: they show the line and stop. Otherwise ask with `AskUserQuestion`: **Create `.gep-sw-venv` now (recommended)** · **Abort**. `--auto-approve` does not answer this question. Create: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/bootstrap.sh" --cwd <root>` (add `--force` when the line says `bootstrap.sh --force`; `<root>` is the main checkout of section 1 step 1), print its JSON line, run the failed command again and go on. Abort, a bootstrap exit 3 (no `uv`) or any other failure, or a second `Requires Python 3.14+`: show the line and stop.

## 1. Start

1. Read the config of the main checkout (the first `worktree` entry of `git worktree list --porcelain`): `.claude/gated-dev-simple-workflow/config.json`, (the flow CLI creates it on its first run that is not a dry run, moving an old `.claude/gated-dev.json` there or copying the plugin's `templates/config.json`, and adds keys an existing file lacks with their defaults; with `--dry-run` only the old file present, read that one). Without a `tracker` the flow is a **file flow**; with one it is a **Jira flow**. Settings are in `flow` (`references/config.md`).
2. Jira flow only: without a `PARENT`, ask for it and stop. Check the session's Jira tools: read issue and search by JQL are both required. If either is missing, stop with: `tracker "jira" is configured, but this session has no Jira tools (read issue, search by JQL). Connect a Jira server or remove "tracker" from .claude/gated-dev-simple-workflow/config.json.`
3. Jira flow: read the parent issue; stop when it cannot be read. Print its key and summary. File flow: print the flow's name and `ticketsDir`; if `candidates` (section 2) lists no ticket at all, stop and say where tickets go (`<ticketsDir>/<KEY>/ticket.md`, with `parent: PARENT` in the front matter for a named flow).
4. Mode flags:
   - `--status`: section 5, then end.
   - `--skip KEY [reason]`: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/flow.py" skip --parent PARENT KEY --reason "<reason>"`, print the result, end. A running ticket is only marked; its session is not touched.
   - `--retry KEY`: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/flow.py" retry --parent PARENT KEY`, print the result, end. It frees a skipped or aborted ticket for the pick.
5. Observe: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/flow.py" status --parent PARENT [--max N]`. It observes the launched runs, saves the state and prints one JSON line (`tickets`, `slotsUsed`, `freeSlots`, `foreign`, `lastPick`, `errors`). Report what a continued flow already has. A non-empty `errors` is shown, not fatal.

   CLAUDE.md review check, closing step 5. Only on a real start (not with `--status`, `--skip`, `--retry` or `--dry-run`): run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" due --kind claude-md --cwd <root>` (`<root>` is the main checkout of step 1); with `"due": true` run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --maint claude-md --cwd <root>`. Print one line: `CLAUDE.md review: launched <worktree>`, `CLAUDE.md review: not due (<reason>)` or `CLAUDE.md review: skipped (<error>)`. A failure (non-zero exit, `Requires Python 3.14+`, output that is not JSON, a launch refused, a gate denial) is only a warning in that line: it never stops the flow, never asks the developer, and the review session takes no flow slot. The review is a session of its own (`/claude-md-review`, `references/maintenance.md`).

   First-use guidance hint, also closing step 5. Not with `--status`, `--skip` or `--retry`: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" due --kind bootstrap --fetch --cwd <root>` and read its JSON line. Only when `guidanceDir` is `false` (no guidance directory on `origin/<base>`) and `lastAt` is `null` (no bootstrap entry in the maintenance log), print exactly this line: `No project guidance yet: run /ticket-init`; otherwise print nothing. The hint is never a stop and never a question of the flow, it starts nothing and takes no flow slot. Any failure (a non-zero exit, `Requires Python 3.14+`, output that is not JSON, a denied call, which is never retried or worked around) prints nothing, and the flow goes on.
6. **Retrospective trigger.** Merged tickets may have made a retrospective due (`retro.every`, or `retro.firstAfter` while there is no retrospective yet, `references/maintenance.md` next to the `ticket` skill). Run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" due --kind retro --fetch --cwd <root>` (`--fetch` brings `origin/<base>` up to date first, so tickets merged on GitHub count; `<root>` is the main checkout). On `"due": true`, by host (section 0 step 3 for `/ticket`, the environment rule of `/ticket-retro` section 0 for the flow; the environment only): host `orca` or `iterm`: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --maint retro --cwd <root>`, which opens the retrospective in its own tab and worktree; the flow does not wait for it; with host `plain` (no Orca or iTerm2: a cloud task, a CI job) run the retrospective in this session with the `ticket-retro` skill and `--force` (`/ticket-retro --force`); its section 3 headless path creates the worktree, and the retrospective's own questions are its own. Then print exactly one line: `Retrospective opened: <branch>` (the `branch` line of the launch output), `Retrospective run in this session: <branch> (<merged as <sha> | PR <url> | no tickets | aborted>)`, `Retrospective not due: <reason>` (the `reason` of `due`) or `Warning: retrospective trigger failed: <message>; continuing`. An abort or a failure of the retrospective run in this session is that warning line too. A non-zero exit, output that is not JSON, `Requires Python 3.14+`, a launch refusal (a retrospective is already running, or the PR of the last one is still open) or a denied call (never retried or worked around) is that warning line: never a stop and never a question of this section (a gate prompt is answered by the developer as always); the flow then carries on exactly as without the trigger. `retro.enabled: false` makes `due` answer not due, so nothing launches. A re-run is safe: a running launch makes `due` answer not due. The trigger is not part of `--status`, `--skip` or `--retry`, which end before it. With `--dry-run` run only the `due` command and print what would launch or run (`Retrospective due: <reason>` or the not-due line); never launch or run it.
7. Fill the free slots (section 2) until full or nothing is ready.
8. End condition: nothing launched, nothing holds a slot and nothing waits for review: print the final report and end. With `--once`, print the report and end. Otherwise start the wait (section 3) and end the turn.

`--dry-run`: steps 1 to 6 (the status call refreshes an existing state and creates none; step 6 only checks), then run the pick of section 2 and show the choice, the mode and the launch plan (`flow.py launch ... --mode <mode> --dry-run`) without launching. Nothing else is saved.

## 2. Pick

Follow `references/flow.md`, "Pick" (Jira flow) or "Pick: files" (file flow). In short:

1. Candidates.
   - File flow: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/flow.py" candidates --parent PARENT`. It prints one JSON line: `tickets` in pick order, each with `key`, `title`, `rank`, `blockedBy`, `file`, `ready` and the `reason` it is not ready (the hard filter, already applied), and `ready` (the keys left). Read the `ticket.md` of each ready ticket, in order, until the judgement step keeps one.
   - Jira flow: run the candidate query with `{parent}` replaced (all pages). Pass the keys of every candidate to `status` once as `--candidate KEY` (repeat the option); keys with a run this flow did not launch come back as `foreign` and are listed, not picked.
2. Apply the hard filter (Jira flow; the file flow's is done) and the judgement step, in order. Take the first ticket left.
3. Nothing left: say why (the most useful blocker first) and stop picking.
4. Otherwise decide the ticket's mode from the issue or `ticket.md` you just read, with the rules in [modes.md section 4](../ticket/references/modes.md#4-decision-rules-d2): rule 2 (config `mode` other than `auto`, used as is) and rules 3 to 6 with the config `riskPaths`, `escalationExtra` and `modeRules`. Take the heavier mode when unsure. Then launch: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/flow.py" launch --parent PARENT KEY --summary "<summary or title>" --reason "<pick reason>; mode <mode>: <reason>" --mode <mode>`. Remote Control follows the config (`flow.remoteControl`, else the top-level `remoteControl`, on by default); add `--no-remote-control` or `--remote-control` only when the user asks to override it. The driver never launches without `--mode`. It refuses a key that is already in the state or has a run, and records the ticket as `launched` only after the launcher succeeded. Print the key, the mode and its reason, and the tab it opened.
5. A failed launch is reported and not retried in this pass, and the developer is notified (section 6). Go on while slots are free.

## 3. Wait

Start the wait with the Bash tool and `run_in_background: true`: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/flow.py" wait --parent PARENT` (absolute path). It polls with `gh` and git every `flow.pollSeconds`, and ends with one JSON line on stdout. Print one line ("Waiting for <keys>; this session wakes when a slot frees or a run needs attention. Closing it stops the flow; `/ticket-flow PARENT` continues it.") and end the turn. Do nothing else while it runs.

On wake-up, read the last stdout line of the background command as JSON (`outcome`, `tickets`):

- `slot-free`: the listed runs reached `done`, `merged` or `aborted`. Observe with `status` (for an `aborted` ticket say that `--retry KEY` makes it pickable again). When at least one listed ticket has the status `merged`, run the retrospective trigger of section 1, step 6, before filling the slots (it never stops the flow, and the flow does not wait for the retrospective). Then fill the free slots (section 2) and end as in section 1 step 8.
- `lost-watch`: a run with an open PR lost its PR watch (its session was closed). For each entry whose `capped` is false, reopen the run: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --resume KEY` (the run is resumed with `/ticket KEY --resume`, which restarts the watch). Always pass `--resume`: without it a key whose run is gone would start the ticket again in a new worktree. A refusal ("has no run to resume") means the run already ended: report it and do not launch the key any other way. For a capped entry (3 relaunches already), notify (section 6), say that the ticket is left to the developer and do not relaunch. Then wait again.
- `merged-orphan`: the PR is merged, the run still waits in its worktree, and its PR watch is gone. Same as `lost-watch`: the resume runs the merge cleanup (section 9d), which removes the worktree. A run that is already gone, or an auto-merge (no PR), is never reported here.
- `stale`: a run holding a slot has not changed for `flow.staleHours`. Notify once (section 6; the waiter does not report it again) and wait again. A run waiting for plan approval or for the design choice is never stale: it waits for a person on purpose.
- `error`, a last line that is not JSON, or a killed process: report the message and say that `/ticket-flow PARENT` continues.

## 4. Stop points

The developer decides at these points; the driver never decides for them:

- a Jira flow with missing Jira tools or an unreadable parent, a file flow with no tickets (section 1);
- a failed launch, a failed relaunch, a capped ticket (sections 3 and 6);
- a candidate the judgement step cannot call (for example a dependency that may or may not be met): ask **Pick it** · **Skip it (recommended)** · **Stop**;
- every plan approval, which happens in the launched session, not here (with `autoApprovePlan` in the config the launched session approves the plan itself, under the rules of the ticket skill's section 6; the driver changes nothing about that).

## 5. Status

`--status` makes no Jira call that writes: one `flow.py status --parent PARENT` call (it saves its observation unless another process holds the flow lock, and creates no state), then a table: key, status, mode (`-` when unknown), stage, PR, reason; then `freeSlots` and the reason of `lastPick`. A flow that was never started prints that and nothing else.

## 6. Notifications

Notify with `bash "${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh" "${CLAUDE_PLUGIN_ROOT}/hooks/notify.py" "<PARENT> <event>" "<one line>"`, on: nothing ready while nothing runs (the flow is finished or blocked), `stale`, a launch failure and the third failed relaunch (a capped ticket). A failure is ignored; the report is already printed. `GATED_DEV_NOTIFY=0` disables it.
