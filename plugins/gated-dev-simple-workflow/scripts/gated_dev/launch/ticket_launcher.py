"""Opens the session tab for a ticket."""

import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.launch.orca_worktrees import OrcaWorktrees
from gated_dev.launch.origin_tickets import OriginTickets
from gated_dev.launch.terminal_commands import TerminalCommands
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch.tracker_config import TrackerConfig
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class TicketLauncher:
    """Plans and opens one Claude Code session tab per ticket."""

    @staticmethod
    def launch_tab(
        *,
        host: str | None,
        cwd: str,
        key: str,
        args: Sequence[str] = (),
        remote_control: bool = False,
        summary: Any = None,
        selector: str | None = None,
        model: str | None = None,
        prompt: str | None = None,
        env: Mapping[str, str] | None = None,
        run: ProcessRunner.Run = ProcessRunner.default_run,
        log: Callable[[str], None] = lambda line: None,
    ) -> dict:
        """Opens one tab running the session command.

        `host` is `orca` or `iterm`; `selector` is the Orca worktree to open the tab in (Orca only);
        `model` starts the session with `claude --model <model>` (None: no `--model`); `prompt` is a
        slash command the session runs instead of `/ticket KEY` (see `TerminalCommands.build_shell_command`).
        Returns `{command, title}`.
        """
        env = os.environ if env is None else env
        title = LaunchNaming.session_name(key=key, args=args, summary=summary)
        command = TerminalCommands.build_shell_command(
            cwd=cwd, key=key, args=args, remote_control=remote_control, summary=summary, model=model, prompt=prompt
        )
        if host == "orca":
            created = run(
                "orca",
                TerminalCommands.build_orca_args(
                    cwd=cwd,
                    command=command,
                    key=key,
                    args=args,
                    workspace_id=env.get("ORCA_WORKTREE_ID"),
                    selector=selector,
                    summary=summary,
                ),
            )
            # Orca retitles a tab that runs Claude, so set the title once more.
            handle = ProcessRunner._terminal_handle(created.stdout if created else None)
            if handle:
                try:
                    run("orca", ["terminal", "rename", "--terminal", handle, "--title", title])
                except LaunchError as error:
                    log(f"{key}: could not rename the tab ({error})")
        elif host == "iterm":
            script = TerminalCommands.build_apple_script(command=command, key=key, args=args, session_id=TerminalCommands.iterm_session_id(env), summary=summary)
            run("osascript", [part for line in script.split("\n") for part in ("-e", line)])
        else:
            raise LaunchError(f"unknown host {LaunchNaming._json(host)}")
        return {"command": command, "title": title}

    @classmethod
    def launch_ticket(
        cls,
        *,
        root: str | Path,
        key: str,
        config: Mapping,
        remote_control: bool = False,
        dry_run: bool = False,
        summary: str | None = None,
        parent: str | None = None,
        ticket_mode: str | None = None,
        auto_approve: bool = False,
        auto_merge: bool = False,
        resume_only: bool = False,
        env: Mapping[str, str] | None = None,
        run: ProcessRunner.Run = ProcessRunner.default_run,
        log: Callable[[str], None] = lambda line: None,
    ) -> dict:
        """Plans and (unless `dry_run`) opens the session for one ticket.

        Without a tracker a ticket whose `ticket.md` the main checkout lacks is read from `origin/<base>` as last fetched
        (nothing is fetched for that read).

        `summary` titles the session when there is no `ticket.md` yet (a tracker ticket the session
        will fetch); with a `ticket.md` its title wins. On Orca, a tracker ticket with a `summary`
        gets its worktree before the session starts; `parent` (the tracker parent) resolves
        `baseFromParent` for it.

        `ticket_mode` (heavy, medium or light) starts a new session on `modes.<mode>.session` with
        `/ticket KEY --mode <mode>`; None leaves the mode to the session and starts without
        `--model`. A resume starts on the session model of the mode recorded in the run's
        `state.json` (none recorded: no `--model`); a `ticket_mode` for a ticket with a run raises.

        `auto_approve` adds `--auto-approve` to the `/ticket` prompt, for a new run and a resume alike
        (the session then approves the plan without asking, under the ticket skill's rules).
        `auto_merge` adds `--auto-merge` likewise (no PR: the session merges into the base branch after
        the review).

        `resume_only` refuses a key without a run (LaunchError) instead of starting a new one: the
        flow driver relaunches only runs that exist, and a run whose worktree is gone has ended.

        Returns `{key, mode, ticketMode, model, host, cwd, command, title, base, worktree, note,
        launched}` where `mode` is `resume`, `orca-worktree` or `main-checkout`, `ticketMode` the
        ticket mode (or None) and `model` the session model (or None). A dry run calls only read-only
        commands (`git worktree list`, `git symbolic-ref`, `git rev-parse`, `git show`, `orca repo show`).
        """
        env = os.environ if env is None else env
        root = str(root)
        TicketProject.check_key(key, config)
        if ticket_mode is not None and ticket_mode not in TicketProject.MODE_NAMES:
            raise LaunchError(f"mode must be heavy, medium or light: {LaunchNaming._json(ticket_mode)}")
        host = TerminalCommands.detect_host(env)
        if not host and not dry_run:
            raise LaunchError(f"open sessions from Orca or iTerm2 (TERM_PROGRAM={env.get('TERM_PROGRAM', 'unset')}); --dry-run works anywhere")
        base: dict = {"key": key, "host": host, "base": None, "worktree": None, "note": None}

        if not isinstance(auto_approve, bool):
            raise LaunchError(f"auto_approve must be a boolean: {LaunchNaming._json(auto_approve)}")
        if not isinstance(auto_merge, bool):
            raise LaunchError(f"auto_merge must be a boolean: {LaunchNaming._json(auto_merge)}")
        extra = [*(["--auto-approve"] if auto_approve else []), *(["--auto-merge"] if auto_merge else [])]

        def session_model(mode: str | None) -> str | None:
            return (config.get("modes") or TicketProject.MODE_DEFAULTS)[mode]["session"] if mode else None

        def open_session(plan: dict) -> dict:
            mode = plan.get("ticketMode", ticket_mode)
            args = [*plan["args"], "--mode", mode] if mode and "--resume" not in plan["args"] else plan["args"]
            args = [*args, *extra]
            result = {**base, **plan, "args": args, "ticketMode": mode, "model": session_model(mode), "autoApprove": auto_approve, "autoMerge": auto_merge, "launched": False}
            result["title"] = LaunchNaming.session_name(key=key, args=args, summary=plan["summary"])
            result["command"] = TerminalCommands.build_shell_command(
                cwd=plan["cwd"], key=key, args=args, remote_control=remote_control, summary=plan["summary"], model=result["model"]
            )
            if dry_run:
                return result
            TicketLauncher.launch_tab(
                host=host,
                cwd=plan["cwd"],
                key=key,
                args=args,
                remote_control=remote_control,
                summary=plan["summary"],
                selector=plan.get("selector"),
                model=result["model"],
                env=env,
                run=run,
                log=log,
            )
            return {**result, "launched": True}

        existing = TicketProject(root, run).find_run(key=key, config=config)
        if existing:
            if ticket_mode is not None:
                raise LaunchError(f"{key} has a run; a resume uses its recorded mode, so leave out --mode")
            summary = None
            try:
                summary = TicketProject(existing["path"]).read_ticket(key=key, config=config)["title"]
            except (LaunchError, OSError, ValueError):
                pass
            return open_session(
                {
                    "mode": "resume",
                    "ticketMode": existing.get("mode"),
                    "cwd": existing["path"],
                    "args": ["--resume"],
                    "summary": summary,
                    "note": "run is done; resuming restarts the PR watch" if existing["stage"] == "done" else None,
                    "worktree": existing,
                    "selector": f"path:{existing['path']}",
                }
            )
        if resume_only:
            raise LaunchError(f"{key} has no run to resume (no worktree on a {key}/* branch); nothing opened")

        # Without a ticket.md in the main checkout and without a tracker, the file on origin/<base> is the
        # ticket. Where neither has it, the session's intake writes it (from the tracker or from the project
        # rules), and it decides title and base: start in the main checkout and let the session create
        # the worktree. Without a tracker or rules that is the "no ticket file" error.
        ticket: dict | None = None
        file = Path(root) / config["ticketsDir"] / key / "ticket.md"
        if not file.exists():
            note = None
            if config["tracker"]:
                note = f"no ticket.md yet; the session fetches it from {TrackerConfig.LABELS[config['tracker']['type']]}"
                # The summary names the worktree and the branch; the session's intake writes
                # ticket.md into it and adopts it (kickoff step 5.1).
                if host == "orca" and summary:
                    found = TicketProject(root, run).base_from_parent(parent=parent, config=config)
                    if found is not False:
                        ticket = {"file": None, "title": summary, "base": found}
            else:
                project = TicketProject(root, run)
                origin = OriginTickets(project, config)
                text = origin.read(key)
                if text is not None:
                    ticket = {"file": None, "text": text, **project.parse_ticket(key=key, text=text)}
                elif config["orchestratorRules"]:
                    note = "no ticket.md yet; the session's intake rules write it"
                else:
                    raise LaunchError(f"{key}: no ticket file at {os.path.relpath(file, root)} (nor on {origin.ref} as last fetched)")
            if note and ticket is None:
                return open_session({"mode": "main-checkout", "cwd": root, "args": [], "summary": summary, "note": note})
        if ticket is None:
            ticket = TicketProject(root).read_ticket(key=key, config=config)
        summary = ticket["title"]

        def main_checkout(note: str | None) -> dict:
            return open_session({"mode": "main-checkout", "cwd": root, "args": [], "summary": summary, "note": note})

        if host != "orca":
            return main_checkout(None)
        if not OrcaWorktrees(root, run).orca_has_repo():
            return main_checkout(f"{root} is not an Orca repo; the skill creates a git worktree")

        branch_base = TicketProject(root, run).resolve_base(ticket=ticket, config=config)
        if dry_run:
            argv = OrcaWorktrees(root, run).orca_worktree_args(key=key, title=ticket["title"], base=branch_base, parent=env.get("ORCA_WORKTREE_ID"))
            planned = " ".join(a if LaunchNaming._PLAIN_ARG.fullmatch(a) else LaunchNaming.shell_quote(a) for a in argv)
            return {
                **base,
                "mode": "orca-worktree",
                "ticketMode": ticket_mode,
                "model": session_model(ticket_mode),
                "autoApprove": auto_approve,
                "autoMerge": auto_merge,
                "base": branch_base,
                "cwd": f"<new Orca worktree {argv[argv.index('--name') + 1]}>",
                "title": LaunchNaming.session_name(key=key, summary=summary),
                "command": f"orca {planned}",
                "note": f"then /ticket {' '.join([key, *(['--mode', ticket_mode] if ticket_mode else []), *extra])} in the new worktree",
                "launched": False,
            }
        run("git", ["-C", root, "fetch", "origin", branch_base])
        # A failure from here on must not fall back to the main checkout: the session would create
        # a second worktree.
        worktree = OrcaWorktrees(root, run).create_orca_worktree(key=key, ticket=ticket, config=config, base=branch_base, parent=env.get("ORCA_WORKTREE_ID"), log=log)
        opened = open_session(
            {
                "mode": "orca-worktree",
                "cwd": worktree["path"],
                "args": [],
                "summary": summary,
                "worktree": worktree,
                "selector": worktree["selector"],
            }
        )
        return {**opened, "base": branch_base}
