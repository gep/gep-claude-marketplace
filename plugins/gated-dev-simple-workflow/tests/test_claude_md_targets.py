"""ClaudeMdTargets and BaseBranch.files on a real repository."""

from pathlib import Path

import pytest

from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.claude_md_targets import ClaudeMdTargets
from gd_testkit.maint_repo import MaintRepo

PATHS = (
    "CLAUDE.md",
    "apps/web/CLAUDE.md",
    "apps/CLAUDE.md",
    ".claude/CLAUDE.md",
    "CLAUDE.local.md",
    "apps/web/CLAUDE.local.md",
    "docs/tickets/PROJ-1/CLAUDE.md",
    "docs/workflow/CLAUDE.md",
    ".claude/worktrees/x/CLAUDE.md",
    "docs/GUIDE.md",
    "notes/claude.md",
)
CONFIG = {"ticketsDir": "docs/tickets", "workflowDir": "docs/workflow", "claudeMd": {"enabled": True, "files": None}}


@pytest.fixture
def repo(tmp_path) -> MaintRepo:
    repo = MaintRepo(tmp_path)
    for path in PATHS:
        file = repo.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"# {path}\n")
    repo.git("add", "-f", "--", *PATHS)
    repo.git("commit", "-q", "-m", "add files")
    (repo.root / "untracked").mkdir()
    (repo.root / "untracked" / "CLAUDE.md").write_text("# untracked\n")
    return repo


def resolve(repo: MaintRepo, config: dict | None = None, *, root: Path | None = None) -> dict:
    base = BaseBranch(repo.root, repo.run, "main")
    return ClaudeMdTargets(root or repo.root, repo.run, config or CONFIG, base).resolve(repo.git("rev-parse", "HEAD"))


def with_files(files, **extra) -> dict:
    return {**CONFIG, "claudeMd": {"files": files}, **extra}


def test_files_lists_every_file_of_the_tree_at_a_commit(repo):
    at = repo.git("rev-parse", "HEAD")
    files = BaseBranch(repo.root, repo.run, "main").files(at)
    assert sorted(files) == sorted(["README.md", *PATHS])
    assert "untracked/CLAUDE.md" not in files


def test_the_default_set_is_every_claude_md_of_the_tree(repo):
    found = resolve(repo)
    assert found["targets"] == [".claude/CLAUDE.md", "CLAUDE.md", "apps/CLAUDE.md", "apps/web/CLAUDE.md"]
    assert found["missing"] == []


def test_local_files_ticket_and_workflow_files_worktrees_and_untracked_files_are_never_targets(repo):
    targets = resolve(repo)["targets"]
    for path in ("CLAUDE.local.md", "apps/web/CLAUDE.local.md", "docs/tickets/PROJ-1/CLAUDE.md", "docs/workflow/CLAUDE.md", ".claude/worktrees/x/CLAUDE.md", "untracked/CLAUDE.md"):
        assert path not in targets


def test_a_list_limits_the_targets_to_those_paths(repo):
    assert resolve(repo, with_files(["CLAUDE.md"])) == {"targets": ["CLAUDE.md"], "missing": []}


def test_a_glob_matches_below_a_directory(repo):
    found = resolve(repo, with_files(["apps/**/CLAUDE.md"]))
    assert found == {"targets": ["apps/CLAUDE.md", "apps/web/CLAUDE.md"], "missing": []}


def test_a_list_may_name_other_markdown_files(repo):
    assert resolve(repo, with_files(["docs/GUIDE.md", "CLAUDE.md"]))["targets"] == ["CLAUDE.md", "docs/GUIDE.md"]


def test_a_local_file_is_never_a_target_even_when_listed(repo):
    assert resolve(repo, with_files(["CLAUDE.local.md"])) == {"targets": [], "missing": ["CLAUDE.local.md"]}


def test_a_listed_ticket_file_is_never_a_target(repo):
    assert resolve(repo, with_files(["docs/tickets/**/CLAUDE.md"])) == {"targets": [], "missing": ["docs/tickets/**/CLAUDE.md"]}


