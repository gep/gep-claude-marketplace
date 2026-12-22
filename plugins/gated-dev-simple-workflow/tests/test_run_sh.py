"""scripts/run.sh: interpreter lookup (GATE_INFRA_PYTHON, <main>/.gep-sw-venv, python3.14, python3), version
check, -I, pass-through, one-line Python error naming bootstrap.sh; skills use it."""

import os
import re
import shutil
import subprocess

import pytest

from gd_testkit import GD
from gd_testkit.fake_bin import FakeBin
from gd_testkit.fake_python import FakePython
from gd_testkit.git_repo import GitRepo
from gd_testkit.isolated_env import IsolatedEnv
from gd_testkit.pythons import Pythons

RUN_SH = GD / "scripts" / "run.sh"
BOOTSTRAP = GD / "scripts" / "bootstrap.sh"
TOO_OLD = re.compile(r"^Requires Python 3\.14\+, .+ Fix: .*bootstrap\.sh")
SHOW = "import os, sys\nprint(os.environ.get('GATED_DEV_PYTHON_SOURCE'), sys.argv[1:])\n"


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
    for path in [*GD.glob("skills/**/*.md"), *GD.glob("agents/*.md"), GD / "README.md", *GD.glob("docs/**/*.md")]:
        for n, line in enumerate(path.read_text().splitlines(), 1):
            assert not bare.search(line), f"{path.relative_to(GD)}:{n} starts Python directly; use scripts/run.sh"


def _scene(tmp_path, *, git=True):
    """A repository with a linked worktree, a PATH of fakes (with or without git) and a shared calls.log."""
    repo = GitRepo.init_repo(tmp_path / "repo")
    worktree = GitRepo.add_worktree(repo, tmp_path / "wt", "feature")
    fake = FakeBin(tmp_path / "fake")
    if git:
        fake.link("git")
    script = tmp_path / "s.py"
    script.write_text(SHOW)
    return repo, worktree, fake, FakePython(tmp_path / "calls.log"), script


def _in(fake: FakeBin, tmp_path, script, *args, cwd, **env):
    """run.sh with an explicit cwd (never the pytest cwd: the real main checkout may hold a .gep-sw-venv)."""
    return _run(fake, script, *args, cwd=cwd, **GitRepo.git_env(tmp_path), **env)


@pytest.mark.parametrize("where", ["main", "worktree", "subdirectory"])
def test_gep_sw_venv_of_the_main_checkout_wins_over_python314_and_python3(tmp_path, where):
    repo, worktree, fake, py, script = _scene(tmp_path)
    venv = py.new(repo / ".gep-sw-venv" / "bin" / "python")
    py.new(fake.path / "python3.14")
    py.new(fake.path / "python3")
    cwd = {"main": repo, "worktree": worktree, "subdirectory": worktree / "sub"}[where]
    cwd.mkdir(exist_ok=True)
    proc = _in(fake, tmp_path, script, "a b", "c", cwd=cwd)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, ".gep-sw-venv ['a b', 'c']\n", "")
    assert py.runs(venv) == [f"-I {script} a b c"]
    assert {who for who, _ in py.calls()} == {str(venv)}


def test_gate_infra_python_wins_over_gep_sw_venv(tmp_path):
    repo, _, fake, py, script = _scene(tmp_path)
    venv = py.new(repo / ".gep-sw-venv" / "bin" / "python")
    explicit = py.new(tmp_path / "explicit" / "python")
    proc = _in(fake, tmp_path, script, cwd=repo, GATE_INFRA_PYTHON=explicit)
    assert (proc.returncode, proc.stdout) == (0, "GATE_INFRA_PYTHON []\n")
    assert py.runs(explicit) == [f"-I {script}"]
    assert py.probes(venv) == 0 and py.runs(venv) == []


