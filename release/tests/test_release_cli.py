"""The release CLI, run as `python -I release/release.py` in temporary repositories with a fake gh."""

import json
import os
import subprocess
import sys

import pytest

from rl_testkit import RELEASE
from rl_testkit.fake_gh import FakeGh
from rl_testkit.release_repo import ReleaseRepo

ALPHA_JSON = "plugins/alpha/.claude-plugin/plugin.json"
LABELS = ("release:major", "release:minor", "release:patch", "release:none")


@pytest.fixture
def repo(tmp_path):
    return ReleaseRepo(tmp_path / "work")


@pytest.fixture
def fake(tmp_path):
    return FakeGh(tmp_path / "fakebin")


def cli(repo, fake, *args, cwd=None):
    """Run the entry script; the fake gh comes first on PATH, so `gh` never reaches GitHub."""
    env = {**os.environ, **repo.env, "PATH": f"{fake.path.parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    env["GIT_CEILING_DIRECTORIES"] = str(repo.path.parent)
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    return subprocess.run(
        [sys.executable, "-I", str(RELEASE / "release.py"), *args],
        cwd=cwd or repo.path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def entry(number, title, labels=()):
    return {
        "number": number,
        "title": title,
        "labels": [{"name": name} for name in labels],
        "merged_at": "2026-01-01T00:00:00Z",
    }


def test_plan_prints_the_plan_from_the_commit_subjects_and_writes_nothing(repo, fake):
    repo.merge_branch("one", {"plugins/alpha/skills/x.md": "x\n"}, "feat: alpha")
    proc = cli(repo, fake, "plan")
    assert proc.returncode == 0, proc.stderr
    plan = json.loads(proc.stdout)
    assert plan["plugins"] == {"alpha": {"from": "1.0.0", "to": "1.1.0", "level": "minor"}}
    assert plan["metadata"] == {"from": "1.0.0", "to": "1.1.0"}
    assert plan["tags"] == ["alpha/v1.1.0"]
    assert fake.calls() == []
    assert repo.git("status", "--short") == ""
    assert repo.git("tag", "--list") == ""


def test_plan_runs_from_a_subdirectory(repo, fake):
    repo.merge_branch("one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    proc = cli(repo, fake, "plan", cwd=repo.path / "plugins")
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["tags"] == ["alpha/v1.0.1"]


def test_plan_with_repo_asks_github_for_the_pull_requests(repo, fake):
    sha = repo.merge_branch("one", {"plugins/alpha/skills/x.md": "x\n"}, "Merge pull request #1")
    fake.pulls(sha, [entry(1, "fix: alpha", ["release:major"])])
    proc = cli(repo, fake, "plan", "--repo", "acme/demo")
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["plugins"]["alpha"]["to"] == "2.0.0"
    assert ["api", "-H", "Accept: application/vnd.github+json", f"repos/acme/demo/commits/{sha}/pulls"] in fake.calls()


def test_plan_with_nothing_to_release(repo, fake):
    proc = cli(repo, fake, "plan")
    assert proc.returncode == 0, proc.stderr
    plan = json.loads(proc.stdout)
    assert plan["plugins"] == {}
    assert plan["metadata"] is None


def test_guard_passes_without_version_changes(repo, fake):
    repo.git("checkout", "-q", "-b", "feature")
    repo.commit({"plugins/alpha/README.md": "# changed\n"}, "docs: alpha")
    proc = cli(repo, fake, "guard", "--base", "main", "--head", "HEAD", "--actor", "octocat")
    assert proc.returncode == 0, proc.stderr
    assert "no version changes" in proc.stdout


def test_guard_fails_on_a_version_change_and_names_the_labels(repo, fake):
    repo.git("checkout", "-q", "-b", "feature")
    repo.set_version("alpha", "1.0.1")
    proc = cli(repo, fake, "guard", "--base", "main", "--head", "HEAD", "--actor", "octocat")
    assert proc.returncode == 1
    assert ALPHA_JSON in proc.stderr
    for label in LABELS:
        assert label in proc.stderr
    assert proc.stdout == ""


def test_guard_lets_the_release_bot_pass(repo, fake):
    repo.git("checkout", "-q", "-b", "feature")
    repo.set_version("alpha", "1.0.1")
    proc = cli(repo, fake, "guard", "--base", "main", "--head", "HEAD", "--actor", "github-actions[bot]")
    assert proc.returncode == 0, proc.stderr


def test_run_without_push_commits_and_tags_locally(repo, fake):
    sha = repo.merge_branch("one", {"plugins/alpha/skills/x.md": "x\n"}, "Merge pull request #1")
    fake.pulls(sha, [entry(1, "feat: alpha")])
    proc = cli(repo, fake, "run", "--repo", "acme/demo", "--check", "true")
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["plugins"]["alpha"]["to"] == "1.1.0"
    assert repo.git("log", "-1", "--format=%s").strip() == "chore(release): alpha v1.1.0"
    assert repo.git("tag", "--list").split() == ["alpha/v1.1.0"]
    assert repo.git("status", "--short") == ""


def test_run_with_push_releases_to_the_remote(repo, fake):
    remote = repo.bare_remote()
    sha = repo.merge_branch("one", {"plugins/beta/skills/x.md": "x\n"}, "Merge pull request #2")
    repo.git("push", "-q", "origin", "main")
    fake.pulls(sha, [entry(2, "fix: beta")])
    proc = cli(repo, fake, "run", "--repo", "acme/demo", "--branch", "main", "--remote", "origin",
               "--attempts", "2", "--push")
    assert proc.returncode == 0, proc.stderr
    assert "released beta v1.0.1" in proc.stdout
    assert repo.git("-C", str(remote), "tag", "--list").split() == ["beta/v1.0.1"]


def test_run_with_a_failing_check_exits_1(repo, fake):
    repo.merge_branch("one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    head = repo.head()
    proc = cli(repo, fake, "run", "--repo", "acme/demo", "--check", "false")
    assert proc.returncode == 1
    assert repo.head() == head


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["bogus"],
        ["plan", "--bogus"],
        ["run"],
        ["run", "--repo", "acme/demo", "--attempts", "many"],
        ["guard", "--base", "main"],
    ],
)
def test_usage_errors_exit_2(repo, fake, args):
    proc = cli(repo, fake, *args)
    assert proc.returncode == 2
    assert "usage:" in proc.stderr


def test_a_release_error_exits_1_with_the_release_prefix(repo, fake):
    proc = cli(repo, fake, "guard", "--base", "no-such-rev", "--head", "HEAD", "--actor", "octocat")
    assert proc.returncode == 1
    assert proc.stderr.startswith("release: ")
    assert "Traceback" not in proc.stderr


def test_a_failing_gh_exits_1_with_the_release_prefix(repo, fake):
    sha = repo.merge_branch("one", {"plugins/alpha/skills/x.md": "x\n"}, "fix: alpha")
    fake.fail(sha, "HTTP 502")
    proc = cli(repo, fake, "plan", "--repo", "acme/demo")
    assert proc.returncode == 1
    assert proc.stderr.startswith("release: ")
    assert "HTTP 502" in proc.stderr


def test_outside_a_git_repository_exits_1(repo, fake, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    proc = cli(repo, fake, "plan", cwd=outside)
    assert proc.returncode == 1
    assert proc.stderr.startswith("release: ")
