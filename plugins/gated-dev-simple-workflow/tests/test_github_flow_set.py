"""Name of a GitHub flow (`GithubFlowSet`), its state file, and the repository of `origin` (`OriginRepo`)."""

import re
from datetime import UTC, datetime

import pytest

from gated_dev.completed_run import CompletedRun
from gated_dev.flow.flow_state import FlowState
from gated_dev.flow.github_flow_set import GithubFlowSet
from gated_dev.launch_error import LaunchError
from gated_dev.origin_repo import OriginRepo

CLOCK = datetime(2026, 12, 22, 9, 0, 0, tzinfo=UTC)


def flow_state(tmp_path, flow_set):
    return FlowState(directory=tmp_path, parent=flow_set.name, file_stem=flow_set.file_stem, now=lambda: CLOCK, is_alive=lambda pid: True)


def origin(url, ssh_config=None):
    """The repository of an `origin` with `url`; `ssh_config` is the output of `ssh -G`, None when ssh fails."""
    calls = []

    def run(file, argv):
        calls.append([file, *argv])
        if file == "ssh":
            if ssh_config is None:
                raise LaunchError("ssh failed")
            return CompletedRun(ssh_config, "")
        return CompletedRun(f"{url}\n", "")

    return OriginRepo("/repo", run), calls


def test_a_parent_issue():
    flow_set = GithubFlowSet("GH-12")
    assert (flow_set.kind, flow_set.value, flow_set.name, flow_set.file_stem) == ("parent", 12, "GH-12", "GH-12")


@pytest.mark.parametrize(
    ("text", "kind", "value", "name", "stem"),
    [
        ("milestone:Version 2.0", "milestone", "Version 2.0", "milestone:version 2.0", "milestone-version-2-0"),
        ("label: Good First Issue ", "label", "Good First Issue", "label:good first issue", "label-good-first-issue"),
        ("LABEL:type:bug", "label", "type:bug", "label:type:bug", "label-type-bug"),
        ("Milestone:a, b", "milestone", "a, b", "milestone:a, b", "milestone-a-b"),
    ],
)
def test_a_milestone_and_a_label(text, kind, value, name, stem):
    flow_set = GithubFlowSet(text)
    assert (flow_set.kind, flow_set.value, flow_set.name) == (kind, value, name)
    assert re.fullmatch(re.escape(stem) + r"-[0-9a-f]{8}", flow_set.file_stem)


def test_case_does_not_make_another_flow():
    upper, lower = GithubFlowSet("Label:Bug"), GithubFlowSet("label:bug")
    assert (upper.name, upper.file_stem) == (lower.name, lower.file_stem)


def test_names_with_the_same_slug_get_different_files():
    stems = {GithubFlowSet(t).file_stem for t in ("label:a b", "label:a-b", "label:a/b", "milestone:a b")}
    assert len(stems) == 4


@pytest.mark.parametrize("text", ["label:../../etc/passwd", "label:a/b c", "milestone:..", "label:\u00fc\u00f1\u00ee", "label:" + "x" * 300])
def test_the_state_file_stays_in_the_flow_directory(tmp_path, text):
    flow_set = GithubFlowSet(text)
    assert re.fullmatch(r"(label|milestone)-([a-z0-9-]{1,40}-)?[0-9a-f]{8}", flow_set.file_stem)
    state = flow_state(tmp_path, flow_set)
    assert state.path.resolve().parent == tmp_path.resolve()
    assert state.lock_path.resolve().parent == tmp_path.resolve()


@pytest.mark.parametrize(
    "text",
    ["all", "12", "#12", "", "GH-", "GH-0", "GH-012", "GH-1x", "gh-12", "GH-12\n", "PROJ-1", "label:", "label:  ", "milestone:", "label:a\nb", "label:a\x00",
     "milestone:\x7f", "label:a,b", "label:\udcff", "bug", "sprint:1"],
)  # fmt: skip
def test_anything_else_is_refused_with_the_three_forms(text):
    with pytest.raises(LaunchError) as error:
        GithubFlowSet(text)
    for form in ("GH-<n>", "milestone:<title>", "label:<name>"):
        assert form in str(error.value)


