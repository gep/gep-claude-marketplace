"""What a maintenance worktree changed against its base branch, read through git."""

from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from pathlib import Path

from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class WorktreeDiff:
    """The worktree at `top` compared with the base branch `base_ref` (`origin/<name>`).

    The working tree counts as it is: committed, uncommitted and untracked (not ignored) files. Git is read through `run`
    only (`rev-parse`, `merge-base`, `diff`, `ls-files`, `show`, `cat-file`); nothing is written.
    """

    def __init__(self, top: str | Path, base_ref: str, run: ProcessRunner.Run) -> None:
        self.top = Path(top)
        self.base_ref = base_ref
        self.run = run

    def merge_base(self) -> str:
        """`git merge-base HEAD <base_ref>`: a base branch that moved on does not show its own commits as changes."""
        self.head()
        try:
            return self._git("merge-base", "HEAD", self.base_ref).strip()
        except LaunchError as error:
            raise LaunchError(f"no merge base of HEAD and {self.base_ref} ({error}); run: {self._fetch()}") from None

    def head(self) -> str:
        """The commit of `base_ref`."""
        try:
            return self._git("rev-parse", "--verify", "--quiet", f"{self.base_ref}^{{commit}}").strip()
        except LaunchError:
            raise LaunchError(f"{self.base_ref} not found; run: {self._fetch()}") from None

    def changes(self, base: str) -> dict[str, str]:
        """`{path: status}` of the working tree against `base`: `A`, `M`, `D` (or another `git diff` letter), untracked as `A`."""
        changes: dict[str, str] = {}
        fields = self._git("diff", "--name-status", "--no-renames", "-z", base, "--").split("\0")
        for status, path in zip(fields[0::2], fields[1::2], strict=False):
            if status and path:
                changes[path] = status[0]
        for path in self._git("ls-files", "--others", "--exclude-standard", "-z").split("\0"):
            if path:
                changes.setdefault(path, "A")
        return dict(sorted(changes.items()))

    def outside(self, changes: Mapping[str, str], *, free: AbstractSet[str], kept: AbstractSet[str]) -> list[GuidanceProblem]:
        """One problem per path of `changes` that may not change: `free` paths may change in any way, `kept` paths may be
        added or modified but not deleted, every other path may not change at all."""
        found: list[GuidanceProblem] = []
        for path, status in changes.items():
            if path in free or (path in kept and status != "D"):
                continue
            deleted = " (deleted)" if path in kept else ""
            found.append(GuidanceProblem(path, f"changed outside the allowed paths: {path}{deleted}"))
        return found

    def old_text(self, base: str, path: str) -> str | None:
        """The file at `base`, or None when it did not exist there."""
        try:
            return self._git("show", f"{base}:{path}")
        except LaunchError:
            return None

    def new_text(self, path: str) -> str | None:
        """The file in the working tree, or None when it is missing or not UTF-8 text."""
        try:
            return (self.top / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def exists(self, base: str, path: str) -> bool:
        """Whether the tree of `base` has the file or directory `path` (a trailing `/` is dropped).

        The working tree does not count. False for an absolute path and for one with an empty, `.` or `..` part.
        """
        path = path.removesuffix("/")
        if any(part in ("", ".", "..") for part in path.split("/")):
            return False
        try:
            self._git("cat-file", "-e", f"{base}:{path}")
        except LaunchError:
            return False
        return True

    def _fetch(self) -> str:
        return f"git fetch origin {self.base_ref.removeprefix('origin/')}"

    def _git(self, *argv: str) -> str:
        return str(self.run("git", ["-C", str(self.top), *argv]).stdout)
