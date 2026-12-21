"""Fake interpreters for the launcher tests: bash wrappers that log every call to one shared calls.log."""

import os
import shlex
import shutil
from pathlib import Path

from .pythons import Pythons


class FakePython:
    """Writes executable wrappers whose shebang is the absolute bash, so they run on a PATH of fakes only.

    A `new` wrapper execs the real Python 3.14 (`Pythons.require_new_python`). An `old` wrapper answers the version
    probe (any argument containing `version_info`) with exit 1 and exits 97 on any other call, so a test can show it
    never ran a script. Every call appends `<invoked path>\t<args>` to `log` (newlines in args as spaces).
    """

    PROBE_MARK = "version_info"
    OLD_EXIT = 97

    _LOG = "args=\"$*\"\nprintf '%s\\t%s\\n' \"$0\" \"${{args//$'\\n'/ }}\" >> {log}\n"
    _NEW = "#!{bash}\n" + _LOG + 'exec {python} "$@"\n'
    _OLD = (
        "#!{bash}\n"
        + _LOG
        + 'for arg in "$@"; do\n'
        + "  case $arg in *{mark}*) exit 1 ;; esac\n"
        + "done\n"
        + "exit {code}\n"
    )

    def __init__(self, log: Path):
        self.log = Path(log)
        bash = shutil.which("bash")
        if bash is None:
            raise FileNotFoundError("bash not found on PATH")
        self._bash = bash
        self._python = Pythons.require_new_python(os.environ)

    def text(self, kind: str) -> str:
        """The wrapper script of `kind` (`new` or `old`)."""
        log = shlex.quote(str(self.log))
        if kind == "new":
            return FakePython._NEW.format(bash=self._bash, log=log, python=shlex.quote(self._python))
        if kind == "old":
            return FakePython._OLD.format(bash=self._bash, log=log, mark=FakePython.PROBE_MARK, code=FakePython.OLD_EXIT)
        raise ValueError(f"unknown kind {kind!r}")

    def write(self, path: Path, kind: str) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.text(kind))
        path.chmod(0o755)
        return path

    def new(self, path: Path) -> Path:
        return self.write(path, "new")

    def old(self, path: Path) -> Path:
        return self.write(path, "old")

    def calls(self) -> list[tuple[str, str]]:
        """Every call as (invoked path, space-joined arguments), in order."""
        if not self.log.exists():
            return []
        return [tuple(line.split("\t", 1)) for line in self.log.read_text().splitlines() if line]

    def probes(self, path: Path) -> int:
        """How often `path` was called with the version probe."""
        return sum(1 for who, args in self.calls() if who == str(path) and FakePython.PROBE_MARK in args)

    def runs(self, path: Path) -> list[str]:
        """The arguments of every call of `path` that was not the version probe."""
        return [args for who, args in self.calls() if who == str(path) and FakePython.PROBE_MARK not in args]
