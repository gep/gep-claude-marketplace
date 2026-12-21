"""Git history: the last release of a plugin and the first-parent commits since."""

import pytest

from marketplace_release.git_runner import GitRunner
from marketplace_release.last_release import LastRelease
from marketplace_release.main_history import MainHistory
from marketplace_release.release_error import ReleaseError
from rl_testkit.release_repo import ReleaseRepo


@pytest.fixture
def repo(tmp_path):
    return ReleaseRepo(tmp_path / "work")


ALPHA_FILE = "plugins/alpha/skills/x.md"
BETA_FILE = "plugins/beta/skills/y.md"


def test_the_tag_beats_the_fallback(repo):
    repo.set_version("alpha", "1.1.0")
    later = repo.commit({ALPHA_FILE: "x\n"}, "feat: later")
    repo.tag("alpha/v1.1.1")
    last = LastRelease(repo.runner(), "alpha")
    assert last.tag() == "alpha/v1.1.1"
    assert last.commit() == later


def test_the_highest_tag_wins_by_version_not_by_text(repo):
    repo.tag("alpha/v1.9.0")
    newest = repo.commit({ALPHA_FILE: "x\n"}, "fix: x")
    repo.tag("alpha/v1.10.0")
    repo.tag("alpha/vfoo")
    repo.tag("alpha-extra/v9.9.9")
    last = LastRelease(repo.runner(), "alpha")
    assert last.tag() == "alpha/v1.10.0"
    assert last.commit() == newest


def test_a_tag_that_is_not_merged_into_head_is_ignored(repo):
    repo.git("checkout", "-q", "-b", "side")
    repo.commit({ALPHA_FILE: "x\n"}, "side work")
    repo.tag("alpha/v5.0.0")
    repo.git("checkout", "-q", "main")
    assert LastRelease(repo.runner(), "alpha").tag() is None


def test_the_fallback_finds_the_commit_that_changed_the_version(repo):
    changed = repo.set_version("alpha", "1.2.0")
    repo.commit({ALPHA_FILE: "x\n"}, "feat: work")
    repo.set_description("alpha", "Another description.")
    last = LastRelease(repo.runner(), "alpha")
    assert last.tag() is None
    assert last.commit() == changed


def test_the_fallback_is_the_commit_that_added_plugin_json(repo):
    added = repo.commit(
        {
            "plugins/gamma/.claude-plugin/plugin.json": ReleaseRepo.dump(
                {"name": "gamma", "version": "0.1.0", "description": "g"}
            )
        },
        "feat: add gamma",
    )
    repo.commit({"plugins/gamma/x.md": "x\n"}, "fix: gamma")
    assert LastRelease(repo.runner(), "gamma").commit() == added


def test_the_fallback_reaches_the_root_commit(repo):
    repo.commit({ALPHA_FILE: "x\n"}, "feat: work")
    assert LastRelease(repo.runner(), "alpha").commit() == repo.initial


def test_a_plugin_without_manifest_has_no_last_release(repo):
    assert LastRelease(repo.runner(), "missing").commit() is None


def test_the_history_lists_merge_commits_with_the_files_of_the_whole_branch(repo):
    merge = repo.merge_branch("one", {ALPHA_FILE: "x\n", "README.md": "changed\n"}, "feat: one")
    commits = MainHistory(repo.runner(), repo.initial).commits()
    assert [c.sha for c in commits] == [merge]
    assert commits[0].subject == "feat: one"
    assert set(commits[0].files) == {ALPHA_FILE, "README.md"}


def test_the_history_skips_release_commits_and_honours_the_base(repo):
    first = repo.commit({ALPHA_FILE: "x\n"}, "fix: first")
    repo.commit({".claude-plugin/marketplace.json": "{}\n"}, "chore(release): alpha v1.0.1")
    second = repo.commit({BETA_FILE: "y\n"}, "fix: second")
    git = repo.runner()
    assert [c.sha for c in MainHistory(git, repo.initial).commits()] == [first, second]
    assert [c.sha for c in MainHistory(git, first).commits()] == [second]


def test_without_a_base_the_history_starts_at_the_root_commit(repo):
    work = repo.commit({ALPHA_FILE: "x\n"}, "fix: first")
    commits = MainHistory(repo.runner(), None).commits()
    assert [c.sha for c in commits] == [repo.initial, work]
    assert "plugins/alpha/.claude-plugin/plugin.json" in commits[0].files
    assert commits[1].files == (ALPHA_FILE,)


def test_the_history_keeps_odd_file_names_whole(repo):
    odd = "plugins/alpha/with space/ünï.md"
    repo.commit({odd: "x\n"}, "fix: odd")
    assert MainHistory(repo.runner(), repo.initial).commits()[0].files == (odd,)


def test_show_of_a_missing_path_is_none(repo):
    git = repo.runner()
    assert git.show("HEAD", "nope.txt") is None
    assert git.show("HEAD", "README.md") == "# demo\n"


def test_a_failing_command_raises_with_the_error(repo):
    git = GitRunner(repo.path, repo.env)
    with pytest.raises(ReleaseError, match="rev-parse"):
        git.run("rev-parse", "--verify", "nonexistent")
    assert git.run("rev-parse", "--verify", "nonexistent", check=False) == ""
    assert git.ok("rev-parse", "--verify", "HEAD")
    assert not git.ok("rev-parse", "--verify", "nonexistent")
