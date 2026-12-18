"""Run the SessionStart hook (session-start.sh) as Claude Code does."""

import json
import subprocess
from collections.abc import Mapping
from pathlib import Path

from .entrypoints import Entrypoints
from .isolated_env import IsolatedEnv


class SessionRunner:
    """Runs session-start.sh in an isolated environment and reads its systemMessage."""

    def __init__(self, env: Mapping[str, str], cwd: Path | str | None = None) -> None:
        self.env = env
        self.cwd = cwd

    def run(self, *more: Mapping[str, str]) -> subprocess.CompletedProcess:
        return subprocess.run(
            Entrypoints.session_start(),
            capture_output=True,
            text=True,
            env=IsolatedEnv.clean(Entrypoints.env(), self.env, *more),
            cwd=self.cwd,
            timeout=30,
            check=False,
        )

    def message(self, *more: Mapping[str, str]) -> str | None:
        """The systemMessage, or None when the hook printed nothing. Fails when the hook did not exit 0."""
        proc = self.run(*more)
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)["systemMessage"] if proc.stdout else None
