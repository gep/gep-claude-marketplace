"""Shared logic of the entry-stub tests."""

import ast
import re
import subprocess
from pathlib import Path
from typing import ClassVar

from . import GD


class EntryStubs:
    # (stub path, package module the stub imports)
    STUBS: ClassVar[list[tuple[Path, str]]] = [
        (GD / "scripts" / "launch.py", "launch"),
        (GD / "scripts" / "watch_pr.py", "watch_pr"),
        (GD / "scripts" / "flow.py", "flow"),
        (GD / "scripts" / "maint.py", "maint"),
        (GD / "scripts" / "guidance.py", "guidance"),
        (GD / "scripts" / "run_record.py", "run_record"),
        (GD / "scripts" / "feedback.py", "feedback"),
        (GD / "scripts" / "preflight_seed.py", "preflight_seed"),
        (GD / "hooks" / "notify.py", "notify"),
    ]
    TOO_OLD = re.compile(r"^Requires Python 3\.14\+, found 3\.\d+ at .+\. Fix: bash (?P<script>.+)\n$")

    @classmethod
    def stubs_of(cls, plugin_dir: Path) -> list[tuple[Path, str]]:
        return [(p, m) for p, m in cls.STUBS if plugin_dir in p.parents]

    @staticmethod
    def stub_id(param: tuple[Path, str]) -> str:
        return param[0].name

    @staticmethod
    def check_parses_as_37(stub: Path) -> None:
        ast.parse(stub.read_text(), filename=str(stub), feature_version=(3, 7))

    @classmethod
    def check_old_python_exit_3(cls, old_python: str, stub: Path) -> None:
        proc = subprocess.run([old_python, "-I", str(stub)], capture_output=True, text=True, check=False)
        assert proc.returncode == 3, proc.stderr
        match = cls.TOO_OLD.match(proc.stderr)
        assert match, proc.stderr
        # The message names the real bootstrap.sh of the plugin the stub belongs to.
        assert match["script"] == str(stub.resolve().parent.parent / "scripts" / "bootstrap.sh"), proc.stderr
        assert Path(match["script"]).is_file()
        assert proc.stdout == ""