def test_a_listed_entry_that_matches_nothing_is_missing(repo):
    found = resolve(repo, with_files(["CLAUDE.md", "nowhere/CLAUDE.md", "none/**/CLAUDE.md"]))
    assert found == {"targets": ["CLAUDE.md"], "missing": ["nowhere/CLAUDE.md", "none/**/CLAUDE.md"]}


def test_an_empty_list_has_no_targets(repo):
    assert resolve(repo, with_files([])) == {"targets": [], "missing": []}


def test_a_custom_tickets_dir_and_workflow_dir_are_honoured(repo):
    for path in ("tasks/T-1/CLAUDE.md", "flow/CLAUDE.md"):
        (repo.root / path).parent.mkdir(parents=True)
        (repo.root / path).write_text("# x\n")
    repo.git("add", "--", "tasks", "flow")
    repo.git("commit", "-q", "-m", "more")
    found = resolve(repo, {**CONFIG, "ticketsDir": "tasks", "workflowDir": "flow"})
    assert "tasks/T-1/CLAUDE.md" not in found["targets"] and "flow/CLAUDE.md" not in found["targets"]
    assert "docs/tickets/PROJ-1/CLAUDE.md" in found["targets"] and "docs/workflow/CLAUDE.md" in found["targets"]


def test_the_tree_of_the_given_commit_decides(repo):
    before = repo.git("rev-parse", "HEAD")
    (repo.root / "late").mkdir()
    (repo.root / "late" / "CLAUDE.md").write_text("# late\n")
    repo.git("add", "--", "late")
    repo.git("commit", "-q", "-m", "late")
    base = BaseBranch(repo.root, repo.run, "main")
    targets = ClaudeMdTargets(repo.root, repo.run, CONFIG, base)
    assert "late/CLAUDE.md" not in targets.resolve(before)["targets"]
    assert "late/CLAUDE.md" in targets.resolve(repo.git("rev-parse", "HEAD"))["targets"]


def test_a_registered_worktree_below_the_main_checkout_is_never_searched(repo):
    (repo.root / "wt").mkdir()
    (repo.root / "wt" / "CLAUDE.md").write_text("# wt\n")
    repo.git("add", "--", "wt")
    repo.git("commit", "-q", "-m", "wt files")
    (repo.root / "wt" / "CLAUDE.md").unlink()
    (repo.root / "wt").rmdir()
    repo.git("worktree", "add", "-q", "--detach", "wt")
    assert "wt/CLAUDE.md" in BaseBranch(repo.root, repo.run, "main").files(repo.git("rev-parse", "HEAD"))
    assert "wt/CLAUDE.md" not in resolve(repo)["targets"]
    assert "CLAUDE.md" in resolve(repo)["targets"]


def test_a_linked_worktree_as_root_finds_the_main_checkout_and_its_worktrees(repo, tmp_path):
    (repo.root / "wt").mkdir()
    (repo.root / "wt" / "CLAUDE.md").write_text("# wt\n")
    repo.git("add", "--", "wt")
    repo.git("commit", "-q", "-m", "wt files")
    (repo.root / "wt" / "CLAUDE.md").unlink()
    (repo.root / "wt").rmdir()
    repo.git("worktree", "add", "-q", "--detach", "wt")
    outside = tmp_path / "outside"
    repo.git("worktree", "add", "-q", "--detach", str(outside))
    assert "wt/CLAUDE.md" not in resolve(repo, root=outside)["targets"]
    assert "apps/CLAUDE.md" in resolve(repo, root=outside)["targets"]


def test_resolving_writes_nothing(repo):
    before = (repo.git("status", "--porcelain"), sorted(p.name for p in (repo.root / ".git").iterdir()))
    resolve(repo)
    resolve(repo, with_files(["apps/**/CLAUDE.md"]))
    assert (repo.git("status", "--porcelain"), sorted(p.name for p in (repo.root / ".git").iterdir())) == before
