"""The Python a script runs on and the health of the project's `.gep-sw-venv`, for `launch.py --ensure-config`."""

import os
from collections.abc import Mapping
from pathlib import Path

from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner


class ProjectPython:
    """Reports the running interpreter and whether `<root>/.gep-sw-venv`, when it exists, is usable."""

    FOLDER = ".gep-sw-venv"
    EXCLUDE = "/.gep-sw-venv/"
    SOURCE_ENV = "GATED_DEV_PYTHON_SOURCE"
    BOOTSTRAP = Path(__file__).resolve().parents[1] / "bootstrap.sh"
    MINIMUM = (3, 14)
    # Always exits 0, so `run` raising means the interpreter did not start.
    PROBE = "import sys; print('%d.%d' % sys.version_info[:2])"

    def __init__(self, root: str | Path, *, executable: str, version: tuple[int, int, int], env: Mapping[str, str], run: ProcessRunner.Run):
        self.root = Path(root)
        self.executable = executable
        self.version = version
        self.env = env
        self.run = run

    @property
    def folder(self) -> Path:
        return self.root / ProjectPython.FOLDER

    @property
    def interpreter(self) -> Path:
        return self.folder / "bin" / "python"

    def problem(self) -> str | None:
        """None when the folder is absent or healthy, else why it is not usable."""
        if not self.folder.exists():
            return None
        python = self.interpreter
        if python.is_symlink() and not python.exists():
            return "bin/python is a dangling link"
        if not python.exists():
            return "bin/python is missing"
        resolved = python.resolve()
        if not resolved.is_relative_to(self.folder.resolve()):
            return f"bin/python resolves outside the folder ({resolved})"
        if os.path.realpath(self.executable) == str(resolved):
            return None
        try:
            found = self.run(str(python), ["-I", "-B", "-c", ProjectPython.PROBE]).stdout
            major, minor = (int(part) for part in str(found).strip().split("."))
        except (LaunchError, ValueError):
            return "bin/python does not run"
        if (major, minor) < ProjectPython.MINIMUM:
            return f"bin/python is Python {major}.{minor}"
        return None

    def lines(self) -> list[str]:
        """The `python:` lines to print: the interpreter in use and, for a broken folder, how to fix it."""
        source = self.env.get(ProjectPython.SOURCE_ENV) or "started directly"
        lines = [f"python: {self.executable} ({'.'.join(str(part) for part in self.version)}, {source})"]
        reason = self.problem()
        if reason:
            lines.append(f"python: {self.folder} is broken ({reason}); fix: bash {ProjectPython.BOOTSTRAP} --force --cwd {self.root}")
        return lines
