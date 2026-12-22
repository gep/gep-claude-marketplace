"""The `tracker` key of the project config, per tracker type, read through `TicketProject.read_config`."""

import json
import re

import pytest

from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch.tracker_config import TrackerConfig
from gated_dev.launch_error import LaunchError

GITHUB_DEFAULTS = {
    "type": "github",
    "statuses": {"inProgress": "In progress", "inReview": "In review", "done": "Done"},
    "startFrom": None,
    "assign": True,
    "comments": True,
    "baseFromParent": None,
}


@pytest.fixture
def project(tmp_path):
    """A `TicketProject` over a directory with the given config."""

    def make(config):
        directory = tmp_path / ".claude" / "gated-dev-simple-workflow"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "config.json").write_text(json.dumps(config))
        return TicketProject(tmp_path)

    return make


def test_github_tracker_defaults_have_no_site(project):
    config = project({"tracker": {"type": "github"}}).read_config()
    assert config["tracker"] == GITHUB_DEFAULTS
    assert "site" not in config["tracker"]
    assert config["keyPattern"].pattern == r"^GH-\d+$"


def test_github_tracker_overrides(project):
    tracker = {
        "type": "github",
        "statuses": {"inProgress": "Doing", "inReview": None},
        "startFrom": ["Todo", "Backlog"],
        "assign": False,
        "comments": False,
        "baseFromParent": "feature/{parent}/*",
    }
    config = project({"tracker": tracker}).read_config()
    assert config["tracker"] == {**tracker, "statuses": {"inProgress": "Doing", "inReview": None, "done": "Done"}}


def test_github_default_key_pattern(project):
    config = project({"tracker": {"type": "github"}}).read_config()
    TicketProject.check_key("GH-12", config)
    for bad in ("12x", "PROJ-1", "GH-", "gh-12", "12"):
        with pytest.raises(LaunchError, match="not a valid ticket key"):
            TicketProject.check_key(bad, config)


def test_an_explicit_key_pattern_wins(project):
    config = project({"tracker": {"type": "github"}, "keyPattern": "^ISSUE-\\d+$"}).read_config()
    assert config["keyPattern"].pattern == "^ISSUE-\\d+$"


@pytest.mark.parametrize(
    ("tracker", "key"),
    [
        ({"type": "github", "nope": 1}, 'tracker has unknown key "nope"'),
        ({"type": "github", "site": "acme.example.net"}, 'tracker has unknown key "site"'),
        ({"type": "github", "site": None}, 'tracker has unknown key "site"'),
        ({"type": "github", "statuses": {"nope": "X"}}, 'tracker.statuses has unknown key "nope"'),
        ({"type": "github", "statuses": []}, "tracker.statuses must be an object"),
        ({"type": "github", "statuses": {"inProgress": None}}, "tracker.statuses.inProgress"),
        ({"type": "github", "statuses": {"done": ""}}, "tracker.statuses.done"),
        ({"type": "github", "startFrom": "Todo"}, "tracker.startFrom"),
        ({"type": "github", "assign": "yes"}, "tracker.assign"),
        ({"type": "github", "comments": 1}, "tracker.comments"),
        ({"type": "github", "baseFromParent": "feature/*"}, "tracker.baseFromParent"),
        ({"type": "linear"}, 'tracker.type "linear" is not supported (use jira or github)'),
        ({"type": ["github"]}, "tracker.type"),
        ({"nope": 1}, "tracker.type is required"),
        ("github", "tracker must be an object"),
    ],
)
def test_invalid_tracker_names_the_config_file_and_the_key(project, tracker, key):
    target = project({"tracker": tracker})
    with pytest.raises(LaunchError, match=re.escape(key)) as error:
        target.read_config()
    assert str(error.value).startswith(f"{target.config_file()[0]}: ")


def test_flow_jql_needs_a_jira_tracker(project):
    target = project({"tracker": {"type": "github"}, "flow": {"jql": "parent = {parent}"}})
    with pytest.raises(LaunchError) as error:
        target.read_config()
    assert str(error.value) == (
        f"{target.config_file()[0]}: flow.jql needs a jira tracker (with github the flow takes GH-<n>, milestone:<title> or label:<name>)"
    )


def test_a_github_flow_without_jql_is_accepted(project):
    assert project({"tracker": {"type": "github"}, "flow": {"max": 2}}).read_config()["flow"]["max"] == 2


def test_the_tables_cover_the_same_types():
    assert set(TrackerConfig.KEYS) == set(TrackerConfig.STATUSES) == set(TrackerConfig.KEY_PATTERNS) == set(TrackerConfig.LABELS)
    assert TrackerConfig.LABELS == {"jira": "Jira", "github": "GitHub"}