def test_the_flow_state_uses_the_stem_and_keeps_the_name(tmp_path):
    flow_set = GithubFlowSet("label:Good first issue")
    state = flow_state(tmp_path, flow_set)
    with state.transaction():
        state.skip("GH-1", "later")
        state.save()
    assert [p.name for p in tmp_path.iterdir()] == [f"{flow_set.file_stem}.json"]
    again = flow_state(tmp_path, GithubFlowSet("label:good FIRST issue"))
    assert again.load()
    assert again.to_dict()["parent"] == "label:good first issue"
    assert again.tickets["GH-1"]["status"] == "skipped"


def test_a_flow_state_without_a_stem_is_named_after_its_parent(tmp_path):
    state = FlowState(directory=tmp_path, parent="PROJ-1", now=lambda: CLOCK)
    assert (state.path.name, state.lock_path.name) == ("PROJ-1.json", "PROJ-1.lock")


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/acme/web.app",
        "https://github.com/acme/web.app.git",
        "https://github.com/acme/web.app/",
        "https://user:secret@github.com/acme/web.app.git",
        "git@github.com:acme/web.app.git",
        "github-work:acme/web.app.git",
        "ssh://git@github.com/acme/web.app.git",
        "ssh://git@ssh.github.com:443/acme/web.app.git",
        "git://github.com/acme/web.app.git",
    ],
)
def test_the_repository_of_origin(url):
    repo, calls = origin(url)
    assert repo.slug() == "acme/web.app"
    assert calls == [["git", "-C", "/repo", "remote", "get-url", "origin"]]


@pytest.mark.parametrize("url", ["", "/srv/git/acme/web.git", "file:///srv/git/acme/web.git", "../web.git", "https://github.com/web", "git@github.com:web.git",
                                 "https://github.com/acme/..", "https://github.com/acme/a b", "https://github.com/acme/web?x=1"])  # fmt: skip
def test_an_origin_without_owner_and_repository_is_refused(url):
    with pytest.raises(LaunchError, match="origin"):
        origin(url)[0].slug()


@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("https://github.com/acme/web", "github.com"),
        ("https://GitHub.com/acme/web", "github.com"),
        ("https://www.github.com/acme/web", "github.com"),
        ("https://user:p@ss@github.com/acme/web", "github.com"),
        ("git@github.com:acme/web.git", "github.com"),
        ("ssh://git@ssh.github.com:443/acme/web.git", "github.com"),
        ("https://github.example.com/acme/web", "github.example.com"),
        ("https://user:secret@github.example.com:8443/acme/web", "github.example.com"),
        ("https://git.example.com/group/acme/web", "git.example.com"),
        ("https://github.com.example.com/acme/web", "github.com.example.com"),
        ("https://git.example.com/github.com/web", "git.example.com"),
    ],
)
def test_the_host_of_origin(url, host):
    repo, calls = origin(url)
    assert (repo.host(), repo.slug().split("/")[1]) == (host, "web")
    assert calls == [["git", "-C", "/repo", "remote", "get-url", "origin"]]


@pytest.mark.parametrize("url", ["git@Work:acme/web.git", "Work:acme/web.git", "ssh://git@Work/acme/web.git", "ssh://git@Work:22/acme/web.git"])
@pytest.mark.parametrize(
    ("ssh_config", "host"),
    [
        ("host Work\nuser git\nhostname github.com\nport 22\n", "github.com"),
        ("hostname ssh.github.com\nport 443\n", "github.com"),
        ("hostname GitHub.Example.com\n", "github.example.com"),
        ("user git\n", "work"),
        (None, "work"),
    ],
)
def test_an_ssh_host_alias_is_resolved(url, ssh_config, host):
    repo, calls = origin(url, ssh_config)
    assert repo.host() == host
    assert calls[1:] == [["ssh", "-G", "Work"]]


@pytest.mark.parametrize("url", ["-oProxyCommand=x:acme/web", "git@-oProxyCommand:acme/web", "ssh://-oProxyCommand=x/acme/web"])
def test_a_host_that_looks_like_an_option_is_refused(url):
    repo, calls = origin(url)
    with pytest.raises(LaunchError, match="origin"):
        repo.host()
    assert len(calls) == 1


def test_the_error_does_not_print_credentials():
    with pytest.raises(LaunchError) as error:
        origin("https://user:secret@example.com/web")[0].slug()
    assert "secret" not in str(error.value)


def test_a_repository_without_origin_is_refused():
    def run(file, argv):
        raise LaunchError("git failed: error: No such remote 'origin'")

    with pytest.raises(LaunchError, match="No such remote"):
        OriginRepo("/repo", run).slug()
