"""The release planner on real temporary repositories."""

import pytest

from marketplace_release.bump_level import BumpLevel
from marketplace_release.manifests import Manifests
from marketplace_release.pull_request import PullRequest
from marketplace_release.release_planner import ReleasePlanner
from rl_testkit.fake_pulls import FakePulls
from rl_testkit.release_repo import ReleaseRepo


@pytest.fixture
def repo(tmp_path):
    return ReleaseRepo(tmp_path / "work")


ALPHA = {"plugins/alpha/skills/x.md": "x\n"}
BETA = {"plugins/beta/skills/y.md": "y\n"}


def plan(repo, pulls):
    return ReleasePlanner(repo.runner(), Manifests(repo.path), pulls).plan()


def merged(repo, name, files, subject="Merge pull request"):
    return repo.merge_branch(name, files, subject)


def test_a_merged_pr_on_one_plugin_bumps_that_plugin_and_the_metadata_only(repo):
    sha = merged(repo, "work", ALPHA)
    pulls = FakePulls({sha: [PullRequest(1, "fix: alpha", ())]})
    result = plan(repo, pulls)
    assert {name: str(version) for name, version in result.versions().items()} == {"alpha": "1.0.1"}
    assert str(result.metadata_version()) == "1.0.1"
    assert result.tags() == ["alpha/v1.0.1"]


def test_changes_outside_the_plugins_give_an_empty_plan(repo):
    sha = merged(
        repo,
        "docs",
        {
            "README.md": "# changed\n",
            ".github/workflows/x.yml": "name: x\n",
            "docs/tickets/PROJ-1/ticket.md": "# t\n",
            "release/note.md": "n\n",
        },
    )
    pulls = FakePulls({sha: [PullRequest(2, "feat: docs", ())]})
    result = plan(repo, pulls)
    assert result.is_empty()
    assert result.versions() == {}
    assert result.metadata_version() is None


def test_two_prs_on_one_plugin_bump_it_once_at_the_highest_level(repo):
    first = merged(repo, "one", BETA)
    second = merged(repo, "two", {"plugins/beta/skills/z.md": "z\n"})
    pulls = FakePulls(
        {first: [PullRequest(3, "fix: a", ())], second: [PullRequest(4, "feat: b", ())]}
    )
    result = plan(repo, pulls)
    assert {name: str(version) for name, version in result.versions().items()} == {"beta": "1.1.0"}
    assert str(result.metadata_version()) == "1.1.0"


def test_release_none_gives_no_bump_but_a_fix_on_the_same_plugin_gives_patch(repo):
    first = merged(repo, "one", ALPHA)
    pulls = FakePulls({first: [PullRequest(5, "feat: skipped", ("release:none",))]})
    assert plan(repo, pulls).is_empty()
    second = merged(repo, "two", {"plugins/alpha/skills/z.md": "z\n"})
    pulls.add(second, PullRequest(6, "fix: real", ()))
    result = plan(repo, pulls)
    assert {name: str(version) for name, version in result.versions().items()} == {"alpha": "1.0.1"}


def test_release_major_gives_the_next_major(repo):
    sha = merged(repo, "big", ALPHA)
    pulls = FakePulls({sha: [PullRequest(7, "fix: small", ("release:major",))]})
    result = plan(repo, pulls)
    assert {name: str(version) for name, version in result.versions().items()} == {"alpha": "2.0.0"}
    assert str(result.metadata_version()) == "2.0.0"


def test_only_commits_after_the_last_tag_count(repo):
    old = merged(repo, "old", ALPHA)
    repo.tag("alpha/v1.0.0", old)
    new = merged(repo, "new", {"plugins/alpha/skills/z.md": "z\n"})
    pulls = FakePulls(
        {old: [PullRequest(8, "feat!: old", ())], new: [PullRequest(9, "fix: new", ())]}
    )
    result = plan(repo, pulls)
    assert {name: str(version) for name, version in result.versions().items()} == {"alpha": "1.0.1"}


def test_a_release_commit_and_its_tag_end_the_window(repo):
    work = merged(repo, "work", ALPHA)
    repo.set_version("alpha", "1.0.1", "chore(release): alpha v1.0.1")
    repo.tag("alpha/v1.0.1")
    pulls = FakePulls({work: [PullRequest(10, "fix: x", ())]})
    assert plan(repo, pulls).is_empty()


def test_without_pulls_the_levels_come_from_the_commit_subjects(repo):
    merged(repo, "work", ALPHA, "feat(alpha): add a thing")
    merged(repo, "other", BETA, "Merge pull request #3 from acme/other")
    result = plan(repo, None)
    assert {name: str(version) for name, version in result.versions().items()} == {
        "alpha": "1.1.0",
        "beta": "1.0.1",
    }


def test_a_commit_without_an_associated_pr_uses_its_subject(repo):
    merged(repo, "work", ALPHA, "feat: direct")
    result = plan(repo, FakePulls({}))
    assert {name: str(version) for name, version in result.versions().items()} == {"alpha": "1.1.0"}


def test_one_api_call_per_sha_even_when_a_commit_touches_two_plugins(repo):
    sha = merged(repo, "both", {**ALPHA, **BETA})
    pulls = FakePulls({sha: [PullRequest(11, "fix: both", ())]})
    result = plan(repo, pulls)
    assert sorted(result.versions()) == ["alpha", "beta"]
    assert pulls.asked.count(sha) == 1


def test_the_levels_of_every_plugin_are_reported(repo):
    sha = merged(repo, "work", ALPHA)
    pulls = FakePulls({sha: [PullRequest(12, "feat: x", ())]})
    levels = plan(repo, pulls).as_json()["plugins"]
    assert levels["alpha"]["level"] == BumpLevel.MINOR.name.lower()
    assert "beta" not in levels
