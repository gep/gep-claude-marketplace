"""The guidance rules of one commit (gated_dev.guidance.guidance_snapshot): counts per role and changes between commits."""

import pytest

from gated_dev.guidance.guidance_snapshot import GuidanceSnapshot
from gated_dev.launch_error import LaunchError
from gd_testkit.retro_repo import RetroRepo

NONE = {"spec": 0, "design": 0, "plan": 0, "dev": 0, "review": 0}


def guidance(role: str, *lines: str) -> str:
    return "\n".join([f"# Guidance: {role}", "", *lines]) + "\n"


def snapshot(repo: RetroRepo, commit: str) -> GuidanceSnapshot:
    return GuidanceSnapshot(repo.maint.run, repo.root, repo.WORKFLOW_DIR, commit)


@pytest.fixture
def repo(tmp_path) -> RetroRepo:
    return RetroRepo(tmp_path)


def path(repo: RetroRepo, role: str) -> str:
    return f"{repo.GUIDANCE}/{role}.md"


def test_the_counts_cover_every_role(repo):
    commit = repo.commit_base(
        {
            path(repo, "spec"): guidance("spec", "- **G-spec-1** Name the user. (manual)"),
            path(repo, "design"): guidance("design", "- **G-design-1** Use the tokens. (manual)", "- **G-design-4** Show errors. (manual)"),
            path(repo, "plan"): guidance("plan", "- **G-plan-1** Order the steps. (manual)"),
            path(repo, "dev"): guidance(
                "dev", "- **G-dev-1** Run the linter. (manual)", "", "## pawn", "", "- **G-dev-2** Copy the text", "  as it is. (retro-1: PROJ-1, PROJ-2)"
            ),
            path(repo, "review"): guidance("review", "- **G-review-1** Read the tests. (manual)", "- no id, not a rule"),
        }
    )
    assert snapshot(repo, commit).counts() == {"spec": 1, "design": 2, "plan": 1, "dev": 2, "review": 1}


def test_a_missing_or_empty_file_counts_zero(repo):
    before = repo.maint.git("rev-parse", "HEAD")
    commit = repo.commit_base({path(repo, "plan"): "", path(repo, "dev"): guidance("dev")})
    assert snapshot(repo, before).counts() == NONE
    assert snapshot(repo, commit).counts() == NONE


def test_the_commit_counts_and_not_the_working_tree(repo):
    commit = repo.commit_base({path(repo, "dev"): guidance("dev", "- **G-dev-1** Run the linter. (manual)")})
    (repo.root / path(repo, "dev")).write_text(guidance("dev"), encoding="utf-8")
    assert snapshot(repo, commit).counts() == {**NONE, "dev": 1}


def test_an_unknown_commit_is_an_error_and_not_zero_rules(repo):
    with pytest.raises(LaunchError):
        snapshot(repo, "f" * 40).counts()


def test_the_changes_count_added_changed_and_removed_rules_across_roles(repo):
    base = repo.commit_base(
        {
            path(repo, "plan"): guidance("plan", "- **G-plan-1** Order the steps. (manual)", "- **G-plan-2** Old. (retro-1: PROJ-1, PROJ-2)"),
            path(repo, "dev"): guidance(
                "dev", "- **G-dev-1** Run the linter. (retro-1: PROJ-1, PROJ-2)", "- **G-dev-2** Keep the origin. (retro-1: PROJ-1, PROJ-2)"
            ),
        }
    )
    head = repo.commit_base(
        {
            path(repo, "plan"): guidance("plan", "- **G-plan-1** Order the steps. (manual)"),
            path(repo, "dev"): guidance(
                "dev", "- **G-dev-1** Run the formatter. (retro-1: PROJ-1, PROJ-2)", "- **G-dev-2** Keep the origin. (retro-3: PROJ-1, PROJ-2)"
            ),
            path(repo, "review"): guidance("review", *[f"- **G-review-{n}** New rule {n}. (manual)" for n in (1, 2, 3)]),
        }
    )
    assert snapshot(repo, head).changes_since(snapshot(repo, base)) == {"added": 3, "changed": 2, "removed": 1}
    assert snapshot(repo, base).changes_since(snapshot(repo, head)) == {"added": 1, "changed": 2, "removed": 3}


def test_a_moved_or_rewrapped_rule_is_no_change(repo):
    base = repo.commit_base(
        {path(repo, "dev"): guidance("dev", "- **G-dev-1** Run the linter before the commit. (manual)", "- **G-dev-2** Second. (manual)")}
    )
    head = repo.commit_base(
        {
            path(repo, "dev"): guidance(
                "dev", "- **G-dev-2** Second. (manual)", "", "## godzilla", "", "- **G-dev-1** Run the linter", "  before the commit. (manual)"
            )
        }
    )
    assert snapshot(repo, head).changes_since(snapshot(repo, base)) == {"added": 0, "changed": 0, "removed": 0}
    assert snapshot(repo, base).changes_since(snapshot(repo, base)) == {"added": 0, "changed": 0, "removed": 0}
