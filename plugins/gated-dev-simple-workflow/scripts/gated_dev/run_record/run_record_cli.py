"""Command line of the run record.

    run_record.py write --state <path to state.json>
    run_record.py outcome --key <KEY> [--days N] [--cwd DIR]
    run_record.py telemetry --key <KEY> [--dry-run] [--cwd DIR]

`write` derives `run.json` from the state file and the git history and writes it next to the state file. It prints one JSON line,
`{"outcome": "written" | "unchanged", "file": "<repo-relative path of run.json>"}`, and exits 0.

`outcome` looks at what happened to a merged ticket on `origin/<base>` in the days after its merge and prints one JSON line,
`{"reverted": bool, "followUpFixes": int, "ciFailedAfterMerge": bool | null}`, exit 0. Nothing is written. `ciFailedAfterMerge` is
`null` (and one `warning:` line goes to stderr) when `gh` cannot say.

`telemetry` sends the anonymous event of the merged run to the collector of the `telemetry` config, at most once, and prints one JSON
line, `{"outcome": "sent" | "skipped" | "failed", "reason": str | null}`, exit 0. A failed send also prints one `warning:` line on
stderr and adds one entry to `state.warnings`. While telemetry is off it does nothing. `--dry-run` prints the body a send would post
instead, sends nothing and writes nothing.

Usage errors print `{"outcome": "usage"}` and exit 2; other failures (an unreadable state file, git errors, no merge of the key)
print `{"outcome": "error"}` and exit 2.
"""

import json
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.git_common_dir import GitCommonDir
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_error import MaintError
from gated_dev.process_runner import ProcessRunner
from gated_dev.run_record.ci_runs import CiRuns
from gated_dev.run_record.merge_outcome import MergeOutcome
from gated_dev.run_record.run_record_error import RunRecordError
from gated_dev.run_record.run_record_writer import RunRecordWriter
from gated_dev.run_record.ticket_merge import TicketMerge
from gated_dev.telemetry.run_telemetry import RunTelemetry
from gated_dev.telemetry.telemetry import Telemetry
from gated_dev.telemetry.telemetry_error import TelemetryError
from gated_dev.telemetry.telemetry_sink import TelemetrySink
from gated_dev.watch.pr_client import PrClient


