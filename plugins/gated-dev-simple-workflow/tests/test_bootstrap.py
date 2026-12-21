"""scripts/bootstrap.sh: creates <main checkout>/.gep-sw-venv with uv (interpreter and venv inside the folder),
git-ignored through info/exclude, idempotent, one JSON line on stdout; checked with a fake uv and fake Pythons."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from gd_testkit import GD
from gd_testkit.fake_bin import FakeBin
from gd_testkit.fake_python import FakePython
from gd_testkit.fake_uv import FakeUv
from gd_testkit.git_repo import GitRepo
from gd_testkit.isolated_env import IsolatedEnv

BOOTSTRAP = GD / "scripts" / "bootstrap.sh"
RUN_SH = GD / "scripts" / "run.sh"
RUN_PYTHON = GD / "hooks" / "run-python.sh"
EXCLUDE_LINE = "/.gep-sw-venv/"


class BootstrapScene:
    """A repository with a linked worktree, an empty HOME and a PATH of git, mkdir, rm and (optionally) a fake uv,
    with no python3.14 or python3."""

    def __init__(self, tmp_path: Path, *, uv: bool = True):
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.root = GitRepo.init_repo(tmp_path / "repo")
        self.worktree = GitRepo.add_worktree(self.root, tmp_path / "wt", "feature")
        self.fake = FakeBin(tmp_path / "fake")
        for tool in ("git", "mkdir", "rm"):
            self.fake.link(tool)
        self.python = FakePython(tmp_path / "calls.log")
        self.uv = FakeUv(self.fake, self.python) if uv else None
        self.folder = self.root / ".gep-sw-venv"
        self.exclude = self.root / ".git" / "info" / "exclude"

    def env(self, **extra) -> dict[str, str]:
        return IsolatedEnv.clean({"PATH": str(self.fake.path)}, GitRepo.git_env(self.home), extra)

    def run(self, *args: str, cwd: Path | None = None, **extra) -> subprocess.CompletedProcess:
        return self.launch(BOOTSTRAP, *args, cwd=cwd, **extra)

    def launch(self, program: Path, *args: str, cwd: Path | None = None, **extra) -> subprocess.CompletedProcess:
        return subprocess.run(
            [shutil.which("bash"), str(program), *args],
            capture_output=True,
            text=True,
            env=self.env(**extra),
            cwd=cwd or self.root,
            timeout=60,
            check=False,
        )

    def snapshot(self) -> list[tuple]:
        """(relative path, type, link target, size, st_mtime_ns) of the folder and every entry in it."""
        rows = []
        for top, dirs, files in os.walk(self.folder, followlinks=False):
            for path in [Path(top)] + [Path(top) / name for name in dirs + files]:
                info = path.lstat()
                kind = "link" if path.is_symlink() else "dir" if path.is_dir() else "file"
                target = os.readlink(path) if kind == "link" else None
                rows.append((str(path.relative_to(self.folder)), kind, target, info.st_size, info.st_mtime_ns))
        return sorted(set(rows))

    def exclude_text(self) -> str:
        return self.exclude.read_text() if self.exclude.exists() else ""

    def created(self, proc: subprocess.CompletedProcess, created: bool) -> None:
        assert proc.returncode == 0, proc.stderr
        python = self.folder / "bin" / "python"
        assert proc.stdout == json.dumps({"python": str(python), "created": created}) + "\n"


def test_create_puts_interpreter_and_venv_inside_the_folder_and_excludes_it(tmp_path):
    scene = BootstrapScene(tmp_path)
    proc = scene.run()
    scene.created(proc, True)
    python = scene.folder / "bin" / "python"
    assert os.path.realpath(python).startswith(str(scene.folder / "python") + os.sep)
    assert (scene.folder / "python" / "cpython-3.14.0-fake" / "bin" / "python3.14").is_file()
    install = scene.uv.call("python", "install")
    assert "--no-bin" in install
    assert install[install.index("--install-dir") + 1] == str(scene.folder / "python")
    assert "--default" not in install
    found = str(scene.folder / "python" / "cpython-3.14-fake" / "bin" / "python3.14")
    venv = scene.uv.call("venv")
    assert "--allow-existing" in venv
    assert venv[venv.index("--python") + 1] == found
    assert venv[-1] == str(scene.folder)
    assert all(argv[0] == "--no-config" for argv in scene.uv.calls())
    assert "Installed Python 3.14.0 (fake)" in proc.stderr
    assert scene.exclude_text().splitlines().count(EXCLUDE_LINE) == 1
    assert GitRepo.git(scene.root, "status", "--porcelain") == ""
    assert GitRepo.git(scene.worktree, "status", "--porcelain") == ""
    assert list(scene.home.iterdir()) == []


@pytest.mark.parametrize("how", ["--cwd", "cwd"])
def test_from_a_linked_worktree_the_folder_goes_into_the_main_checkout(tmp_path, how):
    scene = BootstrapScene(tmp_path)
    if how == "--cwd":
        proc = scene.run("--cwd", str(scene.worktree), cwd=tmp_path)
    else:
        proc = scene.run(cwd=scene.worktree)
    scene.created(proc, True)
    assert (scene.folder / "bin" / "python").exists()
    assert not (scene.worktree / ".gep-sw-venv").exists()


@pytest.mark.parametrize("where", ["main", "worktree"])
def test_end_to_end_scripts_and_the_hook_run_with_the_bootstrapped_interpreter(tmp_path, where):
    scene = BootstrapScene(tmp_path)
    scene.created(scene.run(), True)
    cwd = scene.root if where == "main" else scene.worktree
    launch = scene.launch(RUN_SH, str(GD / "scripts" / "launch.py"), "--ensure-config", "--cwd", str(scene.root), cwd=cwd)
    assert launch.returncode == 0, launch.stderr
    hook = scene.launch(RUN_PYTHON, str(GD / "hooks" / "notify.py"), cwd=cwd, GATED_DEV_NOTIFY="0")
    assert (hook.returncode, hook.stdout, hook.stderr) == (0, "", "")
    runs = scene.python.runs(scene.folder / "bin" / "python")
    assert any(str(GD / "scripts" / "launch.py") in args for args in runs), runs
    assert any(str(GD / "hooks" / "notify.py") in args for args in runs), runs


def test_a_second_run_changes_nothing_and_calls_no_uv(tmp_path):
    scene = BootstrapScene(tmp_path)
    scene.created(scene.run(), True)
    before, exclude, calls = scene.snapshot(), scene.exclude_text(), scene.uv.calls()
    proc = scene.run()
    scene.created(proc, False)
    assert scene.snapshot() == before
    assert scene.exclude_text() == exclude
    assert scene.uv.calls() == calls


def test_a_second_run_restores_a_missing_exclude_line(tmp_path):
    scene = BootstrapScene(tmp_path)
    scene.created(scene.run(), True)
    scene.exclude.write_text("# kept\nno-newline-at-end")
    scene.created(scene.run(), False)
    assert scene.exclude_text() == f"# kept\nno-newline-at-end\n{EXCLUDE_LINE}\n"


def test_without_uv_one_line_exit_3_and_nothing_created(tmp_path):
    scene = BootstrapScene(tmp_path, uv=False)
    exclude = scene.exclude_text()
    proc = scene.run()
    assert (proc.returncode, proc.stdout) == (3, "")
    assert proc.stderr.count("\n") == 1
    assert "https://docs.astral.sh/uv/" in proc.stderr
    assert not scene.folder.exists()
    assert scene.exclude_text() == exclude
    assert list(scene.home.iterdir()) == []


@pytest.mark.parametrize("broken", ["missing", "dangling", "outside"])
def test_a_broken_folder_needs_force_and_force_rebuilds_it(tmp_path, broken):
    scene = BootstrapScene(tmp_path)
    scene.created(scene.run(), True)
    python = scene.folder / "bin" / "python"
    python.unlink()
    if broken == "dangling":
        python.symlink_to(scene.folder / "python" / "nope")
    elif broken == "outside":
        python.symlink_to(scene.python.new(tmp_path / "elsewhere" / "python"))
    before, calls = scene.snapshot(), scene.uv.calls()
    proc = scene.run()
    assert (proc.returncode, proc.stdout) == (1, "")
    assert proc.stderr.count("\n") == 1
    assert f"{scene.folder} is broken" in proc.stderr
    assert "bootstrap.sh --force" in proc.stderr
    assert scene.snapshot() == before
    assert scene.uv.calls() == calls
    scene.created(scene.run("--force"), True)
    assert os.path.realpath(python).startswith(str(scene.folder) + os.sep)


@pytest.mark.parametrize("fail", ["install", "venv"])
def test_a_failed_uv_step_removes_the_folder_it_created(tmp_path, fail):
    scene = BootstrapScene(tmp_path)
    exclude = scene.exclude_text()
    proc = scene.run(FAKE_UV_FAIL=fail)
    assert (proc.returncode, proc.stdout) == (1, "")
    assert "error: Failed" in proc.stderr
    assert not scene.folder.exists()
    assert scene.exclude_text() == exclude


def test_a_folder_that_existed_before_is_not_removed_without_force(tmp_path):
    scene = BootstrapScene(tmp_path)
    scene.created(scene.run(), True)
    (scene.folder / "bin" / "python").unlink()
    before = scene.snapshot()
    proc = scene.run(FAKE_UV_FAIL="install")
    assert proc.returncode == 1
    assert scene.snapshot() == before


def test_force_with_a_failing_uv_leaves_no_half_built_folder(tmp_path):
    scene = BootstrapScene(tmp_path)
    scene.created(scene.run(), True)
    proc = scene.run("--force", FAKE_UV_FAIL="venv")
    assert (proc.returncode, proc.stdout) == (1, "")
    assert not scene.folder.exists()


def test_outside_a_git_repository_one_line_exit_1(tmp_path):
    scene = BootstrapScene(tmp_path)
    plain = tmp_path / "plain"
    plain.mkdir()
    proc = scene.run(cwd=plain, GIT_CEILING_DIRECTORIES=str(tmp_path))
    assert (proc.returncode, proc.stdout) == (1, "")
    assert proc.stderr.count("\n") == 1
    assert scene.uv.calls() == []


@pytest.mark.parametrize("args", [["--bogus"], ["--cwd"], ["extra"]])
def test_a_usage_error_is_exit_2_with_the_usage_line(tmp_path, args):
    scene = BootstrapScene(tmp_path)
    proc = scene.run(*args)
    assert (proc.returncode, proc.stdout) == (2, "")
    assert proc.stderr.count("\n") == 1
    assert "Usage: bootstrap.sh [--cwd DIR] [--force]" in proc.stderr
    assert not scene.folder.exists()
