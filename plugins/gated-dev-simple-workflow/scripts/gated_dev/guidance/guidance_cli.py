"""Command line of the project guidance layer.

    guidance.py check [--retro --corpus FILE --report PATH] [--cwd DIR]
    guidance.py check --bootstrap --prs FILE --report PATH [--files DIR] [--cwd DIR]
    guidance.py init  [--cwd DIR]

`check` prints one JSON object per problem of the files under `<workflowDir>/guidance/` (`file`, `line`, `reason`) and exits 1;
without problems, or without the directory, it prints nothing and exits 0. With `--retro` (the check of a retrospective
worktree) it also compares the checkout with `git merge-base HEAD origin/<base>` (`RetroCheck`): `--corpus` is the document
`maint.py corpus --kind retro` printed (its ticket keys are the evidence a rule, a config proposal or a plugin note may
cite), `--report` the repo-relative `<workflowDir>/retro/retro-<n>.md` of this run, which needs its `## Notes for the plugin`
section: `None`, or complete notes with two ticket keys of the corpus each; a changed `<workflowDir>/config-proposals.json`
is checked too (its problems have no line). With `--bootstrap` (the check of a bootstrap session) it compares the same way
(`BootstrapCheck`): `--prs` is the document `maint.py merged-prs` printed, `--report` is `<workflowDir>/bootstrap/report.md`,
and `--files DIR` (the dry run) reads the proposed `<workflowDir>/...` files below DIR, for the format check too, and compares
with the head of `origin/<base>`. Format problems are printed first. `init` creates the missing files, prints
`{"created": "<file>"}` for each and, when it created one, the next step on stderr. Usage errors print `{"outcome": "usage"}` and exit 2; other failures (not a git repository,
an invalid config, an invalid corpus, pull request file or report path, a missing base branch) print `{"outcome": "error"}` and
exit 2.
"""

