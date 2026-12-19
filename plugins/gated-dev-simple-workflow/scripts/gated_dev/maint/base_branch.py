"""Reads of the base branch as the remote has it: git objects of `origin/<name>`, never the working tree."""

import re
from pathlib import Path

from gated_dev.launch_error import LaunchError
from gated_dev.maint.maint_error import MaintError
from gated_dev.process_runner import ProcessRunner


class BaseBranch:
    """`origin/<name>` of the repository at `root`, read through `run` (`git rev-parse`, `log`, `ls-tree`, `show`, `cat-file`,
    `merge-base --is-ancestor`, `for-each-ref` only).

    The answers are those of the local copy of the remote branch: callers run `git fetch origin <name>` first when they need it
    current. A missing copy raises `MaintError` that names that command.
    """

    HASH = re.compile(r"[0-9a-fA-F]{4,64}")

    def __init__(self, root: str | Path, run: ProcessRunner.Run, name: str) -> None:
        self.root = root
        self.run = run
        self.name = name

    @property
    def ref(self) -> str:
        """`origin/<name>`."""
        return f"origin/{self.name}"

    def head(self) -> str:
        """The commit hash `origin/<name>` points at."""
        try:
            return self._git("rev-parse", "--verify", "--quiet", f"refs/remotes/{self.ref}^{{commit}}").strip()
        except LaunchError:
            raise MaintError(f"{self.ref} not found; run: git fetch origin {self.name}") from None

    def resolve(self, rev: str | None) -> str:
        """The commit hash of `rev`: None or `origin/<name>` is the head, anything else must be a commit hash that exists."""
        if rev is None or rev == self.ref:
            return self.head()
        if not self.commit_exists(rev):
            raise MaintError(f"unknown commit {rev!r} (use a commit hash of {self.ref})")
        return self._git("rev-parse", f"{rev}^{{commit}}").strip()

    def show(self, path: str) -> str | None:
        """The text of the file `path` at `origin/<name>`, or None when the branch has no such file."""
        head = self.head()
        try:
            return self._git("show", f"{head}:{path}")
        except LaunchError:
            return None

    def commit_exists(self, sha: str) -> bool:
        """Whether `sha` (a hash) is a commit of this repository."""
        if not self.HASH.fullmatch(sha):
            return False
        try:
            self._git("cat-file", "-e", f"{sha}^{{commit}}")
        except LaunchError:
            return False
        return True

    def is_ancestor(self, commit: str, of: str) -> bool:
        """Whether `commit` is `of` or one of its ancestors."""
        try:
            self._git("merge-base", "--is-ancestor", commit, of)
        except LaunchError:
            return False
        return True

    def branch_exists(self, branch: str) -> bool:
        """Whether a local branch or a branch of `origin` has this name."""
        refs = {f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"}
        out = self._git("for-each-ref", "--format=%(refname)", *refs)
        return bool(refs & set(out.split()))

    def added_files(self, path: str, *, from_commit: str | None, to: str) -> list[tuple[str, str, str]]:
        """`(commit, committer date, file)` for every file below `path` added in `<from_commit>..<to>` (all history without
        `from_commit`), newest commit first; a rename counts as an addition."""
        span = f"{from_commit}..{to}" if from_commit else to
        out = self._git(
            "-c", "core.quotepath=false", "log", "--topo-order", "--no-renames", "--diff-filter=A", "--name-only", "--format=@@%H %cI", span, "--", path
        )
        found: list[tuple[str, str, str]] = []
        commit = date = ""
        for line in out.splitlines():
            if line.startswith("@@"):
                commit, date = line[2:].split(" ", 1)
            elif line.strip():
                found.append((commit, date, line))
        return found

    def tree_files(self, path: str, *, at: str) -> list[str]:
        """Every file below the directory `path` in the tree of commit `at`, repo-relative."""
        out = self._git("-c", "core.quotepath=false", "ls-tree", "-r", "--name-only", at, "--", f"{path}/")
        return [line for line in out.splitlines() if line.strip()]

    def files(self, at: str) -> list[str]:
        """Every file of the tree of commit `at`, repo-relative."""
        out = self._git("-c", "core.quotepath=false", "ls-tree", "-r", "--name-only", at)
        return [line for line in out.splitlines() if line.strip()]

    def _git(self, *argv: str) -> str:
        return str(self.run("git", ["-C", str(self.root), *argv]).stdout)
