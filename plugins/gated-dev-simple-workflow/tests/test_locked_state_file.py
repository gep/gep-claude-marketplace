"""LockedStateFile and GitCommonDir: the shared base of the flow state and the maintenance state."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from gated_dev.completed_run import CompletedRun
from gated_dev.git_common_dir import GitCommonDir
from gated_dev.locked_state_file import LockedStateFile

BUSY = "demo: busy (pid {pid}, {lock})"


class DemoError(Exception):
    pass


def new_file(tmp_path, *, is_alive=lambda pid: False, label="") -> LockedStateFile:
    return LockedStateFile(
        tmp_path / "state" / "demo.json",
        lock_path=tmp_path / "state" / "demo.lock",
        error=DemoError,
        busy=BUSY,
        is_alive=is_alive,
        label=label,
    )


# --- file ---------------------------------------------------------------------


def test_reading_a_missing_file_gives_none(tmp_path):
    assert new_file(tmp_path).read() is None


@pytest.mark.parametrize("content", ["{not json", ""])
def test_unreadable_content_raises_the_given_error(tmp_path, content):
    file = new_file(tmp_path)
    file.path.parent.mkdir()
    file.path.write_text(content)
    with pytest.raises(DemoError, match="cannot read .*demo.json"):
        file.read()


def test_a_directory_in_place_of_the_file_raises_the_given_error(tmp_path):
    file = new_file(tmp_path)
    file.path.mkdir(parents=True)
    with pytest.raises(DemoError, match="cannot read"):
        file.read()


def test_write_creates_the_directory_and_round_trips(tmp_path):
    file = new_file(tmp_path)
    file.write({"version": 1, "items": ["a", "b"]})
    assert file.read() == {"version": 1, "items": ["a", "b"]}
    assert file.path.read_text().endswith("}\n")


def test_write_leaves_no_temp_file(tmp_path):
    file = new_file(tmp_path)
    file.write({"a": 1})
    file.write({"a": 2})
    assert sorted(p.name for p in file.path.parent.iterdir()) == ["demo.json"]


def test_a_failed_write_raises_the_given_error_and_keeps_the_file(tmp_path):
    file = new_file(tmp_path)
    file.write({"a": 1})
    (file.path.parent / f"demo.json.{os.getpid()}.tmp").mkdir()  # the temp name is taken by a directory
    with pytest.raises(DemoError, match="cannot write"):
        file.write({"a": 2})
    assert file.read() == {"a": 1}


# --- lock ---------------------------------------------------------------------


def test_lock_written_and_released(tmp_path):
    file = new_file(tmp_path)
    file.acquire(pid=4242)
    assert file.lock_path.read_text().strip() == "4242"
    file.release()
    assert not file.lock_path.exists()


def test_a_live_holder_is_refused_with_the_busy_message(tmp_path):
    first = new_file(tmp_path, is_alive=lambda pid: True)
    first.acquire(pid=111)
    second = new_file(tmp_path, is_alive=lambda pid: pid == 111)
    with pytest.raises(DemoError, match=r"demo: busy \(pid 111, .*demo.lock\)"):
        second.acquire(pid=222)
    second.release()  # not the holder: leaves the lock alone
    assert first.lock_path.read_text().strip() == "111"


def test_the_lock_of_a_dead_pid_is_taken_over(tmp_path):
    file = new_file(tmp_path)
    file.path.parent.mkdir()
    file.lock_path.write_text("999\n")
    file.acquire(pid=222)
    assert file.lock_path.read_text().strip() == "222"


def test_a_garbage_lock_is_taken_over(tmp_path):
    file = new_file(tmp_path, is_alive=lambda pid: True)
    file.path.parent.mkdir()
    file.lock_path.write_text("junk")
    file.acquire(pid=5)
    assert file.lock_path.read_text().strip() == "5"


def test_a_lock_that_keeps_reappearing_cannot_be_taken_and_names_the_label(tmp_path, monkeypatch):
    file = new_file(tmp_path, label="PROJ-100")

    def always_taken(*args, **kwargs):
        raise FileExistsError

    monkeypatch.setattr(os, "open", always_taken)
    with pytest.raises(DemoError, match=r"PROJ-100: cannot take the lock .*demo.lock"):
        file.acquire(pid=1)


def test_locked_holds_the_lock_for_the_body_and_releases_after_an_error(tmp_path):
    file = new_file(tmp_path)
    with file.locked():
        assert file.lock_path.read_text().strip() == str(os.getpid())
    assert not file.lock_path.exists()
    with pytest.raises(RuntimeError), file.locked():
        raise RuntimeError("boom")
    assert not file.lock_path.exists()


# --- defaults and helpers -------------------------------------------------------


def test_the_default_liveness_check_knows_this_process_and_a_missing_one():
    assert LockedStateFile._default_is_alive(os.getpid()) is True
    assert LockedStateFile._default_is_alive(2**22 + 12345) is False


def test_iso_is_utc_with_seconds_and_z():
    assert LockedStateFile.iso(datetime(2026, 11, 22, 9, 0, 0, 5, tzinfo=UTC)) == "2026-11-22T09:00:00Z"
    assert LockedStateFile._default_now().tzinfo is not None


# --- git common dir -------------------------------------------------------------


def test_git_common_dir_joins_a_relative_output_to_the_root(tmp_path):
    calls = []

    def run(file, argv):
        calls.append((file, argv))
        return CompletedRun(".git\n", "")

    assert GitCommonDir(tmp_path, run, DemoError).join("gated-dev", "maint") == tmp_path / ".git" / "gated-dev" / "maint"
    assert calls == [("git", ["-C", str(tmp_path), "rev-parse", "--git-common-dir"])]


def test_git_common_dir_keeps_an_absolute_output(tmp_path):
    common = GitCommonDir(tmp_path, lambda f, a: CompletedRun("/abs/common\n", ""), DemoError)
    assert common.join("gated-dev", "flow") == Path("/abs/common/gated-dev/flow")


def test_git_common_dir_with_no_output_raises_the_given_error(tmp_path):
    with pytest.raises(DemoError, match="git printed no common dir"):
        GitCommonDir(tmp_path, lambda f, a: CompletedRun("\n", ""), DemoError).join("x")
