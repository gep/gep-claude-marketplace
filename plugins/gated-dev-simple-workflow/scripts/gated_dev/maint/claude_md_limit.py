"""The line limit of a CLAUDE.md: every file of that name that is longer, in a working tree or in a commit."""

import errno
import stat
from collections import deque
from pathlib import Path, PurePosixPath
from typing import Any

from gated_dev.launch_error import LaunchError
from gated_dev.maint.maint_error import MaintError
from gated_dev.process_runner import ProcessRunner


class ClaudeMdLimit:
    """Lists every file named `CLAUDE.md` with more than `LINES` lines (`len(text.splitlines())`), at any depth.

    The limit is fixed: the class takes no config, so no setting can raise it or narrow the files it looks at.
    `working_tree()` reads the tracked files and the untracked ones that are not ignored; `commit()` reads the tree of a
    commit. A symlink is measured by the content of the file of the same repository it points to; a link that leaves the
    repository, loops or leads nowhere is skipped, and so is an absolute target in a commit. A file that cannot be read, or
    is not UTF-8, raises `MaintError`: it never passes unmeasured.

    `worktree` is the top level of a checkout; every path is repo-relative. Only read-only git commands run (`ls-files`,
    `rev-parse`, `ls-tree`, `cat-file`); nothing is written.
    """

    LINES = 200
    NAME = "CLAUDE.md"
    REASON = "over-limit"
    PATHSPEC = ":(glob)**/CLAUDE.md"
    SYMLINK_MODE = "120000"
    MAX_LINKS = 40
    ABSENT = frozenset((errno.ENOENT, errno.ENOTDIR, errno.ELOOP))
    """The `stat` errors that mean there is no file to measure."""

    def __init__(self, worktree: str | Path, run: ProcessRunner.Run) -> None:
        self.worktree = Path(worktree)
        self.process = run

    def working_tree(self) -> list[dict[str, Any]]:
        """`[{file, lines}]` for every over-limit file of the working tree, sorted by path."""
        listed = self._git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", self.PATHSPEC)
        paths = sorted({path for path in listed.split("\0") if path and self.applies_to(path)})
        return self._over_limit((path, self._read(path)) for path in paths)

    def commit(self, ref: str) -> list[dict[str, Any]]:
        """`[{file, lines}]` for every over-limit file of the tree of commit `ref`, sorted by path."""
        entries = self._tree(self._resolve(ref))
        directories = {parent.as_posix() for path in entries for parent in PurePosixPath(path).parents}
        paths = sorted(path for path in entries if self.applies_to(path))
        return self._over_limit((path, self._blob_at(path, entries, directories)) for path in paths)

    def applies_to(self, path: str) -> bool:
        """Whether the limit holds for `path`: its file name is exactly `CLAUDE.md`."""
        return PurePosixPath(path).name == self.NAME

    def excess(self, text: str) -> int | None:
        """The line count of `text` when it is above `LINES`, else None."""
        count = len(text.splitlines())
        return count if count > self.LINES else None

    def detail(self, lines: int) -> str:
        return f"{lines} lines, limit {self.LINES}"

    def _over_limit(self, texts: Any) -> list[dict[str, Any]]:
        """The entries of `(path, text or None)` pairs; None is a path with nothing to measure."""
        counted = ((path, self.excess(text)) for path, text in texts if text is not None)
        return [{"file": path, "lines": count} for path, count in counted if count is not None]

    def _read(self, path: str) -> str | None:
        """The text of the working-tree file `path`; None when there is no file or it resolves outside the worktree."""
        file = self.worktree / path
        try:
            if not stat.S_ISREG(file.stat().st_mode) or not file.resolve().is_relative_to(self.worktree.resolve()):
                return None
            return file.read_text(encoding="utf-8")
        except OSError as error:
            if error.errno in self.ABSENT:
                return None
            raise MaintError(f"cannot read {path}: {error}") from error
        except UnicodeDecodeError as error:
            raise MaintError(f"cannot read {path}: {error}") from error

    def _resolve(self, ref: str) -> str:
        try:
            return self._git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").strip()
        except LaunchError:
            raise MaintError(f"unknown ref {ref!r}") from None

    def _tree(self, sha: str) -> dict[str, tuple[str, str]]:
        """`{path: (mode, object)}` for every blob of the tree of commit `sha` (`ls-tree` takes no glob pathspec)."""
        entries: dict[str, tuple[str, str]] = {}
        for record in self._git("ls-tree", "-r", "-z", sha).split("\0"):
            if record:
                meta, path = record.split("\t", 1)
                mode, kind, obj = meta.split()
                if kind == "blob":
                    entries[path] = (mode, obj)
        return entries

    def _blob_at(self, path: str, entries: dict[str, tuple[str, str]], directories: set[str]) -> str | None:
        """The text `path` stands for in the tree, symlinks followed; None when a link leads to no file of the tree."""
        done: list[str] = []
        pending = deque(path.split("/"))
        links = 0
        while pending:
            part = pending.popleft()
            if part in ("", "."):
                continue
            if part == "..":
                if not done:
                    return None
                done.pop()
                continue
            current = "/".join([*done, part])
            mode, obj = entries.get(current, ("", ""))
            if mode == self.SYMLINK_MODE:
                links += 1
                target = self._blob(path, obj)
                if links > self.MAX_LINKS or target.startswith("/"):
                    return None
                pending.extendleft(reversed(target.split("/")))
                continue
            if pending and current not in directories:
                return None
            done.append(part)
        found = entries.get("/".join(done))
        return None if found is None else self._blob(path, found[1])

    def _blob(self, path: str, obj: str) -> str:
        """The content of the blob `obj`, read for the file `path`."""
        try:
            return self._git("cat-file", "blob", obj)
        except MaintError as error:
            raise MaintError(f"cannot read {path}: {error}") from error

    def _git(self, *argv: str) -> str:
        try:
            return str(self.process("git", ["--no-optional-locks", "-C", str(self.worktree), "-c", "core.quotepath=false", *argv]).stdout)
        except UnicodeDecodeError as error:
            raise MaintError(f"git {argv[0]} in {self.worktree} printed text that is not UTF-8: {error}") from error
