import json
import os
import subprocess

import pytest

from dg_testkit import DG
from dg_testkit.entry_stubs import EntryStubs
from dg_testkit.isolated_env import IsolatedEnv
from dg_testkit.pythons import Pythons

STUBS = EntryStubs.stubs_of(DG)


@pytest.mark.parametrize("stub", STUBS, ids=EntryStubs.stub_id)
def test_stub_parses_as_python_37(stub):
    EntryStubs.check_parses_as_37(stub[0])


@pytest.mark.parametrize("stub", STUBS, ids=EntryStubs.stub_id)
def test_old_python_gets_exit_3(old_python, stub):
    EntryStubs.check_old_python_exit_3(old_python, stub[0])


def test_only_the_gate_and_settings_entry_stubs_ship():
    assert sorted(p.name for p in (DG / "lib").glob("*.py")) == ["gate_main.py", "settings_main.py"]


@pytest.mark.parametrize(
    ("env", "stdin", "stdout"),
    [
        ({"GATE_CLEF_ENABLED": "", "GATE_JEV_ENABLED": ""}, "not json", ""),
        ({}, "not json", '"permissionDecisionReason":"plugin-fault: bad hook input"'),
    ],
    ids=["both-off", "enabled"],
)
def test_314_imports_real_package(tmp_path, env, stdin, stdout):
    # P8: the stub hands over to the real package, not to a module planted next to the cwd.
    (tmp_path / "destructive_guard.py").write_text("raise SystemExit(99)\n")
    python = Pythons.require_new_python(os.environ)
    proc = subprocess.run(
        [python, "-I", str(DG / "lib" / "gate_main.py")],
        input=stdin,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=IsolatedEnv.clean(env),
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    if stdout:
        assert stdout in proc.stdout
        assert json.loads(proc.stdout)["continue"] is False
    else:
        assert proc.stdout == ""
