"""Command line of the launcher.

    launch.py [--dry-run] [--[no-]remote-control] [--mode MODE] [--auto-approve] [--auto-merge] KEY...
    launch.py [--dry-run] [--[no-]remote-control] [--mode MODE] [--auto-approve] [--auto-merge] --all
    launch.py --ensure-config [--dry-run] [--cwd DIR]
    launch.py --maint KIND [--dry-run] [--[no-]remote-control] [--cwd DIR]

`--ensure-config` prints `python:` lines: the interpreter in use and, for a broken `.gep-sw-venv`, how to fix it.
"""

import os
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Any

from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.launch.ticket_launcher import TicketLauncher
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.maint.maint_launcher import MaintLauncher
from gated_dev.process_runner import ProcessRunner
from gated_dev.project_python import ProjectPython
from gated_dev.watch.pr_client import PrClient


class LaunchCli:
    """Parses the arguments and runs the launcher for each ticket."""

    # Arguments of the `/ticket` prompt. `--mode` takes one of MODES as its value.
    ALLOWED_ARGS = frozenset(("--resume", "--mode", "--auto-approve", "--auto-merge"))
    MODES = TicketProject.MODE_NAMES

    USAGE = """Usage: launch.py [--dry-run] [--[no-]remote-control] [--mode MODE] [--auto-approve] [--auto-merge] [--resume] (KEY... | --all)
           launch.py --ensure-config [--dry-run] [--cwd DIR]
           launch.py --maint KIND [--dry-run] [--[no-]remote-control] [--cwd DIR]

    Opens one Claude Code session per ticket, running /ticket <KEY>, in a new
    Orca or iTerm2 tab. A ticket with a run is resumed in its worktree.

      KEY...            tickets to open (<ticketsDir>/<KEY>/ticket.md, or a Jira key when "tracker" is configured)
      --all             every ticket file in the main checkout that has no run yet
      --dry-run         print what would be opened; run nothing
      --remote-control  start each session with --remote-control (default: config remoteControl, true)
      --no-remote-control
                        start each session without --remote-control
      --mode MODE       heavy, medium or light for every key: the session starts on
                        modes.<MODE>.session (claude --model) and gets /ticket KEY --mode MODE;
                        without it the session decides the mode. Refused for a key with a run
                        (a resume uses the run's recorded mode)
      --auto-approve    pass --auto-approve to /ticket: the plan is approved without asking
                        (unless it lists gated operations); also for a resumed run
      --auto-merge      pass --auto-merge to /ticket: no PR; after the review the branch is
                        merged into its base branch and the run closes; also for a resume
      --resume          only resume: a key without a run is refused instead of starting a new run
      --ensure-config   open nothing: create the config file, or add the keys it lacks with
                        their defaults, and check it (with --dry-run only check it); also
                        reports the Python in use and whether .gep-sw-venv is healthy
      --maint KIND      open no ticket: start a maintenance session of KIND (retro, claude-md or
                        bootstrap)
                        in a new worktree on maint/<KIND>-<id> from origin/<base>, running the
                        kind's command on models.retro, models.claudeMd or models.bootstrap;
                        refused while a session of KIND is running or its PR is open. Takes only
                        --dry-run, --[no-]remote-control and --cwd
      --cwd DIR         a directory inside the repository (default: current)"""

    @staticmethod
    def parse_args(argv: Sequence[str]) -> dict:
        opts: dict = {"keys": [], "all": False, "dryRun": False, "remoteControl": None, "cwd": None, "mode": None, "autoApprove": False, "autoMerge": False, "resumeOnly": False, "ensureConfig": False, "help": False}
        i = 0
        while i < len(argv):
            a = argv[i]
            if a == "--all":
                opts["all"] = True
            elif a in ("--dry-run", "-n"):
                opts["dryRun"] = True
            elif a == "--remote-control":
                opts["remoteControl"] = True
            elif a == "--no-remote-control":
                opts["remoteControl"] = False
            elif a == "--auto-approve":
                opts["autoApprove"] = True
            elif a == "--auto-merge":
                opts["autoMerge"] = True
            elif a == "--resume":
                opts["resumeOnly"] = True
            elif a == "--ensure-config":
                opts["ensureConfig"] = True
            elif a in ("--help", "-h"):
                opts["help"] = True
            elif a == "--cwd":
                i += 1
                if i >= len(argv) or not argv[i]:
                    raise LaunchError("--cwd needs a directory")
                opts["cwd"] = argv[i]
            elif a == "--mode":
                i += 1
                if i >= len(argv) or argv[i] not in LaunchCli.MODES:
                    raise LaunchError("--mode needs heavy, medium or light")
                opts["mode"] = argv[i]
            elif a == "--maint":
                i += 1
                if i >= len(argv) or not argv[i] or argv[i].startswith("-"):
                    raise LaunchError("--maint needs a kind (retro, claude-md or bootstrap)")
                try:
                    MaintKinds().spec(argv[i])
                except MaintError as error:
                    raise LaunchError(f"--maint: {error}") from None
                opts["maint"] = argv[i]
            elif a.startswith("-"):
                raise LaunchError(f"unknown option {a}")
            else:
                opts["keys"].append(a)
            i += 1
        # "maint" is in the options only when --maint is given.
        if opts.get("maint") is not None and not opts["help"]:
            if opts["keys"] or opts["all"] or opts["mode"] or opts["resumeOnly"] or opts["autoApprove"] or opts["autoMerge"] or opts["ensureConfig"]:
                raise LaunchError("--maint takes only --dry-run, --[no-]remote-control and --cwd (no ticket keys, --all, --mode, --resume, --auto-approve, --auto-merge or --ensure-config)")
            return opts
        if opts["ensureConfig"] and not opts["help"]:
            if [a for a in argv if a not in ("--ensure-config", "--dry-run", "-n", "--cwd", opts["cwd"])]:
                raise LaunchError("--ensure-config takes only --cwd and --dry-run")
            return opts
        if not opts["help"] and opts["all"] == bool(opts["keys"]):
            raise LaunchError("give ticket keys or --all (not both)")
        if opts["resumeOnly"] and (opts["all"] or opts["mode"]):
            raise LaunchError("--resume takes ticket keys, without --all or --mode")
        return opts


    @classmethod
    def check_ticket_args(cls, args: Sequence[str]) -> None:
        """Raises unless every `/ticket` argument is allowed; `--mode` must be followed by a mode name."""
        i = 0
        while i < len(args):
            arg = args[i]
            if arg not in cls.ALLOWED_ARGS:
                raise LaunchError(f"Argument not allowed: {LaunchNaming._json(arg)}")
            if arg == "--mode":
                i += 1
                if i >= len(args) or args[i] not in cls.MODES:
                    raise LaunchError(f"--mode needs heavy, medium or light: {LaunchNaming._json(args[i] if i < len(args) else None)}")
            i += 1


    @staticmethod
    def describe(r: Mapping) -> str:
        lines = [f"{r['key']}: {r['mode']}{' (opened)' if r['launched'] else ''}"]
        if "host" in r:
            lines.append(f"  host:    {r['host'] or 'none (dry run only)'}")
        if r.get("base"):
            lines.append(f"  base:    {r['base']}")
        if r.get("cwd"):
            lines.append(f"  cwd:     {r['cwd']}")
        if r.get("title"):
            lines.append(f"  title:   {r['title']}")
        if "ticketMode" in r:
            lines.append(f"  mode:    {r['ticketMode'] or ('not recorded' if r['mode'] == 'resume' else 'decided by the session')}")
            lines.append(f"  model:   {r.get('model') or 'default'}")
        if r.get("autoApprove"):
            lines.append("  plan:    auto-approved (--auto-approve)")
        if r.get("autoMerge"):
            lines.append("  merge:   into the base branch after review, no PR (--auto-merge)")
        if r.get("command"):
            lines.append(f"  command: {r['command']}")
        if r.get("note"):
            lines.append(f"  note:    {r['note']}")
        return "\n".join(lines)


    @staticmethod
    def describe_maint(r: Mapping) -> str:
        """The text form of a `MaintLauncher.launch` result."""
        lines = [f"{r['flowKey']}: {r['mode']}{' (opened)' if r['launched'] else ''}"]
        rows = [
            ("host", r["host"] or "none (dry run only)"),
            ("base", f"{r['base']} at {r['baseCommit'][:7]}"),
            ("branch", r["branch"]),
            ("worktree", r["worktree"]),
            ("title", r["title"]),
            ("model", r["model"]),
            ("command", r["command"]),
            ("creates", r.get("worktreeCommand")),
            ("note", r["note"]),
        ]
        lines.extend(f"  {label + ':':<10}{value}" for label, value in rows if value)
        return "\n".join(lines)


    @staticmethod
    def _write(stream: Any) -> Callable[[str], None]:
        def write(line: str) -> None:
            stream.write(f"{line}\n")
            stream.flush()

        return write


    @classmethod
    def main(
        cls,
        argv: Sequence[str] | None = None,
        *,
        env: Mapping[str, str] | None = None,
        run: ProcessRunner.Run = ProcessRunner.default_run,
        out: Callable[[str], None] | None = None,
        err: Callable[[str], None] | None = None,
        gh_run: Callable[..., str] = PrClient.default_run,
        now: Callable[[], datetime] = LockedStateFile._default_now,
        is_alive: Callable[[int], bool] = LockedStateFile._default_is_alive,
    ) -> int:
        """Runs the CLI; returns the exit code. `gh_run`, `now` and `is_alive` serve `--maint` only."""
        argv = sys.argv[1:] if argv is None else argv
        env = os.environ if env is None else env
        out = out or LaunchCli._write(sys.stdout)
        err = err or LaunchCli._write(sys.stderr)
        try:
            opts = LaunchCli.parse_args(argv)
        except LaunchError as error:
            err(f"{error}\n\n{LaunchCli.USAGE}")
            return 2
        if opts["help"]:
            out(LaunchCli.USAGE)
            return 0
        try:
            root = TicketProject.find_root(cwd=opts["cwd"] or os.getcwd(), run=run)
            project = TicketProject(root, run)
            notice = None if opts["dryRun"] else project.ensure_config()
            config = project.read_config()
        except (LaunchError, OSError) as error:
            err(str(error))
            return 1
        for line in (notice, project.config_notice):
            if line:
                err(line)
        if opts["ensureConfig"]:
            for line in ProjectPython(root, executable=sys.executable, version=tuple(sys.version_info[:3]), env=env, run=run).lines():
                out(line)
            return 0
        remote_control = config["remoteControl"] if opts["remoteControl"] is None else opts["remoteControl"]
        if opts.get("maint"):
            launcher = MaintLauncher(root=root, config=config, env=env, run=run, gh_run=gh_run, now=now, is_alive=is_alive, log=err)
            try:
                out(LaunchCli.describe_maint(launcher.launch(opts["maint"], remote_control=remote_control, dry_run=opts["dryRun"])))
            except (LaunchError, MaintError, OSError) as error:
                err(f"maint {opts['maint']}: {error}")
                return 1
            return 0
        keys = opts["keys"]
        if opts["all"]:
            keys = []
            for key in TicketProject(root, run).list_ticket_keys(config=config):
                try:
                    if not TicketProject(root, run).find_run(key=key, config=config):
                        keys.append(key)
                except LaunchError:
                    pass
            if not keys:
                out(f"no ticket without a run in {config['ticketsDir']}")
                return 0
        failed = 0
        for key in keys:
            try:
                result = TicketLauncher.launch_ticket(
                    root=root,
                    key=key,
                    config=config,
                    remote_control=remote_control,
                    dry_run=opts["dryRun"],
                    ticket_mode=opts["mode"],
                    auto_approve=opts["autoApprove"],
                    auto_merge=opts["autoMerge"],
                    resume_only=opts["resumeOnly"],
                    env=env,
                    run=run,
                    log=err,
                )
                out(LaunchCli.describe(result))
            except (LaunchError, OSError) as error:
                failed += 1
                err(f"{key}: {error}")
        return 1 if failed else 0


def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
    """Module-level entry point: runs `LaunchCli.main`."""
    return LaunchCli.main(argv, **kwargs)