class RunRecordCli:
    """Parses the arguments and runs the write, outcome and telemetry commands."""

    COMMANDS = ("write", "outcome", "telemetry")
    VALUE_OPTIONS: ClassVar[dict[str, str]] = {"--state": "state", "--key": "key", "--days": "days", "--cwd": "cwd"}
    FLAG_OPTIONS: ClassVar[dict[str, str]] = {"--dry-run": "dry_run"}
    ALLOWED: ClassVar[dict[str, frozenset[str]]] = {
        "write": frozenset(("state",)),
        "outcome": frozenset(("key", "days", "cwd")),
        "telemetry": frozenset(("key", "dry_run", "cwd")),
    }
    REQUIRED: ClassVar[dict[str, str]] = {"write": "state", "outcome": "key", "telemetry": "key"}
    PLUGIN_JSON = Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"

    USAGE = """Usage: run_record.py <command> [options]

    write    --state PATH
             write run.json next to the state file from the state and the git history of the ticket branch;
             prints {"outcome": "written" | "unchanged", "file": "<repo-relative path of run.json>"}
    outcome  --key KEY [--days N] [--cwd DIR]
             what happened to the merged ticket on origin/<base> in the days after its merge (reads only);
             prints {"reverted": bool, "followUpFixes": int, "ciFailedAfterMerge": bool | null}
    telemetry --key KEY [--dry-run] [--cwd DIR]
             send the anonymous event of the merged run, once, to the collector of the `telemetry` config;
             prints {"outcome": "sent" | "skipped" | "failed", "reason": str | null}

      --state PATH   (write) the state.json of the ticket (inside its worktree)
      --key KEY      (outcome, telemetry) the ticket key
      --days N       (outcome) the period after the merge in days (default: config retro.outcomeDays, 14)
      --dry-run      (telemetry) print the body a send would post, with the configured key; send and write nothing
      --cwd DIR      (outcome, telemetry) a directory inside the repository (default: current)"""

    @classmethod
    def parse_args(cls, argv: Sequence[str]) -> dict:
        """Raises LaunchError with a usage message."""
        opts: dict = {"command": None, "help": False}
        seen: set[str] = set()
        i = 0
        while i < len(argv):
            a = argv[i]
            if a in ("--help", "-h"):
                opts["help"] = True
            elif a in cls.VALUE_OPTIONS:
                i += 1
                if i >= len(argv) or not argv[i] or argv[i].startswith("--"):
                    raise LaunchError(f"{a} needs a value")
                seen.add(cls.VALUE_OPTIONS[a])
                opts[cls.VALUE_OPTIONS[a]] = argv[i]
            elif a in cls.FLAG_OPTIONS:
                seen.add(cls.FLAG_OPTIONS[a])
                opts[cls.FLAG_OPTIONS[a]] = True
            elif a.startswith("-"):
                raise LaunchError(f"unknown option {a}")
            elif opts["command"] is None:
                opts["command"] = a
            else:
                raise LaunchError(f"unexpected argument {a!r}")
            i += 1
        if opts["help"]:
            return opts
        command = opts["command"]
        if command not in cls.COMMANDS:
            raise LaunchError(f"unknown command {command!r}" if command else f"give a command ({', '.join(cls.COMMANDS)})")
        flags = {name: flag for flag, name in (*cls.VALUE_OPTIONS.items(), *cls.FLAG_OPTIONS.items())}
        for name in sorted(seen - cls.ALLOWED[command]):
            raise LaunchError(f"{command}: {flags[name]} does not apply")
        required = cls.REQUIRED[command]
        if required not in opts:
            raise LaunchError(f"{flags[required]} is required")
        if "days" in opts:
            if not re.fullmatch(r"[0-9]+", opts["days"]) or int(opts["days"]) < 1:
                raise LaunchError(f"--days must be a positive integer, got {opts['days']!r}")
            opts["days"] = int(opts["days"])
        return opts

    @staticmethod
    def _write(stream: Any) -> Callable[[str], None]:
        def write(line: str) -> None:
            stream.write(f"{line}\n")
            stream.flush()

        return write

    def __init__(
        self,
        *,
        run: ProcessRunner.Run,
        out: Callable[[str], None],
        err: Callable[[str], None],
        gh_run: Callable[..., str] = PrClient.default_run,
        env: Mapping[str, str] | None = None,
        now: Callable[[], datetime] = LockedStateFile._default_now,
        is_alive: Callable[[int], bool] = LockedStateFile._default_is_alive,
        sink: Callable[[str], TelemetrySink] = TelemetrySink,
    ) -> None:
        self.env = os.environ if env is None else env
        self.now = now
        self.is_alive = is_alive
        self.sink = sink
        self.run = run
        self.gh_run = gh_run
        self.out = out
        self.err = err

    def execute(self, opts: dict) -> int:
        commands = {"write": self._write_record, "outcome": self._outcome, "telemetry": self._telemetry}
        return commands[opts["command"]](opts)

    def _telemetry(self, opts: dict) -> int:
        """Sends the event of the merged run (or, with `--dry-run`, prints it); a failed send is one warning and exit 0."""
        root = TicketProject.find_root(cwd=opts.get("cwd") or os.getcwd(), run=self.run)
        project = TicketProject(root, self.run)
        config = project.read_config()
        TicketProject.check_key(opts["key"], config)
        telemetry = Telemetry(
            config["telemetry"],
            directory=GitCommonDir(root, self.run, TelemetryError).join("gated-dev", "telemetry"),
            env=self.env,
            now=self.now,
            is_alive=self.is_alive,
            sink=self.sink,
        )
        command = RunTelemetry(project, config, opts["key"], telemetry, self.run, self.now)
        if opts.get("dry_run"):
            self.out(command.preview())
            return 0
        result = command.send()
        if result["outcome"] == "failed":
            self.err(f"warning: telemetry not sent: {result['reason']}")
        self.out(json.dumps(result))
        return 0

    def _outcome(self, opts: dict) -> int:
        """Prints the outcome of the merged ticket; a `gh` failure makes `ciFailedAfterMerge` null with one warning."""
        root = TicketProject.find_root(cwd=opts.get("cwd") or os.getcwd(), run=self.run)
        project = TicketProject(root, self.run)
        config = project.read_config()
        TicketProject.check_key(opts["key"], config)
        base = BaseBranch(root, self.run, project.resolve_base(ticket={}, config=config))
        ticket = TicketMerge(base, config["ticketsDir"], opts["key"])
        merge = ticket.find()
        days = opts.get("days") or config["retro"]["outcomeDays"]
        outcome = MergeOutcome(base, opts["key"], merge, ticket.files(merge["commit"]), days)
        try:
            ci = CiRuns(self.gh_run, root, base.name).failed(outcome.ci_commits())
        except (RuntimeError, OSError, ValueError) as error:
            ci = None
            self.err(f"warning: ciFailedAfterMerge unknown: {' '.join(str(error).split())}")
        self.out(json.dumps(outcome.result(ci)))
        return 0

    def _write_record(self, opts: dict) -> int:
        writer = RunRecordWriter(
            Path(opts["state"]),
            run=self.run,
            plugin_json=self.PLUGIN_JSON,
            now=lambda: datetime.now(UTC),
            home=os.path.expanduser("~"),
        )
        outcome, _ = writer.write()
        self.out(json.dumps({"outcome": outcome, "file": writer.relative_file()}))
        return 0

    @classmethod
    def main(
        cls,
        argv: Sequence[str] | None = None,
        *,
        run: ProcessRunner.Run = ProcessRunner.default_run,
        gh_run: Callable[..., str] = PrClient.default_run,
        env: Mapping[str, str] | None = None,
        now: Callable[[], datetime] = LockedStateFile._default_now,
        is_alive: Callable[[int], bool] = LockedStateFile._default_is_alive,
        sink: Callable[[str], TelemetrySink] = TelemetrySink,
        out: Callable[[str], None] | None = None,
        err: Callable[[str], None] | None = None,
    ) -> int:
        """Runs the CLI; returns the exit code."""
        argv = sys.argv[1:] if argv is None else argv
        out = out or cls._write(sys.stdout)
        err = err or cls._write(sys.stderr)
        try:
            opts = cls.parse_args(argv)
        except LaunchError as error:
            out(json.dumps({"outcome": "usage", "message": str(error)}))
            err(cls.USAGE)
            return 2
        if opts["help"]:
            out(cls.USAGE)
            return 0
        try:
            return cls(run=run, out=out, err=err, gh_run=gh_run, env=env, now=now, is_alive=is_alive, sink=sink).execute(opts)
        except (RunRecordError, TelemetryError, MaintError, LaunchError, OSError) as error:
            out(json.dumps({"outcome": "error", "message": str(error)}))
            return 2


def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
    """Module-level entry point: runs `RunRecordCli.main`."""
    return RunRecordCli.main(argv, **kwargs)
