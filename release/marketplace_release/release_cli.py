"""The command line of the release tooling: plan, run and guard."""

import argparse
import json
import sys
from pathlib import Path
from typing import TextIO

from marketplace_release.git_hub_pulls import GitHubPulls
from marketplace_release.git_runner import GitRunner
from marketplace_release.manifests import Manifests
from marketplace_release.release_error import ReleaseError
from marketplace_release.release_planner import ReleasePlanner
from marketplace_release.release_run import ReleaseRun
from marketplace_release.version_guard import VersionGuard


class ReleaseCli:
    """`release.py plan|run|guard`: exit 0 on success, 1 on a failure or a guard violation, 2 on a usage error."""

    PROG = "release.py"

    def __init__(self, argv: list[str], cwd: Path, out: TextIO | None = None, err: TextIO | None = None):
        self._argv = list(argv)
        self._cwd = Path(cwd)
        self._out = out
        self._err = err

    def main(self) -> int:
        try:
            args = self._parser().parse_args(self._argv)
        except SystemExit as stop:
            return stop.code if isinstance(stop.code, int) else (0 if stop.code is None else 2)
        try:
            return getattr(self, f"_{args.command}")(args)
        except ReleaseError as error:
            self._print(f"release: {error}", self._err or sys.stderr)
            return 1

    def _parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog=self.PROG, description="Plans and makes the releases of the marketplace plugins."
        )
        commands = parser.add_subparsers(dest="command", required=True, metavar="{plan,run,guard}")

        plan = commands.add_parser("plan", help="print the release plan as JSON; writes nothing")
        plan.add_argument("--repo", help="OWNER/NAME on GitHub; without it the levels come from commit subjects")

        run = commands.add_parser("run", help="bump, check, commit, tag and (with --push) push the release")
        run.add_argument("--repo", required=True, help="OWNER/NAME on GitHub")
        run.add_argument("--branch", default="main")
        run.add_argument("--remote", default="origin")
        run.add_argument("--attempts", type=int, default=3)
        run.add_argument("--check", action="append", default=[], metavar="CMD",
                         help="a command that must pass before the commit; repeatable")
        run.add_argument("--push", action="store_true", help="push the commit and tags atomically")

        guard = commands.add_parser("guard", help="fail when a pull request changes a version")
        guard.add_argument("--base", required=True, metavar="REV")
        guard.add_argument("--head", required=True, metavar="REV")
        guard.add_argument("--actor", required=True, metavar="LOGIN")
        return parser

    def _root(self) -> Path:
        top = GitRunner(self._cwd).run("rev-parse", "--show-toplevel").strip()
        return Path(top)

    def _plan(self, args: argparse.Namespace) -> int:
        root = self._root()
        pulls = GitHubPulls(args.repo) if args.repo else None
        plan = ReleasePlanner(GitRunner(root), Manifests(root), pulls).plan()
        self._print(json.dumps(plan.as_json(), indent=2), self._out or sys.stdout)
        return 0

    def _run(self, args: argparse.Namespace) -> int:
        root = self._root()
        release = ReleaseRun(
            GitRunner(root),
            root,
            GitHubPulls(args.repo),
            remote=args.remote,
            branch=args.branch,
            checks=args.check,
            attempts=args.attempts,
            out=self._out,
        )
        return release.run(push=args.push)

    def _guard(self, args: argparse.Namespace) -> int:
        guard = VersionGuard(GitRunner(self._root()), args.base, args.head, args.actor)
        if guard.violations():
            self._print(guard.message(), self._err or sys.stderr)
            return 1
        self._print("no version changes", self._out or sys.stdout)
        return 0

    def _print(self, text: str, stream: TextIO) -> None:
        print(text, file=stream, flush=True)
