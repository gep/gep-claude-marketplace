"""Command line of the preflight seeding.

    preflight_seed.py --key KEY [--source FILE] [--cwd DIR]

For a ticket run that starts: finds the collected result of the requirements pass for KEY, compares the source text of the
ticket with the one the pass read and prints one JSON line,
`{"outcome": "none" | "needs-source" | "changed" | "seeded", "decisions": [...], "open": [...], "markdown": str, "warnings": [...]}`,
and exits 0. Nothing is written. Without a result the outcome is `none`, no source is read and `gh` is not called.

Usage errors print `{"outcome": "usage", "message"}` and exit 2; other failures print `{"outcome": "error", "message"}` and exit 2.
"""

import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.flow.flow_state import FlowState
from gated_dev.flow.github_flow_set import GithubFlowSet
from gated_dev.flow.github_issues import GithubIssues
from gated_dev.flow_error import FlowError
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.origin_repo import OriginRepo
from gated_dev.process_runner import ProcessRunner
from gated_dev.requirements.jira_issue_file import JiraIssueFile
from gated_dev.requirements.preflight_seed import PreflightSeed
from gated_dev.requirements.requirements_store import RequirementsStore
from gated_dev.watch.pr_client import PrClient


class PreflightSeedCli:
    """Parses the arguments, reads the source text of the ticket and prints what the run takes over."""

    VALUE_OPTIONS: ClassVar[dict[str, str]] = {"--key": "key", "--source": "source", "--cwd": "cwd"}

    USAGE = """Usage: preflight_seed.py --key KEY [--source FILE] [--cwd DIR]

    what a new run of the ticket takes over from the requirements pass (reads only);
    prints {"outcome": "none" | "needs-source" | "changed" | "seeded", "decisions", "open", "markdown", "warnings"}

      --key KEY      the ticket key
      --source FILE  the source of the ticket text: without a tracker the ticket.md, with a Jira tracker a JSON file
                     {"summary", "description"}; not with a GitHub tracker, whose issue is read from GitHub
      --cwd DIR      a directory inside the repository (default: current)"""

    @classmethod
    def parse_args(cls, argv: Sequence[str]) -> dict:
        """Raises LaunchError with a usage message."""
        opts: dict = {"help": False}
        i = 0
        while i < len(argv):
            a = argv[i]
            if a in ("--help", "-h"):
                opts["help"] = True
            elif a in cls.VALUE_OPTIONS:
                i += 1
                if i >= len(argv) or not argv[i] or argv[i].startswith("--"):
                    raise LaunchError(f"{a} needs a value")
                opts[cls.VALUE_OPTIONS[a]] = argv[i]
            elif a.startswith("-"):
                raise LaunchError(f"unknown option {a}")
            else:
                raise LaunchError(f"unexpected argument {a!r}")
            i += 1
        if not opts["help"] and "key" not in opts:
            raise LaunchError("--key is required")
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
    ) -> None:
        self.run = run
        self.gh_run = gh_run
        self.out = out
        self.err = err

    def execute(self, opts: dict) -> int:
        root = TicketProject.find_root(cwd=opts.get("cwd") or os.getcwd(), run=self.run)
        # Never `ensure_config`: the command writes nothing.
        config = TicketProject(root, self.run).read_config()
        key = opts["key"]
        TicketProject.check_key(key, config)
        seed = PreflightSeed(RequirementsStore(FlowState.flow_dir(root=root, run=self.run)), key)
        if not seed.found:
            return self._answer(seed.empty("none"))
        tracker = config["tracker"]["type"] if config["tracker"] else None
        source = opts.get("source")
        if tracker == "github":
            if source:
                return self._usage("--source does not apply with a GitHub tracker: the issue is read from GitHub")
            return self._answer(seed.read(self._issue_text(root, key)))
        if not source:
            return self._answer(seed.empty("needs-source"))
        return self._answer(seed.read(JiraIssueFile(source).text if tracker == "jira" else Path(source).read_text(encoding="utf-8")))

    def _issue_text(self, root: str, key: str) -> str:
        """The source text of the GitHub issue `key`."""
        issue = GithubFlowSet.ISSUE_KEY.fullmatch(key)
        if not issue:
            raise FlowError(f"{key} does not name a GitHub issue; use GH-<n>")
        origin = OriginRepo(root, self.run)
        issues = GithubIssues(origin.slug(), host=origin.host(), run=self.gh_run, cwd=root)
        return issues.text(issues.issue(int(issue[1])))

    def _answer(self, line: dict) -> int:
        self.out(json.dumps(line))
        return 0

    def _usage(self, message: str) -> int:
        self.out(json.dumps({"outcome": "usage", "message": message}))
        self.err(self.USAGE)
        return 2

    @classmethod
    def main(
        cls,
        argv: Sequence[str] | None = None,
        *,
        run: ProcessRunner.Run = ProcessRunner.default_run,
        gh_run: Callable[..., str] = PrClient.default_run,
        out: Callable[[str], None] | None = None,
        err: Callable[[str], None] | None = None,
    ) -> int:
        """Runs the CLI; returns the exit code."""
        argv = sys.argv[1:] if argv is None else argv
        command = cls(run=run, gh_run=gh_run, out=out or cls._write(sys.stdout), err=err or cls._write(sys.stderr))
        try:
            opts = cls.parse_args(argv)
        except LaunchError as error:
            return command._usage(str(error))
        if opts["help"]:
            command.out(cls.USAGE)
            return 0
        try:
            return command.execute(opts)
        except (FlowError, LaunchError, OSError, UnicodeDecodeError) as error:
            command.out(json.dumps({"outcome": "error", "message": str(error)}))
            return 2


def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
    """Module-level entry point: runs `PreflightSeedCli.main`."""
    return PreflightSeedCli.main(argv, **kwargs)
