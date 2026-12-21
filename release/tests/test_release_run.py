"""The release run on real temporary repositories with a bare remote: checks, commit, tags and the push retry."""

import io
import json
import shlex
import sys

import pytest

from marketplace_release.pull_request import PullRequest
from marketplace_release.release_error import ReleaseError
from marketplace_release.release_run import ReleaseRun
from rl_testkit.fake_pulls import FakePulls
from rl_testkit.racing_release_run import RacingReleaseRun
from rl_testkit.release_repo import ReleaseRepo

CATALOG = ".claude-plugin/marketplace.json"
ALPHA_JSON = "plugins/alpha/.claude-plugin/plugin.json"


@pytest.fixture
def repo(tmp_path):
    repo = ReleaseRepo(tmp_path / "work")
    repo.bare_remote()
    return repo


@pytest.fixture
def pulls():
    return FakePulls()


def land(repo, pulls, name, files, title):
    """Merge a branch like GitHub does, record its pull request and push main to the remote."""
    sha = repo.merge_branch(name, files, f"Merge pull request from acme/{name}")
    pulls.add(sha, PullRequest(None, title, ()))
    repo.git("push", "-q", "origin", "main")
    return sha


def release(repo, pulls, push=True, **options):
    out = io.StringIO()
    code = ReleaseRun(repo.runner(), repo.path, pulls, out=out, **options).run(push=push)
    return code, out.getvalue()


def remote_git(repo, *args):
    return repo.git("-C", str(repo.remote), *args)


def remote_head(repo):
    return remote_git(repo, "rev-parse", "refs/heads/main").strip()


def remote_tags(repo):
    return sorted(remote_git(repo, "tag", "--list").split())


def remote_message(repo, rev="refs/heads/main"):
    """The exact commit message, as stored in the commit object."""
    return remote_git(repo, "cat-file", "commit", rev).split("\n\n", 1)[1]


def remote_json(repo, path, rev="refs/heads/main"):
    return json.loads(remote_git(repo, "show", f"{rev}:{path}"))


