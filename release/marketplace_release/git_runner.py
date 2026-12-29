"""Running git in a repository."""

import os
import subprocess
from pathlib import Path

from marketplace_release.release_error import ReleaseError


class GitRunner:
    """Runs `git` in one directory; `env` overlays the process environment (tests isolate git with it)."""

    def __init__(self, cwd: Path, env: dict[str, str] | None = None):
        self.cwd = Path(cwd)
        self._env = {**os.environ, **env} if env else None

    def at(self, cwd: Path) -> GitRunner:
        """A runner with the same environment in another directory."""
        return GitRunner(cwd, self._env)

    def _proc(self, args: tuple[str, ...], stdin: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args],
            cwd=self.cwd,
            env=self._env,
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )

    def run(self, *args: str, check: bool = True, stdin: str | None = None) -> str:
        """Standard output of `git <args>`; a failure raises ReleaseError with stderr unless `check` is off."""
        proc = self._proc(args, stdin)
        if check and proc.returncode != 0:
            raise ReleaseError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return proc.stdout

    def ok(self, *args: str) -> bool:
        return self._proc(args).returncode == 0

    def show(self, rev: str, path: str) -> str | None:
        """The text of `path` at `rev`, or None when the revision has no such path."""
        proc = self._proc(("show", f"{rev}:{path}"))
        return proc.stdout if proc.returncode == 0 else None
