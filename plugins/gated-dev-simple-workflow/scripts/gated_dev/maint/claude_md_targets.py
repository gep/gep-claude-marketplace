"""The files the CLAUDE.md review may change."""

from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.process_runner import ProcessRunner


class ClaudeMdTargets:
    """Resolves the review's target files from the tree of one commit and the `claudeMd.files` setting.

    Without `claudeMd.files` (null) every file named `CLAUDE.md` in the tree is a target, at any depth (`.claude/CLAUDE.md`
    included). With a list, each entry is a path or a glob (`**` allowed) matched against the files of the tree. Either way
    `CLAUDE.local.md`, anything below `<ticketsDir>/`, `<workflowDir>/` or `.claude/worktrees/` and anything below a worktree
    registered under the main checkout is never a target. Entries that match no target are reported as missing.

    Only read-only git commands run (`worktree list`, `ls-tree`); nothing is written. `root` is any checkout of the
    repository; the main checkout is the first entry of `git worktree list`.
    """

    NAME = "CLAUDE.md"
    LOCAL = "CLAUDE.local.md"
    WORKTREES = ".claude/worktrees/"

    def __init__(self, root: str | Path, run: ProcessRunner.Run, config: Mapping[str, Any], base: BaseBranch) -> None:
        self.root = root
        self.run = run
        self.config = config
        self.base = base

    def resolve(self, at: str) -> dict[str, list[str]]:
        """`{"targets": sorted repo-relative paths, "missing": the listed entries that matched nothing}` for commit `at`."""
        prefixes = self._excluded()
        eligible = [path for path in self.base.files(at) if self._eligible(path, prefixes)]
        files = MaintKinds().settings("claude-md", self.config)["files"]
        if files is None:
            return {"targets": sorted(path for path in eligible if PurePosixPath(path).name == self.NAME), "missing": []}
        targets: set[str] = set()
        missing: list[str] = []
        for entry in files:
            matched = {path for path in eligible if PurePosixPath(path).full_match(entry)}
            targets |= matched
            if not matched:
                missing.append(entry)
        return {"targets": sorted(targets), "missing": missing}

    def _eligible(self, path: str, prefixes: list[str]) -> bool:
        return PurePosixPath(path).name != self.LOCAL and not any(path.startswith(prefix) for prefix in prefixes)

    def _excluded(self) -> list[str]:
        """The directory prefixes (with a trailing slash) whose files are never targets."""
        prefixes = [f"{self.config['ticketsDir'].strip('/')}/", f"{self.config['workflowDir'].strip('/')}/", self.WORKTREES]
        return prefixes + [f"{path}/" for path in self._worktrees_below_main()]

    def _worktrees_below_main(self) -> list[str]:
        out = str(self.run("git", ["-C", str(self.root), "worktree", "list", "--porcelain"]).stdout)
        paths = [Path(line[len("worktree ") :]) for line in out.splitlines() if line.startswith("worktree ")]
        if not paths:
            return []
        main, below = paths[0], []
        for path in paths[1:]:
            if path.is_relative_to(main):
                below.append(path.relative_to(main).as_posix())
        return below
