"""GitHubPulls against a fake gh."""

import pytest

from marketplace_release.git_hub_pulls import GitHubPulls
from marketplace_release.pull_request import PullRequest
from marketplace_release.release_error import ReleaseError
from rl_testkit.fake_gh import FakeGh

SHA = "a" * 40


def entry(number, title, labels=(), merged_at="2026-01-01T00:00:00Z"):
    return {
        "number": number,
        "title": title,
        "labels": [{"name": name} for name in labels],
        "merged_at": merged_at,
    }


@pytest.fixture
def fake(tmp_path):
    return FakeGh(tmp_path / "fake")


def test_the_exact_command_is_run(fake):
    GitHubPulls("acme/demo", gh=str(fake.path)).for_commit(SHA)
    assert fake.calls() == [
        ["api", "-H", "Accept: application/vnd.github+json", f"repos/acme/demo/commits/{SHA}/pulls"]
    ]


def test_merged_pull_requests_come_back_with_their_labels(fake):
    fake.pulls(SHA, [entry(7, "feat: x", ["release:minor", "docs"]), entry(8, "fix: y")])
    pulls = GitHubPulls("acme/demo", gh=str(fake.path)).for_commit(SHA)
    assert pulls == [
        PullRequest(7, "feat: x", ("release:minor", "docs")),
        PullRequest(8, "fix: y", ()),
    ]


def test_pull_requests_that_were_not_merged_are_dropped(fake):
    fake.pulls(SHA, [entry(7, "feat: x", merged_at=None), entry(8, "fix: y")])
    pulls = GitHubPulls("acme/demo", gh=str(fake.path)).for_commit(SHA)
    assert [p.number for p in pulls] == [8]


def test_a_commit_without_pull_requests_gives_an_empty_list(fake):
    fake.pulls(SHA, [])
    assert GitHubPulls("acme/demo", gh=str(fake.path)).for_commit(SHA) == []


def test_an_error_exit_raises(fake):
    fake.fail(SHA, "HTTP 502")
    with pytest.raises(ReleaseError, match="HTTP 502"):
        GitHubPulls("acme/demo", gh=str(fake.path)).for_commit(SHA)


@pytest.mark.parametrize("text", ["not json", '{"message": "x"}', '[{"merged_at": "2026-01-01"}]'])
def test_unreadable_output_raises(fake, text):
    fake.raw(SHA, text)
    with pytest.raises(ReleaseError, match="unreadable"):
        GitHubPulls("acme/demo", gh=str(fake.path)).for_commit(SHA)


def test_a_missing_gh_raises(tmp_path):
    with pytest.raises(ReleaseError, match="cannot run"):
        GitHubPulls("acme/demo", gh=str(tmp_path / "no-such-gh")).for_commit(SHA)
