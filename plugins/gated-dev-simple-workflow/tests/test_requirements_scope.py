"""The scope check of the requirements pass, against real repositories."""

import json
import os
from pathlib import Path

import pytest

from gated_dev.completed_run import CompletedRun
from gated_dev.flow_error import FlowError
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner
from gated_dev.requirements.requirements_scope import RequirementsScope
from gd_testkit.git_repo import GitRepo

CONFIG = ".claude/gated-dev-simple-workflow/config.json"
FLOW = ".git/gated-dev/flow"


def put(root: Path, path: str, text: str = "x\n") -> Path:
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return file


@pytest.fixture
def root(tmp_path):
    """A checkout with a tracked, a dirty and an untracked file, a hook, and the files of a running pass."""
    root = GitRepo.init_repo(tmp_path / "app")
    for path in ("src/clean.py", "src/dirty.py", "src/old name.py"):
        put(root, path, "one\ntwo\nthree\n")
    GitRepo.git(root, "add", "src")
    GitRepo.git(root, "commit", "-q", "-m", "files")
    put(root, ".git/info/exclude", "/.claude/gated-dev-simple-workflow/\n*.log\n")
    put(root, "src/dirty.py", "changed\n")
    put(root, "notes/todo.md")
    put(root, CONFIG, "{}\n")
    for path in ("all.json", "all.lock", "PROJ-1.json", "preflight/K-2.json", "preflight/input/K-1.json", "preflight/answers/K-1.json", "preflight/scope/all.json"):
        put(root, f"{FLOW}/{path}", "{}\n")
    return root


def scope(root, run=ProcessRunner.default_run):
    return RequirementsScope(root, root / ".git", run, root / FLOW / "all.json")


def test_nothing_changed(root):
    before = scope(root).snapshot()
    assert {"src/dirty.py", "notes/todo.md", CONFIG, ".git/config", f"{FLOW}/all.json"} <= before.keys()
    assert "src/clean.py" not in before
    assert scope(root).changed(before) == []
    assert scope(root).changed(json.loads(json.dumps(before))) == []


@pytest.mark.parametrize(
    "path",
    [
        "src/clean.py",
        "src/dirty.py",
        "notes/todo.md",
        "new dir/sub/caf\u00e9 \"x\".md",
        CONFIG,
        ".git/hooks/pre-commit",
        ".git/hooks/lib/helper.sh",
        ".git/config",
        ".git/config.worktree",
        ".git/info/exclude",
        ".git/info/attributes",
        f"{FLOW}/all.json",
        f"{FLOW}/preflight/K-2.json",
        f"{FLOW}/preflight/K-9.json",
        f"{FLOW}/preflight/input/K-1.json",
        f"{FLOW}/preflight/answers/K-1.json",
        f"{FLOW}/preflight/answers/K-9.json",
    ],
)
def test_a_changed_or_new_file_is_reported(root, path):
    before = scope(root).snapshot()
    text = (root / path).read_text() if (root / path).exists() else ""
    put(root, path, f"{text}\n# another\n")
    assert scope(root).changed(before, [root / FLOW / "preflight" / "K-1.json"]) == [path]


@pytest.mark.parametrize("path", ["src/clean.py", "src/dirty.py", "notes/todo.md", CONFIG, ".git/info/exclude", f"{FLOW}/all.json", f"{FLOW}/preflight/K-2.json"])
def test_a_removed_file_is_reported(root, path):
    before = scope(root).snapshot()
    (root / path).unlink()
    assert path in scope(root).changed(before)


def test_a_dirty_file_changed_to_the_same_size_is_reported(root):
    before = scope(root).snapshot()
    file = root / "src/dirty.py"
    stat = file.stat()
    file.write_text("CHANGED\n")
    os.utime(file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1))
    assert scope(root).changed(before) == ["src/dirty.py"]


def test_a_dirty_file_put_back_is_reported(root):
    before = scope(root).snapshot()
    GitRepo.git(root, "checkout", "-q", "--", "src/dirty.py")
    assert scope(root).changed(before) == ["src/dirty.py"]


def test_both_names_of_a_rename_are_reported(root):
    before = scope(root).snapshot()
    GitRepo.git(root, "mv", "src/old name.py", "src/new name.py")
    assert scope(root).changed(before) == ["src/new name.py", "src/old name.py"]


def test_a_link_is_reported_and_not_followed(root, tmp_path):
    put(tmp_path, "elsewhere/file")
    before = scope(root).snapshot()
    (root / ".git" / "hooks" / "linked").symlink_to(tmp_path / "elsewhere")
    assert scope(root).changed(before) == [".git/hooks/linked"]


def test_the_results_of_the_call_are_not_reported(root):
    before = scope(root).snapshot()
    results = [root / FLOW / "preflight" / f"{key}.json" for key in ("K-1", "K-2")]
    for result in results:
        result.write_text('{"questions": []}\n')
    assert scope(root).changed(before, results) == []
    assert scope(root).changed(before, results[:1]) == [f"{FLOW}/preflight/K-2.json"]


@pytest.mark.parametrize("path", [f"{FLOW}/PROJ-1.json", f"{FLOW}/all.lock", f"{FLOW}/PROJ-1.lock", f"{FLOW}/preflight/scope/all.json"])
def test_files_of_other_flows_and_locks_are_not_reported(root, path):
    before = scope(root).snapshot()
    put(root, path, "another\n")
    assert scope(root).changed(before) == []


def test_ignored_files_are_a_known_gap(root):
    before = scope(root).snapshot()
    put(root, "debug.log")
    assert scope(root).changed(before) == []


def test_a_git_dir_outside_the_checkout_is_named_in_full(root, tmp_path):
    worktree = GitRepo.add_worktree(root, tmp_path / "wt", "other")
    check = RequirementsScope(worktree, root / ".git", ProcessRunner.default_run, root / FLOW / "all.json")
    before = check.snapshot()
    hook = put(root, ".git/hooks/pre-commit")
    assert check.changed(before) == [hook.as_posix()]


def test_the_snapshot_takes_no_lock_and_writes_nothing(root):
    index = root / ".git" / "index"
    os.utime(root / "src/clean.py")  # a plain `git status` would refresh the index now
    before = index.stat().st_mtime_ns
    scope(root).snapshot()
    assert index.stat().st_mtime_ns == before


@pytest.mark.parametrize("before", [None, [], "x", {"src/clean.py": 1}])
def test_without_a_fingerprint_the_check_fails(root, before):
    with pytest.raises(FlowError, match="no usable fingerprint"):
        scope(root).changed(before)


def test_a_failing_git_is_a_flow_error(root):
    def failing(file, argv):
        raise LaunchError("git failed: fatal: not a repository")

    def undecodable(file, argv):
        return CompletedRun(b"?? \xff\0".decode("utf-8"), "")

    for run in (failing, undecodable):
        with pytest.raises(FlowError, match="cannot read the git status"):
            scope(root, run).snapshot()
