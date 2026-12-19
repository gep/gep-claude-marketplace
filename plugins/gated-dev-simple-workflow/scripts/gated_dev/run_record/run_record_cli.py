"""Command line of the run record.

    run_record.py write --state <path to state.json>

`write` derives `run.json` from the state file and the git history and writes it next to the state file. It prints one JSON line,
`{"outcome": "written" | "unchanged", "file": "<repo-relative path of run.json>"}`, and exits 0. Usage errors print
`{"outcome": "usage"}` and exit 2; other failures (an unreadable state file, git errors) print `{"outcome": "error"}` and exit 2.
"""

import json
import os
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner
from gated_dev.run_record.run_record_error import RunRecordError
from gated_dev.run_record.run_record_writer import RunRecordWriter


class RunRecordCli:
    """Parses the arguments and runs the write command."""

    COMMANDS = ("write",)
    PLUGIN_JSON = Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"

    USAGE = """Usage: run_record.py write --state <path to state.json>

    write   write run.json next to the state file from the state and the git history of the ticket branch;
            prints {"outcome": "written" | "unchanged", "file": "<repo-relative path of run.json>"}

      --state PATH   the state.json of the ticket (inside its worktree)"""

    @classmethod
    def parse_args(cls, argv: Sequence[str]) -> dict:
        """Raises LaunchError with a usage message."""
        opts: dict = {"command": None, "state": None, "help": False}
        i = 0
        while i < len(argv):
            a = argv[i]
            if a in ("--help", "-h"):
                opts["help"] = True
            elif a == "--state":
                i += 1
                if i >= len(argv) or not argv[i] or argv[i].startswith("--"):
                    raise LaunchError("--state needs a value")
                opts["state"] = argv[i]
            elif a.startswith("-"):
                raise LaunchError(f"unknown option {a}")
            elif opts["command"] is None:
                opts["command"] = a
            else:
                raise LaunchError(f"unexpected argument {a!r}")
            i += 1
        if opts["help"]:
            return opts
        if opts["command"] not in cls.COMMANDS:
            command = opts["command"]
            raise LaunchError(f"unknown command {command!r}" if command else f"give a command ({', '.join(cls.COMMANDS)})")
        if not opts["state"]:
            raise LaunchError("--state is required")
        return opts

    @staticmethod
    def _write(stream: Any) -> Callable[[str], None]:
        def write(line: str) -> None:
            stream.write(f"{line}\n")
            stream.flush()

        return write

    def __init__(self, *, run: ProcessRunner.Run, out: Callable[[str], None], err: Callable[[str], None]) -> None:
        self.run = run
        self.out = out
        self.err = err

    def execute(self, opts: dict) -> int:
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
            return cls(run=run, out=out, err=err).execute(opts)
        except (RunRecordError, LaunchError, OSError) as error:
            out(json.dumps({"outcome": "error", "message": str(error)}))
            return 2


def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
    """Module-level entry point: runs `RunRecordCli.main`."""
    return RunRecordCli.main(argv, **kwargs)
