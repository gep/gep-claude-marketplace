"""scripts/run.sh: interpreter lookup, -I, pass-through, one-line Python error; skills use it."""

import os
import re
import shutil
import subprocess

from gd_testkit import GD
from gd_testkit.fake_bin import FakeBin
from gd_testkit.isolated_env import IsolatedEnv
from gd_testkit.pythons import Pythons

RUN_SH = GD / "scripts" / "run.sh"
TOO_OLD = re.compile(r"^Requires Python 3\.14\+, .+ Fix: uv venv --python 3\.14 ")


def _wrapper(fake: FakeBin, name: str, python: str):
    path = fake.path / name
    path.write_text(f'#!/bin/sh\nexec "{python}" "$@"\n')
    path.chmod(0o755)


def _run(fake: FakeBin, *args, cwd=None, **env):
    return subprocess.run(
        [shutil.which("bash"), str(RUN_SH), *map(str, args)],
        capture_output=True,
        text=True,
        env=IsolatedEnv.clean({"PATH": str(fake.path)}, env),
        cwd=cwd,
        check=False,
    )


def test_python314_preferred_and_output_and_exit_code_pass_through(tmp_path, old_python):
    fake = FakeBin(tmp_path)
    _wrapper(fake, "python3.14", Pythons.require_new_python(os.environ))
    _wrapper(fake, "python3", old_python)
    script = tmp_path / "s.py"
    script.write_text("import sys\nprint(sys.version_info[:2] >= (3, 14), sys.flags.isolated)\nsys.exit(5)\n")
    proc = _run(fake, script, cwd=tmp_path)
    assert (proc.returncode, proc.stdout) == (5, "True 1\n")


def test_no_python_is_one_line_exit_3(tmp_path):
    proc = _run(FakeBin(tmp_path), tmp_path / "s.py")
    assert proc.returncode == 3
    assert TOO_OLD.match(proc.stderr) and proc.stderr.count("\n") == 1


def test_old_python_is_one_line_exit_3(tmp_path, old_python):
    fake = FakeBin(tmp_path)
    _wrapper(fake, "python3", old_python)
    proc = _run(fake, GD / "scripts" / "flow.py", "status")
    assert proc.returncode == 3
    assert TOO_OLD.match(proc.stderr) and proc.stderr.count("\n") == 1


def test_shipped_docs_start_python_only_through_run_sh():
    bare = re.compile(r"python3(\.\d+)?\s+-I\b|GATE_INFRA_PYTHON\"?\s+-I\b")
    for path in [*GD.glob("skills/**/*.md"), *GD.glob("agents/*.md"), GD / "README.md"]:
        for n, line in enumerate(path.read_text().splitlines(), 1):
            assert not bare.search(line), f"{path.relative_to(GD)}:{n} starts Python directly; use scripts/run.sh"
