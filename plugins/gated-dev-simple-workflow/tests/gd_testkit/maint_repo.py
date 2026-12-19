"""A repository with a bare origin and committed tickets, for the maintenance tests."""

import json
import os
import subprocess
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from gated_dev.completed_run import CompletedRun
from gated_dev.launch_error import LaunchError

from .git_repo import GitRepo


class MaintRepo:
    """`root` (branch `main`, pushed to the bare `origin`) with `docs/tickets/<KEY>/` directories added by `add_ticket`.

    With `config` the local config file `.claude/gated-dev-simple-workflow/config.json` is written (git-ignored through
    `.git/info/exclude`, like the real one). `run` and `git` use the isolated git environment of `GitRepo`.
    """

    TICKETS = "docs/tickets"

    def __init__(self, tmp: Path, *, config: dict | None = None) -> None:
        self.tmp = Path(tmp)
        self.root = GitRepo.init_repo(self.tmp / "repo", origin=self.tmp / "origin.git")
        if config is not None:
            path = self.root / ".claude" / "gated-dev-simple-workflow" / "config.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(config, indent=2) + "\n")
            exclude = self.root / ".git" / "info" / "exclude"
            exclude.parent.mkdir(exist_ok=True)
            exclude.write_text("/.claude/gated-dev-simple-workflow/\n")

    def env(self) -> dict[str, str]:
        return {**os.environ, **GitRepo.git_env(self.tmp)}

    def run(self, file: str, argv: list[str]) -> CompletedRun:
        """A real process in the isolated environment; a failure raises `LaunchError` like `ProcessRunner.default_run`."""
        try:
            proc = subprocess.run([file, *argv], capture_output=True, text=True, check=False, env=self.env())
        except OSError as error:
            raise LaunchError(f"{file} failed: {error}") from error
        if proc.returncode != 0:
            raise LaunchError(f"{file} failed: {(proc.stderr or proc.stdout or f'exit status {proc.returncode}').strip()}")
        return CompletedRun(proc.stdout, proc.stderr)

    def git(self, *args: str, at: datetime | None = None) -> str:
        """Runs `git <args>` in `root` and returns its stripped output; `at` sets the author and committer date."""
        env = self.env()
        if at is not None:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = at.isoformat()
        proc = subprocess.run(["git", *args], cwd=self.root, env=env, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed in {self.root}: {proc.stderr}")
        return proc.stdout.strip()

    def add_ticket(
        self, key: str, files: Sequence[str] = ("ticket.md", "run.json"), *, at: datetime | None = None, push: bool = True
    ) -> str:
        """Commits `docs/tickets/<key>/<file>` for each file and pushes `main` (call it with `main` checked out); returns the commit hash.

        `at` dates the commit. A file named `run.json` gets a small JSON object, any other file one line of text.
        """
        directory = self.root / self.TICKETS / key
        directory.mkdir(parents=True, exist_ok=True)
        for name in files:
            (directory / name).write_text(json.dumps({"version": 1, "ticket": key}) + "\n" if name == "run.json" else f"# {name} of {key}\n")
        return self._commit([f"{self.TICKETS}/{key}/{name}" for name in files], f"docs: add {key}", at=at, push=push)

    def change_file(self, key: str, name: str, text: str, *, at: datetime | None = None, push: bool = True) -> str:
        """Overwrites `docs/tickets/<key>/<name>` and commits it; returns the commit hash."""
        path = self.root / self.TICKETS / key / name
        path.write_text(text)
        return self._commit([f"{self.TICKETS}/{key}/{name}"], f"docs: change {key}/{name}", at=at, push=push)

    def head(self) -> str:
        """The commit `origin/main` points at."""
        return self.git("rev-parse", "origin/main")

    def _commit(self, paths: list[str], message: str, *, at: datetime | None, push: bool) -> str:
        self.git("add", "--", *paths)
        self.git("commit", "-q", "-m", message, at=at)
        if push:
            self.git("push", "-q", "origin", "main")
        return self.git("rev-parse", "HEAD")
