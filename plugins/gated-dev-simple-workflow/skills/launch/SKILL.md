---
name: launch
description: Open one new Claude Code session per ticket, each running /ticket <KEY>, in new Orca or iTerm2 tabs. Use when the user asks to "launch", "open sessions for" or "start in parallel" several tickets, or all ticket files that have no run yet (--all). With a Jira or GitHub tracker configured, any issue key (GH-<n> for GitHub) can be launched; --all still lists only ticket files. A ticket with a run is reopened in its worktree with --resume (a finished run then watches its PR again). Only opens tabs; the pipeline itself runs in each new session.
---

# Launch ticket sessions

Script: `${CLAUDE_PLUGIN_ROOT}/scripts/launch.py` (Python 3.14+; opens tabs in
Orca with the `orca` CLI or in iTerm2 with `osascript`).

**No Python 3.14 (first use).** When a script exits 3 with a line starting `Requires Python 3.14+`, do not stop at once. When the line names `GATE_INFRA_PYTHON`, there is nothing to create: show it and stop. Otherwise ask with `AskUserQuestion`: **Create `.gep-sw-venv` now (recommended)** · **Abort**. `--auto-approve` does not answer this question. Create: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/bootstrap.sh" --cwd <root>` (`<root>` is the main checkout, the first `worktree` entry of `git worktree list --porcelain`; add `--force` when the line says `bootstrap.sh --force`), print its JSON line, run the failed command again and go on. Abort, a bootstrap exit 3 (no `uv`) or any other failure, or a second `Requires Python 3.14+`: show the line and stop. The question may come at the dry run of step 1, because that is the start of the launch.

1. Run a dry run first and show the user what would open:

   ```bash
   bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --dry-run KEY-1 KEY-2
   bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --dry-run --all
   bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --dry-run --mode light KEY-3
   ```

2. Ask the user to confirm (each tab starts a new Claude session), then run the
   same command without `--dry-run`. Sessions start with Remote Control by
   default (config `remoteControl`, `true`); add `--no-remote-control` only
   when the user asks for sessions without it (or `--remote-control` to force
   it on when the config turned it off).
3. Report per key what opened (`mode`, `title`) and any error line verbatim.

Ticket mode (`--mode heavy|medium|light`, applies to every key of the call):
pass it only when the user names a mode. The session then starts as
`claude --model <modes.<mode>.session>` (defaults: heavy `opus`, medium and
light `sonnet`; override in `.claude/gated-dev-simple-workflow/config.json`) with
`/ticket <KEY> --mode <mode>`. Without `--mode` there is no `--model`: the
session starts on the default model and decides the mode itself. A ticket
with a run is resumed on the session model of the mode recorded in its
`state.json` (no `--model` when the run recorded none); `--mode` for such a
ticket is refused, since the recorded mode wins. Each key's dry-run block
shows `mode:` (the mode, `decided by the session`, or `not recorded` for a
resume without one) and `model:` (the model, or `default`).

Modes: `orca-worktree` (a new Orca worktree on branch `<KEY>/<slug>`; the
session adopts it), `main-checkout` (iTerm2, or Orca with a repo Orca does not
know: the session creates its own git worktree; also used for a key with no `ticket.md` when a tracker or intake rules are configured (the session writes it; the tab is titled with the plain key)), `resume` (the run's worktree,
`/ticket <KEY> --resume`; for a finished run that restarts the PR watch).

Without a tracker, a `KEY` whose `ticket.md` the main checkout lacks is read
from `origin/<base>` as last fetched (the launcher does not fetch for it);
`--all` still lists the main checkout only.

With a GitHub tracker, `GH-<n>` keys can be launched without a `ticket.md`
(the session fetches the issue; a launch by hand has no author check, unlike
`/ticket-flow`). `--all` still lists only ticket files.

Outside Orca and iTerm2 the script refuses to open tabs (exit 1); `--dry-run`
works anywhere. Never edit ticket files or worktrees from this skill.
