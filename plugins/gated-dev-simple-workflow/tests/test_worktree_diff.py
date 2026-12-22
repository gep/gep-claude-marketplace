"""WorktreeDiff: what a maintenance worktree changed against its base branch, read through git."""

import pytest

from gated_dev.guidance.worktree_diff import WorktreeDiff
from gated_dev.launch_error import LaunchError
from gd_testkit.retro_repo import RetroRepo

PLAN = f"{RetroRepo.GUIDANCE}/plan.md"
DEV = f"{RetroRepo.GUIDANCE}/dev.md"
LOG = RetroRepo.LOG


@pytest.fixture
def repo(tmp_path) -> RetroRepo:
    repo = RetroRepo(tmp_path)
    repo.commit_base({PLAN: "plan\n", LOG: "log\n", "src/app/main.py": "x = 1\n"})
    repo.start()
    return repo


def diff(repo: RetroRepo, base_ref: str = "origin/main") -> WorktreeDiff:
    return WorktreeDiff(repo.worktree, base_ref, repo.maint.run)


def test_merge_base_and_head_differ_once_the_base_branch_moved(repo):
    start = repo.maint.head()
    moved = repo.commit_base({"README.md": "# moved on\n"})
    assert diff(repo).merge_base() == start
    assert diff(repo).head() == moved


@pytest.mark.parametrize("method", ["merge_base", "head"])
def test_a_missing_base_ref_names_the_fetch_command(repo, method):
    with pytest.raises(LaunchError, match="origin/nope not found; run: git fetch origin nope"):
        getattr(diff(repo, "origin/nope"), method)()


def test_changes_hold_committed_uncommitted_and_untracked_files(repo):
    repo.write(PLAN, "changed\n")
    repo.commit()
    repo.delete(LOG)
    repo.write("notes.txt", "x\n")
    d = diff(repo)
    assert d.changes(d.merge_base()) == {PLAN: "M", LOG: "D", "notes.txt": "A"}


def test_old_and_new_text(repo):
    repo.write(PLAN, "changed\n")
    repo.write(DEV, "new\n")
    d = diff(repo)
    base = d.merge_base()
    assert (d.old_text(base, PLAN), d.new_text(PLAN)) == ("plan\n", "changed\n")
    assert (d.old_text(base, DEV), d.new_text(DEV)) == (None, "new\n")
    assert d.new_text("missing.md") is None


def test_exists_answers_from_the_tree_of_the_base_commit(repo):
    repo.write("own.txt", "written by the session\n")
    repo.commit()
    repo.delete("src/app/main.py")
    d = diff(repo)
    base = d.merge_base()
    assert d.exists(base, "src/app/main.py")
    assert d.exists(base, "src/app")
    assert d.exists(base, "src/app/")
    assert d.exists(base, "README.md")
    assert not d.exists(base, "own.txt")
    assert not d.exists(base, "src/other.py")


@pytest.mark.parametrize("path", ["", "/", "/README.md", "./README.md", "src/../README.md", "src/app/..", "."])
def test_exists_is_false_for_absolute_and_dotted_paths(repo, path):
    d = diff(repo)
    assert not d.exists(d.merge_base(), path)


def test_outside_lists_every_path_that_may_not_change():
    d = WorktreeDiff(".", "origin/main", None)
    changes = {"a.md": "D", "b.md": "M", "c.md": "D", "d.md": "A", "e.md": "A"}
    found = d.outside(changes, free={"a.md"}, kept={"b.md", "c.md", "d.md"})
    assert [(p.file, p.line, p.reason) for p in found] == [
        ("c.md", None, "changed outside the allowed paths: c.md (deleted)"),
        ("e.md", None, "changed outside the allowed paths: e.md"),
    ]