import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from gated_dev.guidance.bootstrap_check import BootstrapCheck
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

    INIT_NEXT = (
        "Next: commit these files on a branch of their own and open a PR; tickets read them only once they are on the "
        'base branch (references/guidance.md, "From init to the base branch")'
    )

    USAGE = """Usage: guidance.py <command> [options]

    check   print one JSON line per problem of the guidance files (file, line, reason); exit 1 when there are any
    init    create the missing guidance files (spec.md, design.md, plan.md, dev.md, review.md); existing files are never changed;
            the created files count only once they are on the base branch

      --cwd DIR       a directory inside the checkout whose guidance files to read or write (default: current);
                      the settings (workflowDir) come from the main checkout of the repository
      --retro         check only: also compare the checkout with its merge base on origin/<base> (a retrospective
                      may change only the guidance files, its report, the maintenance log and
                      <workflowDir>/config-proposals.json, never a (manual) rule; each new or changed rule needs this
                      run's origin, two ticket keys of the corpus, no forbidden phrase; each new proposal needs an
                      allowed key, a valid value and two ticket keys of the corpus, and earlier proposals stay; the report
                      needs its "## Notes for the plugin" section, None or complete notes with two ticket keys of the corpus)
      --corpus FILE   with --retro: the JSON document maint.py corpus --kind retro printed
      --bootstrap     check only: also compare the checkout with its merge base on origin/<base> (a bootstrap may
                      change only the guidance files, its report and the maintenance log, never a (manual) or retro
                      rule; each new or changed rule needs a bootstrap origin with evidence that exists, no forbidden
                      phrase, and the report needs its four sections); not together with --retro
      --prs FILE      with --bootstrap: the JSON document maint.py merged-prs printed
      --files DIR     with --bootstrap: a dry run; read the proposed <workflowDir> files below DIR instead of the
                      checkout, compare with the head of origin/<base> and leave the changed paths out
      --report PATH   with --retro: the report of this run, <workflowDir>/retro/retro-<n>.md;
                      with --bootstrap: <workflowDir>/bootstrap/report.md"""

    VALUE_OPTIONS = ("--cwd", "--corpus", "--report", "--prs", "--files")

    @classmethod
    def parse_args(cls, argv: Sequence[str]) -> dict:
        """Raises LaunchError with a usage message."""
        opts: dict = {
            "command": None,
            "cwd": None,
            "retro": False,
            "bootstrap": False,
            "corpus": None,
            "prs": None,
            "files": None,
            "report": None,
            "help": False,
        }
        i = 0
        while i < len(argv):
            a = argv[i]
            if a in ("--help", "-h"):
                opts["help"] = True
            elif a in ("--retro", "--bootstrap"):
                opts[a[2:]] = True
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
        if opts["retro"] and opts["bootstrap"]:
            raise LaunchError("--retro and --bootstrap exclude each other")
        for mode, name, needed in (("retro", "corpus", "--corpus FILE"), ("bootstrap", "prs", "--prs FILE")):
            if not opts[mode]:
                continue
            if opts["command"] != "check":
                raise LaunchError(f"--{mode} applies to check only")
            if opts[name] is None or opts["report"] is None:
                raise LaunchError(f"--{mode} needs {needed} and --report PATH")
        for name, mode in (("corpus", "retro"), ("prs", "bootstrap"), ("files", "bootstrap")):
            if opts[name] is not None and not opts[mode]:
                raise LaunchError(f"--{name} applies to check --{mode} only")
        if opts["report"] is not None and not (opts["retro"] or opts["bootstrap"]):
            raise LaunchError("--report applies to check --retro or --bootstrap only")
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
            files = GuidanceScaffold(directory, label).create()
            for created in files:
                self.out(json.dumps({"created": created}))
            if files:
                self.err(self.INIT_NEXT)
            return 0
        compared: list[GuidanceProblem] = []
        if opts["retro"]:
            compared = RetroCheck(
                top=top,
                workflow_dir=workflow_dir,
                base_ref=f"origin/{project.resolve_base(ticket={}, config=config)}",
                corpus_keys=self._corpus_keys(opts["corpus"]),
                report=opts["report"],
                run=self.run,
            ).problems()
        if opts["bootstrap"]:
            if opts["files"] is not None:
                if not Path(opts["files"]).is_dir():
                    raise LaunchError(f"--files: {opts['files']} is not a directory")
                directory = Path(opts["files"]) / label
            available, prs = self._pull_requests(opts["prs"])
            compared = BootstrapCheck(
                top=top,
                workflow_dir=workflow_dir,
                base_ref=f"origin/{project.resolve_base(ticket={}, config=config)}",
                available=available,
                prs=prs,
                report=opts["report"],
                run=self.run,
                files=opts["files"],
            ).problems()
        problems = GuidanceDir(directory, label).problems() + compared
        for problem in problems:
            self.out(problem.json())
        return 1 if problems else 0

    def _corpus_keys(self, file: str) -> frozenset[str]:
        """The ticket keys of a corpus document (`tickets[*].key`); raises LaunchError naming the file when it is not one."""
        document = self._document(file, "corpus")
        tickets = document.get("tickets") if isinstance(document, dict) else None
        if not isinstance(tickets, list):
            raise LaunchError(f"{file}: the corpus needs a tickets list (the output of maint.py corpus --kind retro)")
        keys = [ticket.get("key") if isinstance(ticket, dict) else None for ticket in tickets]
        if not all(isinstance(key, str) and key for key in keys):
            raise LaunchError(f"{file}: every entry of tickets needs a key (a non-empty string)")
        return frozenset(keys)

    def _pull_requests(self, file: str) -> tuple[bool, frozenset[int]]:
        """`available` and the numbers (`prs[*].number`) of a `merged-prs` document; raises LaunchError naming the file
        when it is not one."""
        document = self._document(file, "pull request file")
        available = document.get("available") if isinstance(document, dict) else None
        prs = document.get("prs") if isinstance(document, dict) else None
        if not isinstance(available, bool) or not isinstance(prs, list):
            raise LaunchError(f"{file}: needs available (true or false) and a prs list (the output of maint.py merged-prs)")
        numbers = [pr.get("number") if isinstance(pr, dict) else None for pr in prs]
        if not all(type(number) is int for number in numbers):
            raise LaunchError(f"{file}: every entry of prs needs a number (an integer)")
        return available, frozenset(numbers)

    def _document(self, file: str, what: str) -> Any:
        try:
            return json.loads(Path(file).read_text(encoding="utf-8"))
        except OSError as error:
            raise LaunchError(f"{file}: cannot read the {what} ({error.strerror or error})") from None
        except ValueError as error:
            raise LaunchError(f"{file}: the {what} is not JSON ({error})") from None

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
