"""`release.py publish`: a released plugin becomes the content of a repository of its own."""

import io
import subprocess

import pytest

from marketplace_release.plugin_publisher import PluginPublisher
from marketplace_release.release_cli import ReleaseCli
from marketplace_release.release_error import ReleaseError
from rl_testkit.release_repo import ReleaseRepo

URL = "https://git.example.com/tools/market.git"
README = "# alpha\n\n/plugin marketplace add acme/demo\n/plugin install alpha@acme-demo\n"


@pytest.fixture
def repo(tmp_path):
    repo = ReleaseRepo(tmp_path / "work" / "source")
    repo.write_files({"plugins/alpha/hooks/gate.sh": "#!/bin/sh\n"})
    (repo.path / "plugins/alpha/hooks/gate.sh").chmod(0o755)
    repo.commit(
        {"LICENSE": "license text\n", "plugins/alpha/README.md": README, "plugins/alpha/tests/test_a.py": "\n"},
        "content",
    )
    repo.bare_remote()
    release(repo, "1.1.0")
    return repo


@pytest.fixture
def target(tmp_path, repo):
    path = tmp_path / "target.git"
    repo.git("init", "-q", "--bare", "-b", "main", str(path))
    return path


def release(repo, version):
    repo.set_version("alpha", version)
    repo.tag(f"alpha/v{version}")
    repo.git("push", "-q", "--tags", "origin", "main")


def publish(repo, target, push=True):
    out = io.StringIO()
    assert PluginPublisher(repo.runner(), "alpha", str(target), URL, "market", out=out).publish(push=push) == 0
    return out.getvalue()


def at_target(target, *args):
    return subprocess.run(["git", *args], cwd=target, capture_output=True, text=True, check=True).stdout


def commits(target):
    return at_target(target, "log", "--format=%s", "main").splitlines()


def test_the_first_publish_fills_an_empty_repository(repo, target):
    publish(repo, target)
    files = at_target(target, "ls-tree", "-r", "--name-only", "main").splitlines()
    assert files == [".claude-plugin/plugin.json", "LICENSE", "README.md", "hooks/gate.sh"]
    assert at_target(target, "ls-tree", "main", "hooks/gate.sh").startswith("100755 ")
    readme = at_target(target, "show", "main:README.md")
    assert readme == f"# alpha\n\n/plugin marketplace add {URL}\n/plugin install alpha@market\n"
    assert commits(target) == ["chore(release): alpha v1.1.0"]


def test_without_push_nothing_reaches_the_target(repo, target):
    assert "not pushed" in publish(repo, target, push=False)
    assert at_target(target, "for-each-ref") == ""


def test_the_next_release_is_one_more_commit_and_drops_removed_files(repo, target):
    publish(repo, target)
    repo.git("rm", "-q", "plugins/alpha/hooks/gate.sh")
    release(repo, "1.2.0")
    publish(repo, target)
    assert commits(target) == ["chore(release): alpha v1.2.0", "chore(release): alpha v1.1.0"]
    assert "hooks" not in at_target(target, "ls-tree", "-r", "--name-only", "main")


def test_publishing_twice_adds_no_commit(repo, target):
    publish(repo, target)
    assert "already published" in publish(repo, target)
    assert len(commits(target)) == 1


def test_changes_after_the_release_are_not_published(repo, target):
    repo.commit({"plugins/alpha/new.txt": "later\n"}, "after the release")
    repo.git("push", "-q", "origin", "main")
    publish(repo, target)
    assert "new.txt" not in at_target(target, "ls-tree", "-r", "--name-only", "main")


def test_a_release_the_checkout_lacks_is_fetched(repo, target, tmp_path):
    behind = repo.clone(tmp_path / "work" / "behind")
    release(repo, "1.2.0")
    publish(behind, target)
    assert commits(target) == ["chore(release): alpha v1.2.0"]


def test_a_target_with_another_plugin_is_refused(repo, target):
    repo.git("push", "-q", str(target), "main")
    with pytest.raises(ReleaseError, match="does not hold the plugin alpha"):
        publish(repo, target)


def test_a_newer_target_is_refused(repo, target, tmp_path):
    release(repo, "2.0.0")
    publish(repo, target)
    repo.git("push", "-q", "origin", ":refs/tags/alpha/v2.0.0")
    repo.git("tag", "-d", "alpha/v2.0.0")
    with pytest.raises(ReleaseError, match="newer than the release"):
        publish(repo, target)


def test_a_plugin_without_a_release_is_refused(repo, target):
    with pytest.raises(ReleaseError, match="beta: no release tag"):
        PluginPublisher(repo.runner(), "beta", str(target), URL, "market").publish()


def test_a_readme_without_install_commands_is_refused(repo, target):
    repo.write_files({"plugins/alpha/README.md": "# alpha\n"})
    release(repo, "1.2.0")
    with pytest.raises(ReleaseError, match="no install commands"):
        publish(repo, target)


def test_the_command_line_publishes(repo, target, monkeypatch):
    for key, value in repo.env.items():
        monkeypatch.setenv(key, value)
    argv = ["publish", "--plugin", "alpha", "--to", str(target), "--marketplace-url", URL]
    argv += ["--marketplace-name", "market", "--push"]
    out = io.StringIO()
    assert ReleaseCli(argv, repo.path, out=out).main() == 0
    assert "alpha/v1.1.0: pushed to main" in out.getvalue()
    assert commits(target) == ["chore(release): alpha v1.1.0"]
