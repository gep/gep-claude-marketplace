"""The files git tracks in a repository, split into those of one plugin and the rest."""

import os
import subprocess
from pathlib import Path


class TrackedFiles:
    """Repo-relative paths of the tracked files, and their text."""

    PLUGINS = "plugins"

    def __init__(self, root: Path) -> None:
        self.root = root

    def all(self) -> list[str]:
        """Every tracked file; raises when git fails, so that a run cannot pass without a scan."""
        # A GIT_DIR or similar of the caller would point git at another repository.
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        done = subprocess.run(["git", "-C", str(self.root), "ls-files", "-z"], env=env, capture_output=True, check=False)
        if done.returncode != 0:
            raise RuntimeError(f"git ls-files failed in {self.root}: {os.fsdecode(done.stderr)}")
        return [os.fsdecode(name) for name in done.stdout.split(b"\0") if name]

    def in_plugin(self, name: str) -> list[str]:
        """The files below the directory of one plugin."""
        return [file for file in self.all() if self._plugin(file) == name]

    def repo_level(self) -> list[str]:
        """The files that are in no plugin directory."""
        return [file for file in self.all() if self._plugin(file) is None]

    def plugins(self) -> list[str]:
        """The names of the plugin directories."""
        return sorted({name for file in self.all() if (name := self._plugin(file)) is not None})

    def text(self, file: str) -> str | None:
        """The text of a file, for a symbolic link its target; None for a binary, a directory or a missing file."""
        path = self.root / file
        if path.is_symlink():
            return os.readlink(path)
        if not path.is_file():
            return None
        data = path.read_bytes()
        return None if b"\0" in data else data.decode("utf-8", errors="replace")

    def _plugin(self, file: str) -> str | None:
        parts = file.split("/")
        return parts[1] if len(parts) > 2 and parts[0] == self.PLUGINS else None
