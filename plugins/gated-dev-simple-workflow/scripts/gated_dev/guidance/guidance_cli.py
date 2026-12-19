"""Command line of the project guidance layer.

    guidance.py check [--cwd DIR]
    guidance.py init  [--cwd DIR]

`check` prints one JSON object per problem of the files under `<workflowDir>/guidance/` (`file`, `line`, `reason`) and exits 1;
without problems, or without the directory, it prints nothing and exits 0. `init` creates the missing files and prints
`{"created": "<file>"}` for each. Usage errors print `{"outcome": "usage"}` and exit 2; other failures (not a git repository,
an invalid config) print `{"outcome": "error"}` and exit 2.
"""

import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from gated_dev.guidance.guidance_dir import GuidanceDir
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.guidance_scaffold import GuidanceScaffold
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class GuidanceCli:
    """Parses the arguments and runs one guidance command."""

    COMMANDS = ("check", "init")

    USAGE = """Usage: guidance.py <command> [--cwd DIR]

    check   print one JSON line per problem of the guidance files (file, line, reason); exit 1 when there are any
    init    create the missing guidance files (spec.md, plan.md, dev.md, review.md); existing files are never changed

      --cwd DIR   a directory inside the checkout whose guidance files to read or write (default: current);
                  the settings (workflowDir) come from the main checkout of the repository"""

    @classmethod
    def parse_args(cls, argv: Sequence[str]) -> dict:
        """Raises LaunchError with a usage message."""
        opts: dict = {"command": None, "cwd": None, "help": False}
        i = 0
        while i < len(argv):
            a = argv[i]
            if a in ("--help", "-h"):
                opts["help"] = True
            elif a == "--cwd":
                i += 1
                if i >= len(argv) or not argv[i] or argv[i].startswith("--"):
                    raise LaunchError("--cwd needs a value")
                opts["cwd"] = argv[i]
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

    def _directory(self, cwd: str) -> tuple[Path, str]:
        """The guidance directory of the checkout `cwd` is in, and its repo-relative label.

        The files are those of that checkout (a linked worktree has its own); `workflowDir` comes from the main checkout's config.
        """
        top = str(self.run("git", ["-C", cwd, "rev-parse", "--show-toplevel"]).stdout).strip()
        project = TicketProject(TicketProject.find_root(cwd=cwd, run=self.run), self.run)
        workflow_dir = project.read_config()["workflowDir"]
        if project.config_notice:
            self.err(project.config_notice)
        return Path(top) / workflow_dir / GuidanceRoles.DIRECTORY, f"{workflow_dir}/{GuidanceRoles.DIRECTORY}"

    def execute(self, opts: dict) -> int:
        directory, label = self._directory(opts["cwd"] or os.getcwd())
        if opts["command"] == "init":
            for created in GuidanceScaffold(directory, label).create():
                self.out(json.dumps({"created": created}))
            return 0
        problems = GuidanceDir(directory, label).problems()
        for problem in problems:
            self.out(problem.json())
        return 1 if problems else 0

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
        except (LaunchError, OSError) as error:
            out(json.dumps({"outcome": "error", "message": str(error)}))
            return 2


def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
    """Module-level entry point: runs `GuidanceCli.main`."""
    return GuidanceCli.main(argv, **kwargs)
