"""hooks/run-python.sh: interpreter lookup of scripts/run.sh (GATE_INFRA_PYTHON, <main>/.gep-sw-venv, python3.14,
python3), -I, best-effort exit 0."""

import os
import shutil
import subprocess

import pytest

from gd_testkit import GD
from gd_testkit.fake_bin import FakeBin
from gd_testkit.fake_python import FakePython
from gd_testkit.git_repo import GitRepo
from gd_testkit.isolated_env import IsolatedEnv
from gd_testkit.pythons import Pythons

RUN_PYTHON = GD / "hooks" / "run-python.sh"


def _bin(tmp_path) -> FakeBin:
    fake = FakeBin(tmp_path)
    fake.link("touch")
    return fake


def _wrapper(fake: FakeBin, name: str, python: str, marker=None):
    body = f'touch "{marker}"\n' if marker else ""
    path = fake.path / name
    path.write_text(f'#!/bin/sh\n{body}exec "{python}" "$@"\n')
    path.chmod(0o755)
    return path


def _script(tmp_path, body="import sys\nprint('ran', sys.argv[1:])\n"):
    script = tmp_path / "script.py"
    script.write_text(body)
    return script


def _run(fake: FakeBin, script, *args, cwd=None, **env):
    return subprocess.run(
        [shutil.which("bash"), str(RUN_PYTHON), str(script), *args],
        capture_output=True,
        text=True,
        env=IsolatedEnv.clean({"PATH": str(fake.path)}, env),
        cwd=cwd,
        check=False,
    )


def test_python314_preferred_over_python3(tmp_path, old_python):
    fake = _bin(tmp_path)
    ran, other = tmp_path / "ran-314", tmp_path / "ran-3"
    _wrapper(fake, "python3.14", Pythons.require_new_python(os.environ), marker=ran)
    _wrapper(fake, "python3", old_python, marker=other)
    _run(fake, _script(tmp_path))
    assert ran.exists()
    assert not other.exists()


def test_python3_used_when_no_python314(tmp_path):
    fake = _bin(tmp_path)
    ran = tmp_path / "ran"
    _wrapper(fake, "python3", Pythons.require_new_python(os.environ), marker=ran)
    _run(fake, _script(tmp_path))
    assert ran.exists()


def test_explicit_interpreter_wins_and_a_broken_one_is_silent(tmp_path):
    fake = _bin(tmp_path)
    ran = tmp_path / "ran"
    _wrapper(fake, "python3", Pythons.require_new_python(os.environ), marker=ran)
    proc = _run(fake, _script(tmp_path), GATE_INFRA_PYTHON="/nope")
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")
    assert not ran.exists()


def test_no_python_is_silent(tmp_path):
    proc = _run(_bin(tmp_path), _script(tmp_path))
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")


def test_old_python_exit_3_is_silent(tmp_path, old_python):
    fake = _bin(tmp_path)
    _wrapper(fake, "python3", old_python)
    proc = _run(fake, GD / "hooks" / "notify.py", GATE_INFRA_PYTHON="", TICKET_FLOW_KEY="PROJ-1")
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")


def test_arguments_are_passed_through(tmp_path):
    fake = _bin(tmp_path)
    out = tmp_path / "out.txt"
    script = _script(tmp_path, f"import sys\nopen({str(out)!r}, 'w').write('|'.join(sys.argv[1:]))\n")
    _run(fake, script, "a b", "c", GATE_INFRA_PYTHON=Pythons.require_new_python(os.environ))
    assert out.read_text() == "a b|c"


def test_planted_json_module_is_ignored(tmp_path):
    fake = _bin(tmp_path)
    planted = tmp_path / "planted"
    planted.mkdir()
    (planted / "json.py").write_text("raise SystemExit(99)\n")
    out = tmp_path / "out.txt"
    script = _script(tmp_path, f"import json\nopen({str(out)!r}, 'w').write(json.dumps([1]))\n")
    python = Pythons.require_new_python(os.environ)
    _run(fake, script, cwd=planted, GATE_INFRA_PYTHON=python, PYTHONPATH=str(planted))
    assert out.read_text() == "[1]"


def _scene(tmp_path):
    """A repository with a linked worktree, a PATH of fakes holding git and a shared calls.log."""
    repo = GitRepo.init_repo(tmp_path / "repo")
    worktree = GitRepo.add_worktree(repo, tmp_path / "wt", "feature")
    fake = FakeBin(tmp_path / "fake")
    fake.link("git")
    return repo, worktree, fake, FakePython(tmp_path / "calls.log"), _script(tmp_path)


@pytest.mark.parametrize("where", ["main", "worktree"])
def test_gep_sw_venv_of_the_main_checkout_wins(tmp_path, where):
    repo, worktree, fake, py, script = _scene(tmp_path)
    venv = py.new(repo / ".gep-sw-venv" / "bin" / "python")
    py.new(fake.path / "python3.14")
    py.new(fake.path / "python3")
    cwd = repo if where == "main" else worktree
    proc = _run(fake, script, "x", cwd=cwd, **GitRepo.git_env(tmp_path))
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")
    assert py.runs(venv) == [f"-I {script} x"]
    assert {who for who, _ in py.calls()} == {str(venv)}


def test_gate_infra_python_wins_over_gep_sw_venv(tmp_path):
    repo, _, fake, py, script = _scene(tmp_path)
    venv = py.new(repo / ".gep-sw-venv" / "bin" / "python")
    explicit = py.new(tmp_path / "explicit" / "python")
    proc = _run(fake, script, cwd=repo, GATE_INFRA_PYTHON=str(explicit), **GitRepo.git_env(tmp_path))
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")
    assert py.runs(explicit) == [f"-I {script}"]
    assert py.probes(venv) == 0


def test_an_old_python3_is_probed_only_and_silent(tmp_path):
    repo, _, fake, py, script = _scene(tmp_path)
    old = py.old(fake.path / "python3")
    proc = _run(fake, script, cwd=repo, **GitRepo.git_env(tmp_path))
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")
    assert py.probes(old) == 1 and py.runs(old) == []


def test_a_broken_folder_is_silent_and_falls_back_to_python314(tmp_path):
    repo, worktree, fake, py, script = _scene(tmp_path)
    (repo / ".gep-sw-venv").mkdir()
    py314 = py.new(fake.path / "python3.14")
    proc = _run(fake, script, cwd=worktree, **GitRepo.git_env(tmp_path))
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")
    assert py.runs(py314) == [f"-I {script}"]
