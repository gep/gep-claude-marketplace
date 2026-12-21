"""ProjectPython: the `python:` lines of `launch.py --ensure-config` and the health check of `<root>/.gep-sw-venv`."""

import pytest

from gated_dev.completed_run import CompletedRun
from gated_dev.launch_error import LaunchError
from gated_dev.project_python import ProjectPython

VERSION = (3, 14, 2)


@pytest.fixture
def probe():
    """A fake `run`: answers every call with the given stdout, or raises; records the calls."""

    class Probe:
        def __init__(self):
            self.calls = []
            self.stdout = "3.14\n"
            self.error = None

        def __call__(self, file, argv):
            self.calls.append([file, *argv])
            if self.error:
                raise LaunchError(self.error)
            return CompletedRun(self.stdout, "")

    return Probe()


def project(root, probe, *, executable="/usr/bin/python3", env=None):
    return ProjectPython(root, executable=executable, version=VERSION, env=env or {}, run=probe)


def folder_with_link(root, target):
    """`<root>/.gep-sw-venv/bin/python` as a link to `target` (which may be missing or outside)."""
    (root / ".gep-sw-venv" / "bin").mkdir(parents=True)
    link = root / ".gep-sw-venv" / "bin" / "python"
    link.symlink_to(target)
    return link


def fix_line(root):
    return f"python: {root}/.gep-sw-venv is broken ({{reason}}); fix: bash {ProjectPython.BOOTSTRAP} --force --cwd {root}"


def test_the_constants_name_the_folder_the_exclude_line_and_the_real_script():
    assert (ProjectPython.FOLDER, ProjectPython.EXCLUDE, ProjectPython.SOURCE_ENV) == (".gep-sw-venv", "/.gep-sw-venv/", "GATED_DEV_PYTHON_SOURCE")
    assert ProjectPython.BOOTSTRAP.name == "bootstrap.sh"
    assert ProjectPython.BOOTSTRAP.is_file()


@pytest.mark.parametrize("source", [".gep-sw-venv", "python3.14", "python3", "GATE_INFRA_PYTHON"])
def test_the_source_label_comes_from_the_environment(tmp_path, probe, source):
    lines = project(tmp_path, probe, env={"GATED_DEV_PYTHON_SOURCE": source}).lines()
    assert lines == [f"python: /usr/bin/python3 (3.14.2, {source})"]


def test_without_the_variable_the_source_is_started_directly(tmp_path, probe):
    assert project(tmp_path, probe).lines() == ["python: /usr/bin/python3 (3.14.2, started directly)"]


def test_an_empty_variable_counts_as_missing(tmp_path, probe):
    assert project(tmp_path, probe, env={"GATED_DEV_PYTHON_SOURCE": ""}).lines() == ["python: /usr/bin/python3 (3.14.2, started directly)"]


def test_no_folder_gives_one_line_and_no_probe(tmp_path, probe):
    p = project(tmp_path, probe)
    assert p.problem() is None
    assert len(p.lines()) == 1
    assert probe.calls == []


def test_a_healthy_folder_gives_one_line(tmp_path, probe):
    target = tmp_path / ".gep-sw-venv" / "python" / "cpython" / "bin" / "python3.14"
    target.parent.mkdir(parents=True)
    target.write_text("")
    link = folder_with_link(tmp_path, target)
    p = project(tmp_path, probe)
    assert p.problem() is None
    assert len(p.lines()) == 1
    call = probe.calls[0]
    assert call[:4] == [str(link), "-I", "-B", "-c"]


def test_the_running_folder_interpreter_is_not_probed(tmp_path, probe):
    target = tmp_path / ".gep-sw-venv" / "python" / "bin" / "python3.14"
    target.parent.mkdir(parents=True)
    target.write_text("")
    link = folder_with_link(tmp_path, target)
    p = project(tmp_path, probe, executable=str(link), env={"GATED_DEV_PYTHON_SOURCE": ".gep-sw-venv"})
    assert p.problem() is None
    assert p.lines() == [f"python: {link} (3.14.2, .gep-sw-venv)"]
    assert probe.calls == []


def test_a_folder_without_bin_python_is_broken(tmp_path, probe):
    (tmp_path / ".gep-sw-venv").mkdir()
    p = project(tmp_path, probe)
    assert p.problem() == "bin/python is missing"
    assert p.lines()[1] == fix_line(tmp_path).format(reason="bin/python is missing")
    assert len(p.lines()) == 2
    assert probe.calls == []


def test_a_dangling_link_is_broken(tmp_path, probe):
    folder_with_link(tmp_path, tmp_path / "gone" / "python3.14")
    p = project(tmp_path, probe)
    assert p.problem() == "bin/python is a dangling link"
    assert p.lines()[1] == fix_line(tmp_path).format(reason="bin/python is a dangling link")
    assert probe.calls == []


def test_a_link_resolving_outside_the_folder_is_broken(tmp_path, probe):
    outside = tmp_path / "elsewhere" / "python3.14"
    outside.parent.mkdir()
    outside.write_text("")
    folder_with_link(tmp_path, outside)
    p = project(tmp_path, probe)
    reason = f"bin/python resolves outside the folder ({outside.resolve()})"
    assert p.problem() == reason
    assert p.lines()[1] == fix_line(tmp_path).format(reason=reason)
    assert probe.calls == []


def test_a_probe_that_fails_is_broken(tmp_path, probe):
    target = tmp_path / ".gep-sw-venv" / "python3.14"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("")
    folder_with_link(tmp_path, target)
    probe.error = "boom"
    p = project(tmp_path, probe)
    assert p.problem() == "bin/python does not run"
    assert p.lines()[1] == fix_line(tmp_path).format(reason="bin/python does not run")


@pytest.mark.parametrize("stdout", ["", "garbage\n", "3\n"])
def test_a_probe_without_a_version_is_broken(tmp_path, probe, stdout):
    target = tmp_path / ".gep-sw-venv" / "python3.14"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("")
    folder_with_link(tmp_path, target)
    probe.stdout = stdout
    assert project(tmp_path, probe).problem() == "bin/python does not run"


@pytest.mark.parametrize("stdout, reason", [("3.13\n", "bin/python is Python 3.13"), ("2.7\n", "bin/python is Python 2.7")])
def test_a_probe_below_3_14_is_broken(tmp_path, probe, stdout, reason):
    target = tmp_path / ".gep-sw-venv" / "python3.13"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("")
    folder_with_link(tmp_path, target)
    probe.stdout = stdout
    p = project(tmp_path, probe)
    assert p.problem() == reason
    assert p.lines()[1] == fix_line(tmp_path).format(reason=reason)


def test_a_newer_python_is_healthy(tmp_path, probe):
    target = tmp_path / ".gep-sw-venv" / "python3.15"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("")
    folder_with_link(tmp_path, target)
    probe.stdout = "3.15\n"
    assert project(tmp_path, probe).problem() is None