def test_an_unusable_gate_infra_python_is_the_only_candidate(tmp_path):
    repo, _, fake, py, script = _scene(tmp_path)
    py.new(repo / ".gep-sw-venv" / "bin" / "python")
    py.new(fake.path / "python3")
    explicit = py.old(tmp_path / "explicit" / "python")
    proc = _in(fake, tmp_path, script, cwd=repo, GATE_INFRA_PYTHON=explicit)
    assert (proc.returncode, proc.stdout) == (3, "")
    assert proc.stderr == (
        f"Requires Python 3.14+, GATE_INFRA_PYTHON={explicit} is not one. Fix: point GATE_INFRA_PYTHON at a "
        f"Python 3.14+, or unset it and run: bash {BOOTSTRAP}\n"
    )
    assert TOO_OLD.match(proc.stderr)
    assert {who for who, _ in py.calls()} == {str(explicit)}
    assert py.runs(explicit) == []


def test_an_old_python3_is_probed_only_and_the_line_names_bootstrap(tmp_path):
    repo, _, fake, py, script = _scene(tmp_path)
    old = py.old(fake.path / "python3")
    proc = _in(fake, tmp_path, script, cwd=repo)
    assert (proc.returncode, proc.stdout) == (3, "")
    assert proc.stderr == (
        f"Requires Python 3.14+, none found ({repo}/.gep-sw-venv, python3.14, python3). Fix: bash {BOOTSTRAP}\n"
    )
    assert TOO_OLD.match(proc.stderr)
    assert py.probes(old) == 1 and py.runs(old) == []


@pytest.mark.parametrize("broken", ["no-bin-python", "old-bin-python"])
def test_a_broken_folder_is_skipped_and_the_line_names_bootstrap_force(tmp_path, broken):
    repo, _, fake, py, script = _scene(tmp_path)
    folder = repo / ".gep-sw-venv"
    folder.mkdir()
    if broken == "old-bin-python":
        py.old(folder / "bin" / "python")
    proc = _in(fake, tmp_path, script, cwd=repo)
    assert (proc.returncode, proc.stdout) == (3, "")
    assert proc.stderr == (
        f"Requires Python 3.14+, none found ({folder} is broken, python3.14, python3). "
        f"Fix: bash {BOOTSTRAP} --force\n"
    )
    assert TOO_OLD.match(proc.stderr)
    assert py.runs(folder / "bin" / "python") == []


def test_a_broken_folder_falls_back_to_python314(tmp_path):
    repo, worktree, fake, py, script = _scene(tmp_path)
    (repo / ".gep-sw-venv").mkdir()
    py314 = py.new(fake.path / "python3.14")
    proc = _in(fake, tmp_path, script, cwd=worktree)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "python3.14 []\n", "")
    assert py.runs(py314) == [f"-I {script}"]


def test_outside_a_git_repository_the_folder_step_is_skipped_silently(tmp_path):
    _, _, fake, py, script = _scene(tmp_path)
    py3 = py.new(fake.path / "python3")
    plain = tmp_path / "plain"
    plain.mkdir()
    proc = _in(fake, tmp_path, script, cwd=plain, GIT_CEILING_DIRECTORIES=tmp_path)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "python3 []\n", "")
    assert py.runs(py3) == [f"-I {script}"]


def test_without_git_on_path_the_folder_step_is_skipped_silently(tmp_path):
    repo, _, fake, py, script = _scene(tmp_path, git=False)
    venv = py.new(repo / ".gep-sw-venv" / "bin" / "python")
    py3 = py.new(fake.path / "python3")
    proc = _in(fake, tmp_path, script, cwd=repo)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "python3 []\n", "")
    assert py.runs(py3) == [f"-I {script}"]
    assert [who for who, _ in py.calls()] == [str(py3), str(py3)]
    assert py.probes(venv) == 0


@pytest.mark.parametrize("source", ["GATE_INFRA_PYTHON", ".gep-sw-venv", "python3.14", "python3"])
def test_the_source_of_the_interpreter_reaches_the_script(tmp_path, source):
    repo, _, fake, py, script = _scene(tmp_path)
    env = {}
    if source == "GATE_INFRA_PYTHON":
        env["GATE_INFRA_PYTHON"] = py.new(tmp_path / "explicit" / "python")
    elif source == ".gep-sw-venv":
        py.new(repo / ".gep-sw-venv" / "bin" / "python")
    else:
        py.new(fake.path / source)
    if source == "python3.14":
        py.old(fake.path / "python3")
    proc = _in(fake, tmp_path, script, cwd=repo, **env)
    assert (proc.returncode, proc.stdout) == (0, f"{source} []\n")
