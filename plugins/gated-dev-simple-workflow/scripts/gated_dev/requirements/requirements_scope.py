"""What changed in the checkout and the git dir while the agents of a batch ran."""

import os
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from gated_dev.flow_error import FlowError
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class RequirementsScope:
    """Fingerprints of the main checkout at `root`, of its git dir `common_dir` and of the flow file at `state_path`.

    Covered: what `git status` lists; the plugin's config file; `config`, `config.worktree`, `hooks` and `info` of the git dir;
    the state file of this flow; the files of the requirements pass (every flow's), without `scope/`. Not covered:
    git-ignored files, the rest of the git dir, files outside the checkout, other worktrees and the inside of a submodule or a
    nested repository. A file is compared by size and time, not by content.
    """

    GIT_FILES = ("config", "config.worktree")
    GIT_DIRS = ("hooks", "info")

    def __init__(self, root: str | Path, common_dir: str | Path, run: ProcessRunner.Run, state_path: str | Path) -> None:
        self.root = Path(root)
        self.common_dir = Path(common_dir)
        self.run = run
        self.state_path = Path(state_path)
        self.pass_dir = self.common_dir / "gated-dev" / "flow" / "preflight"

    def snapshot(self) -> dict[str, str]:
        """Path (relative to `root`, absolute outside it) → git status, size and time in nanoseconds."""
        prints = {path: f"{status} {self._print(self.root / path) or 'gone'}" for path, status in self._status()}
        for file in self._files():
            found = self._print(file)
            if found:
                prints[self._name(file)] = found
        return prints

    def changed(self, before: Any, allowed: Iterable[str | Path] = ()) -> list[str]:
        """The paths that were added, changed or removed since `before` (an earlier `snapshot`), sorted, without `allowed`.

        Raises `FlowError` when `before` is no snapshot, such as None for a missing file.
        """
        if not isinstance(before, dict) or not all(isinstance(value, str) for value in before.values()):
            raise FlowError("there is no usable fingerprint from before the agents ran")
        after = self.snapshot()
        skipped = {self._name(Path(path)) for path in allowed}
        return sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path) and path not in skipped)

    def _status(self) -> Iterator[tuple[str, str]]:
        """`(path, status)` of each entry of `git status`; a rename or copy gives its old path too."""
        try:
            out = self.run("git", ["-C", str(self.root), "--no-optional-locks", "status", "--porcelain=v1", "-z", "--untracked-files=all"]).stdout
        except (LaunchError, UnicodeDecodeError) as error:
            raise FlowError(f"cannot read the git status of {self.root}: {error}") from error
        fields = iter(out.split("\0"))
        for field in fields:
            if not field:
                continue
            status, path = field[:2], field[3:]
            yield path, status
            if "R" in status or "C" in status:
                yield next(fields, ""), status

    def _files(self) -> Iterator[Path]:
        yield self.root / TicketProject.CONFIG_PATH
        yield self.state_path
        for name in self.GIT_FILES:
            yield self.common_dir / name
        for name in self.GIT_DIRS:
            yield from self._tree(self.common_dir / name)
        scope = self.pass_dir / "scope"
        yield from (file for file in self._tree(self.pass_dir) if not file.is_relative_to(scope))

    def _tree(self, top: Path) -> Iterator[Path]:
        """The files under `top`, and its links to directories, which are not followed."""
        for folder, folders, files in os.walk(top, onerror=self._refuse):
            links = [name for name in folders if os.path.islink(os.path.join(folder, name))]
            yield from (Path(folder, name) for name in (*files, *links))

    def _refuse(self, error: OSError) -> None:
        if not isinstance(error, FileNotFoundError):
            raise FlowError(f"cannot read {error.filename}: {error}") from error

    def _print(self, path: Path) -> str | None:
        """Size and time of the entry itself (a link is not followed), None when there is none."""
        try:
            stat = os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError as error:
            raise FlowError(f"cannot read {path}: {error}") from error
        return f"{stat.st_size} {stat.st_mtime_ns}"

    def _name(self, path: Path) -> str:
        return (path.relative_to(self.root) if path.is_relative_to(self.root) else path).as_posix()
