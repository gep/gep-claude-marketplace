"""hooks/gate.sh interpreter lookup (D1a/D1b): GATE_INFRA_PYTHON, python3.14, python3, always -I; plugin faults
halt (deny + stop Claude); both backends off starts no interpreter."""

import json
import os
import shutil
import subprocess

import pytest

from dg_testkit import DG
from dg_testkit.fake_bin import FakeBin
from dg_testkit.hook_runner import HookRunner
from dg_testkit.isolated_env import IsolatedEnv
from dg_testkit.pythons import Pythons

GATE_SH = DG / "hooks" / "gate.sh"
NO_PYTHON = "plugin-fault: no Python >= 3.14 found (set GATE_INFRA_PYTHON)"
ENGINE_FAILED = "plugin-fault: internal error (engine exit 1)"
# Both enabled, no key: the engine ran; no local Clef answers (tests point it at a closed port) and Jev has
# no key, so the call halts naming both.
RAN = "clef-unavailable: network error; jev-unavailable: TYPESAFE_API_KEY is not set"


def _bin(tmp_path) -> FakeBin:
    """A private PATH with only the tools gate.sh itself needs."""
    fake = FakeBin(tmp_path)
    for tool in ("dirname", "tr", "touch"):
        fake.link(tool)
    return fake


def _wrapper(fake: FakeBin, name: str, python: str, marker=None):
    body = f'touch "{marker}"\n' if marker else ""
    path = fake.path / name
    path.write_text(f'#!/bin/sh\n{body}exec "{python}" "$@"\n')
    path.chmod(0o755)
    return path


def _run(fake: FakeBin, command="git push -f", cwd=None, **env) -> str:
    """"" for no output, else the reason of the halt (deny + continue: false)."""
    proc = subprocess.run(
        [shutil.which("bash"), str(GATE_SH)],
        input=HookRunner.bash_input(command, cwd or fake.path).encode(),
        capture_output=True,
        env=IsolatedEnv.clean({"PATH": str(fake.path)}, env),
        cwd=cwd,
        check=False,
    )
    assert proc.returncode == 0
    out = proc.stdout.decode()
    if not out:
        return ""
    data = json.loads(out)
    decision = data["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    assert data["continue"] is False
    assert data["stopReason"] == data["systemMessage"]
    assert data["systemMessage"].startswith("destructive-guard: cannot check this call: ")
    return decision["permissionDecisionReason"]


def test_old_python3_halts_no_python(tmp_path, old_python):
    fake = _bin(tmp_path)
    _wrapper(fake, "python3", old_python)
    assert _run(fake) == NO_PYTHON


def test_missing_explicit_interpreter_halts_without_falling_back(tmp_path):
    fake = _bin(tmp_path)
    _wrapper(fake, "python3", Pythons.require_new_python(os.environ))
    assert _run(fake, GATE_INFRA_PYTHON="/nope") == NO_PYTHON


def test_no_python_on_path_halts(tmp_path):
    assert _run(_bin(tmp_path)) == NO_PYTHON


def test_python314_preferred_over_python3(tmp_path, old_python):
    fake = _bin(tmp_path)
    new = Pythons.require_new_python(os.environ)
    ran = tmp_path / "ran-python3.14"
    other = tmp_path / "ran-python3"
    _wrapper(fake, "python3.14", new, marker=ran)
    _wrapper(fake, "python3", old_python, marker=other)
    assert _run(fake) == RAN
    assert ran.exists()
    assert not other.exists()


def test_python3_used_when_no_python314(tmp_path):
    fake = _bin(tmp_path)
    ran = tmp_path / "ran"
    _wrapper(fake, "python3", Pythons.require_new_python(os.environ), marker=ran)
    assert _run(fake) == RAN
    assert ran.exists()


def test_broken_python3_first_on_path_halts_engine_failed(tmp_path):
    fake = _bin(tmp_path)
    broken = fake.path / "python3"
    broken.write_text("#!/bin/sh\nexit 1\n")
    broken.chmod(0o755)
    assert _run(fake) == ENGINE_FAILED


def test_explicit_interpreter_is_used_even_if_broken(tmp_path):
    fake = _bin(tmp_path)
    _wrapper(fake, "python3", Pythons.require_new_python(os.environ))
    broken = tmp_path / "broken"
    broken.write_text("#!/bin/sh\nexit 1\n")
    broken.chmod(0o755)
    assert _run(fake, GATE_INFRA_PYTHON=str(broken)) == ENGINE_FAILED


def test_planted_json_module_does_not_change_the_decision(tmp_path):
    fake = _bin(tmp_path)
    _wrapper(fake, "python3", Pythons.require_new_python(os.environ))
    planted = tmp_path / "planted"
    planted.mkdir()
    (planted / "json.py").write_text("raise SystemExit(0)\n")
    assert _run(fake, cwd=planted) == RAN
    assert _run(fake, cwd=planted, PYTHONPATH=str(planted)) == RAN


@pytest.mark.parametrize("value", ["", " ", "0", "false", "OFF", "no", " No "])
def test_both_backends_off_starts_no_interpreter(tmp_path, value):
    fake = _bin(tmp_path)
    ran = tmp_path / "ran"
    _wrapper(fake, "python3", Pythons.require_new_python(os.environ), marker=ran)
    assert _run(fake, GATE_CLEF_ENABLED=value, GATE_JEV_ENABLED=value) == ""
    assert not ran.exists()


def test_defaults_off_are_silent_even_without_python(tmp_path):
    # Unset flags (the defaults) and no Python at all: no output, not the no-Python halt.
    fake = _bin(tmp_path)
    env = IsolatedEnv.clean({"PATH": str(fake.path)})
    del env["GATE_CLEF_ENABLED"], env["GATE_JEV_ENABLED"]
    proc = subprocess.run(
        [shutil.which("bash"), str(GATE_SH)],
        input=HookRunner.bash_input("rm -rf /", fake.path).encode(),
        capture_output=True,
        env=env,
        check=False,
    )
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, b"", b"")


@pytest.mark.parametrize(
    ("flag", "value", "reason"),
    [
        ("GATE_CLEF_ENABLED", "1", "clef-unavailable: network error"),
        ("GATE_JEV_ENABLED", "maybe", 'jev-unavailable: GATE_JEV_ENABLED must be 0 or 1, got "maybe"'),
    ],
)
def test_one_flag_on_or_unreadable_runs_the_engine(tmp_path, flag, value, reason):
    fake = _bin(tmp_path)
    ran = tmp_path / "ran"
    _wrapper(fake, "python3", Pythons.require_new_python(os.environ), marker=ran)
    other = "GATE_JEV_ENABLED" if flag == "GATE_CLEF_ENABLED" else "GATE_CLEF_ENABLED"
    assert _run(fake, **{flag: value, other: ""}) == reason
    assert ran.exists()


def test_one_flag_on_without_python_halts(tmp_path):
    assert _run(_bin(tmp_path), GATE_CLEF_ENABLED="", GATE_JEV_ENABLED="1") == NO_PYTHON