def test_a_push_releases_the_changed_plugin_with_the_exact_message_and_tag(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    code, out = release(repo, pulls)
    assert code == 0
    assert remote_message(repo) == "chore(release): alpha v1.0.1\n\nmarketplace 1.0.1\n"
    assert remote_tags(repo) == ["alpha/v1.0.1"]
    assert remote_git(repo, "rev-parse", "alpha/v1.0.1^{commit}").strip() == remote_head(repo)
    assert remote_json(repo, ALPHA_JSON)["version"] == "1.0.1"
    catalog = remote_json(repo, CATALOG)
    assert catalog["metadata"]["version"] == "1.0.1"
    assert {entry["name"]: entry["version"] for entry in catalog["plugins"]} == {"alpha": "1.0.1", "beta": "1.0.0"}
    assert "alpha v1.0.1" in out
    assert repo.git("status", "--short") == ""


def test_the_release_commit_changes_only_the_manifests(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "feat: alpha")
    assert release(repo, pulls)[0] == 0
    changed = remote_git(repo, "diff", "--name-only", "main^1", "main").split()
    assert changed == [CATALOG, ALPHA_JSON]


def test_nothing_to_release_makes_no_commit(repo, pulls):
    land(repo, pulls, "docs", {"README.md": "# changed\n"}, "feat: docs")
    before = remote_head(repo)
    code, out = release(repo, pulls)
    assert code == 0
    assert "nothing to release" in out
    assert remote_head(repo) == before
    assert remote_tags(repo) == []


def test_a_failing_check_makes_no_commit_and_exits_1(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    before = remote_head(repo)
    code, out = release(repo, pulls, checks=["false"])
    assert code == 1
    assert "false" in out
    assert remote_head(repo) == before
    assert repo.head() == before
    assert remote_tags(repo) == []
    assert repo.git("tag", "--list") == ""
    assert repo.git("status", "--short") == ""


def test_the_checks_see_the_new_versions(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    script = (
        "import json, sys; "
        f"data = json.load(open({CATALOG!r})); "
        "sys.exit(0 if data['metadata']['version'] == '1.0.1' else 1)"
    )
    check = shlex.join([sys.executable, "-I", "-c", script])
    assert release(repo, pulls, checks=[check, "true"])[0] == 0
    assert remote_tags(repo) == ["alpha/v1.0.1"]


def test_manifest_problems_after_the_bump_make_no_commit(repo, pulls):
    repo.set_description("beta", "Only in plugin.json.", "docs: beta")
    repo.git("push", "-q", "origin", "main")
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    before = remote_head(repo)
    code, out = release(repo, pulls)
    assert code == 1
    assert "beta: description differs" in out
    assert remote_head(repo) == before
    assert repo.git("status", "--short") == ""


def test_two_merges_each_followed_by_a_run_give_two_consecutive_releases(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: one")
    assert release(repo, pulls)[0] == 0
    land(repo, pulls, "two", {"plugins/alpha/skills/y.md": "y\n"}, "fix: two")
    assert release(repo, pulls)[0] == 0
    assert remote_tags(repo) == ["alpha/v1.0.1", "alpha/v1.0.2"]
    subjects = remote_git(repo, "log", "--first-parent", "--format=%s", "main").splitlines()
    assert subjects[0] == "chore(release): alpha v1.0.2"
    assert subjects[2] == "chore(release): alpha v1.0.1"
    assert remote_json(repo, CATALOG)["metadata"]["version"] == "1.0.2"


def test_one_run_after_two_merges_gives_one_release(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: one")
    land(repo, pulls, "two", {"plugins/alpha/skills/y.md": "y\n"}, "fix: two")
    assert release(repo, pulls)[0] == 0
    assert remote_tags(repo) == ["alpha/v1.0.1"]
    subjects = remote_git(repo, "log", "--first-parent", "--format=%s", "main").splitlines()
    assert [s for s in subjects if s.startswith("chore(release):")] == ["chore(release): alpha v1.0.1"]


def test_a_run_after_a_release_with_nothing_new_releases_nothing(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: one")
    assert release(repo, pulls)[0] == 0
    head = remote_head(repo)
    code, out = release(repo, pulls)
    assert code == 0
    assert "nothing to release" in out
    assert remote_head(repo) == head


def test_a_race_is_retried_on_the_new_head_and_releases_both_plugins(repo, pulls, tmp_path):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    racer = repo.clone(tmp_path / "racer")
    out = io.StringIO()
    run = RacingReleaseRun(racer, pulls, repo.runner(), repo.path, pulls, out=out)
    assert run.run(push=True) == 0
    assert run.races == 1
    assert remote_tags(repo) == ["alpha/v1.0.1", "beta/v1.1.0"]
    assert remote_message(repo) == "chore(release): alpha v1.0.1, beta v1.1.0\n\nmarketplace 1.1.0\n"
    assert remote_git(repo, "rev-parse", "main^1").strip() == racer.head()
    assert "attempt 1/3" in out.getvalue()
    assert sorted(repo.git("tag", "--list").split()) == ["alpha/v1.0.1", "beta/v1.1.0"]


def test_exhausted_attempts_exit_1_and_push_no_tags(repo, pulls, tmp_path):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    racer = repo.clone(tmp_path / "racer")
    out = io.StringIO()
    run = RacingReleaseRun(racer, pulls, repo.runner(), repo.path, pulls, out=out, attempts=2, races=99)
    assert run.run(push=True) == 1
    assert run.races == 2
    assert remote_tags(repo) == []
    assert remote_head(repo) == racer.head()
    assert "attempt 2/2" in out.getvalue()
    assert repo.git("tag", "--list") == ""


def test_without_push_it_commits_and_tags_locally_only(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "feat: alpha")
    before = remote_head(repo)
    code, out = release(repo, pulls, push=False)
    assert code == 0
    assert json.loads(out)["plugins"]["alpha"] == {"from": "1.0.0", "to": "1.1.0", "level": "minor"}
    assert repo.git("log", "-1", "--format=%s").strip() == "chore(release): alpha v1.1.0"
    assert repo.git("tag", "--list").split() == ["alpha/v1.1.0"]
    assert remote_head(repo) == before
    assert remote_tags(repo) == []


def test_without_push_uncommitted_manifest_changes_are_refused(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    (repo.path / ALPHA_JSON).write_text(repo.dump({"name": "alpha", "version": "9.9.9", "description": "x"}))
    with pytest.raises(ReleaseError, match="uncommitted"):
        release(repo, pulls, push=False)


def test_with_push_local_leftovers_are_discarded(repo, pulls):
    land(repo, pulls, "one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    repo.commit({"plugins/beta/skills/local.md": "never pushed\n"}, "feat: local only")
    repo.tag("beta/v7.0.0")
    assert release(repo, pulls)[0] == 0
    assert remote_tags(repo) == ["alpha/v1.0.1"]
    assert "local.md" not in remote_git(repo, "ls-tree", "-r", "--name-only", "main")


def test_attempts_must_be_positive(repo, pulls):
    with pytest.raises(ReleaseError, match="attempts"):
        ReleaseRun(repo.runner(), repo.path, pulls, attempts=0)
