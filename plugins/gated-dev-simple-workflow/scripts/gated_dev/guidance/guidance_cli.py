"""Command line of the project guidance layer.

    guidance.py check [--retro --corpus FILE --report PATH] [--cwd DIR]
    guidance.py init  [--cwd DIR]

`check` prints one JSON object per problem of the files under `<workflowDir>/guidance/` (`file`, `line`, `reason`) and exits 1;
without problems, or without the directory, it prints nothing and exits 0. With `--retro` (the check of a retrospective
worktree) it also compares the checkout with `git merge-base HEAD origin/<base>` (`RetroCheck`): `--corpus` is the document
`maint.py corpus --kind retro` printed (its ticket keys are the evidence a rule or a config proposal may cite), `--report` the
repo-relative `<workflowDir>/retro/retro-<n>.md` of this run; a changed `<workflowDir>/config-proposals.json` is checked too
(its problems have no line). Format problems are printed first. `init` creates the missing files and prints
`{"created": "<file>"}` for each. Usage errors print `{"outcome": "usage"}` and exit 2; other failures (not a git repository,
an invalid config, an invalid corpus or report path, a missing base branch) print `{"outcome": "error"}` and exit 2.
"""

import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from gated_dev.guidance.guidance_dir import GuidanceDir
from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.guidance_scaffold import GuidanceScaffold
from gated_dev.guidance.retro_check import RetroCheck
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class GuidanceCli:
    """Parses the arguments and runs one guidance command."""

    COMMANDS = ("check", "init")

    USAGE = """Usage: guidance.py <command> [options]

    check   print one JSON line per problem of the guidance files (file, line, reason); exit 1 when there are any
    init    create the missing guidance files (spec.md, plan.md, dev.md, review.md); existing files are never changed

      --cwd DIR       a directory inside the checkout whose guidance files to read or write (default: current);
                      the settings (workflowDir) come from the main checkout of the repository
      --retro         check only: also compare the checkout with its merge base on origin/<base> (a retrospective
                      may change only the guidance files, its report, the maintenance log and
                      <workflowDir>/config-proposals.json, never a (manual) rule; each new or changed rule needs this
                      run's origin, two ticket keys of the corpus, no forbidden phrase; each new proposal needs an
                      allowed key, a valid value and two ticket keys of the corpus, and earlier proposals stay)
      --corpus FILE   with --retro: the JSON document maint.py corpus --kind retro printed
      --report PATH   with --retro: the report of this run, <workflowDir>/retro/retro-<n>.md"""

    VALUE_OPTIONS = ("--cwd", "--corpus", "--report")

    @classmethod
    def parse_args(cls, argv: Sequence[str]) -> dict:
        """Raises LaunchError with a usage message."""
        opts: dict = {"command": None, "cwd": None, "retro": False, "corpus": None, "report": None, "help": False}
        i = 0
        while i < len(argv):
            a = argv[i]
            if a in ("--help", "-h"):
                opts["help"] = True
            elif a == "--retro":
                opts["retro"] = True
            elif a in cls.VALUE_OPTIONS:
                i += 1
                if i >= len(argv) or not argv[i] or argv[i].startswith("--"):
                    raise LaunchError(f"{a} needs a value")
                opts[a[2:]] = argv[i]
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
        if opts["retro"]:
            if opts["command"] != "check":
                raise LaunchError("--retro applies to check only")
            if opts["corpus"] is None or opts["report"] is None:
                raise LaunchError("--retro needs --corpus FILE and --report PATH")
        else:
            for name in ("corpus", "report"):
                if opts[name] is not None:
                    raise LaunchError(f"--{name} applies to check --retro only")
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

    def _checkout(self, cwd: str) -> tuple[Path, TicketProject, dict]:
        """The top of the checkout `cwd` is in, the project of its main checkout and that checkout's config.

        The files are those of the checkout (a linked worktree has its own); `workflowDir` comes from the main checkout's config.
        """
        top = str(self.run("git", ["-C", cwd, "rev-parse", "--show-toplevel"]).stdout).strip()
        project = TicketProject(TicketProject.find_root(cwd=cwd, run=self.run), self.run)
        config = project.read_config()
        if project.config_notice:
            self.err(project.config_notice)
        return Path(top), project, config

    def execute(self, opts: dict) -> int:
        top, project, config = self._checkout(opts["cwd"] or os.getcwd())
        workflow_dir = config["workflowDir"]
        directory, label = top / workflow_dir / GuidanceRoles.DIRECTORY, f"{workflow_dir}/{GuidanceRoles.DIRECTORY}"
        if opts["command"] == "init":
            for created in GuidanceScaffold(directory, label).create():
                self.out(json.dumps({"created": created}))
            return 0
        retro: list[GuidanceProblem] = []
        if opts["retro"]:
            retro = RetroCheck(
                top=top,
                workflow_dir=workflow_dir,
                base_ref=f"origin/{project.resolve_base(ticket={}, config=config)}",
                corpus_keys=self._corpus_keys(opts["corpus"]),
                report=opts["report"],
                run=self.run,
            ).problems()
        problems = GuidanceDir(directory, label).problems() + retro
        for problem in problems:
            self.out(problem.json())
        return 1 if problems else 0

    def _corpus_keys(self, file: str) -> frozenset[str]:
        """The ticket keys of a corpus document (`tickets[*].key`); raises LaunchError naming the file when it is not one."""
        try:
            document = json.loads(Path(file).read_text(encoding="utf-8"))
        except OSError as error:
            raise LaunchError(f"{file}: cannot read the corpus ({error.strerror or error})") from None
        except ValueError as error:
            raise LaunchError(f"{file}: the corpus is not JSON ({error})") from None
        tickets = document.get("tickets") if isinstance(document, dict) else None
        if not isinstance(tickets, list):
            raise LaunchError(f"{file}: the corpus needs a tickets list (the output of maint.py corpus --kind retro)")
        keys = [ticket.get("key") if isinstance(ticket, dict) else None for ticket in tickets]
        if not all(isinstance(key, str) and key for key in keys):
            raise LaunchError(f"{file}: every entry of tickets needs a key (a non-empty string)")
        return frozenset(keys)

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
