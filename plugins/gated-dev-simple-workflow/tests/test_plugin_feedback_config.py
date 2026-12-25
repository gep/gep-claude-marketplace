"""The `pluginFeedback` config key."""

import json
import re

import pytest

from gated_dev.launch.plugin_feedback_config import PluginFeedbackConfig
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gd_testkit.git_repo import GitRepo
from gd_testkit.launch_project import LaunchProject

DEFAULTS = {"enabled": False, "repo": None}


def project(tmp_path, config=None):
    """A git repository with `config` (an object) as its config file."""
    root = GitRepo.init_repo(tmp_path / "repo")
    if config is not None:
        file = root / TicketProject.CONFIG_PATH
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(config), encoding="utf-8")
    return TicketProject(root)


def test_the_template_has_the_key_with_the_defaults():
    template = json.loads(TicketProject.CONFIG_TEMPLATE.read_text())
    assert template["pluginFeedback"] == DEFAULTS == PluginFeedbackConfig.DEFAULTS
    assert list(template)[-1] == "pluginFeedback"
    assert "pluginFeedback" in TicketProject.CONFIG_KEYS


@pytest.mark.parametrize("config", [None, {}, {"pluginFeedback": None}, {"pluginFeedback": {}}])
def test_defaults_for_a_missing_file_a_missing_key_and_null(tmp_path, config):
    assert project(tmp_path, config).read_config()["pluginFeedback"] == DEFAULTS


@pytest.mark.parametrize(
    ("section", "read"),
    [
        ({"enabled": True}, {"enabled": True, "repo": None}),
        ({"repo": "acme/web"}, {"enabled": False, "repo": "acme/web"}),
    ],
    ids=["enabled", "repo"],
)
def test_a_partial_section_is_merged_over_the_defaults(tmp_path, section, read):
    assert project(tmp_path, {"pluginFeedback": section}).read_config()["pluginFeedback"] == read


@pytest.mark.parametrize("repo", [None, "acme/web", "a-1/web.git_x-2", "acme/...", "0/.web"])
def test_a_full_section_is_read_as_set(tmp_path, repo):
    section = {"enabled": True, "repo": repo}
    assert project(tmp_path, {"pluginFeedback": section}).read_config()["pluginFeedback"] == section


def test_the_returned_section_is_a_copy(tmp_path):
    p = project(tmp_path)
    p.read_config()["pluginFeedback"]["enabled"] = True
    assert p.read_config()["pluginFeedback"] == DEFAULTS


REPO_ERROR = 'pluginFeedback.repo must be null or "<owner>/<name>"'


@pytest.mark.parametrize(
    ("section", "message"),
    [
        ([], "pluginFeedback must be an object"),
        (True, "pluginFeedback must be an object"),
        ({"target": "acme/web"}, 'pluginFeedback has unknown key "target"'),
        ({"enabled": "yes"}, "pluginFeedback.enabled must be true or false"),
        ({"enabled": 1}, "pluginFeedback.enabled must be true or false"),
        ({"enabled": None}, "pluginFeedback.enabled must be true or false"),
        ({"repo": "web"}, REPO_ERROR),
        ({"repo": "acme/web/x"}, REPO_ERROR),
        ({"repo": "https://github.com/acme/web"}, REPO_ERROR),
        ({"repo": "acme/.."}, REPO_ERROR),
        ({"repo": "acme/."}, REPO_ERROR),
        ({"repo": "-acme/web"}, REPO_ERROR),
        ({"repo": "acme/web\n"}, REPO_ERROR),
        ({"repo": ""}, REPO_ERROR),
        ({"repo": 5}, REPO_ERROR),
    ],
)
def test_config_errors_name_the_key(tmp_path, section, message):
    with pytest.raises(LaunchError, match=re.escape(message)):
        project(tmp_path, {"pluginFeedback": section}).read_config()


def test_ensure_config_adds_the_key_to_an_existing_config(tmp_path):
    p = LaunchProject(tmp_path, config={"mode": "light"})
    result = p.launch("--ensure-config")
    assert result.status == 0, result.stderr
    assert re.search(r"added missing keys .*[ ]pluginFeedback(,|$)", result.stderr, re.MULTILINE), result.stderr
    written = json.loads((p.root / TicketProject.CONFIG_PATH).read_text(encoding="utf-8"))
    assert written["pluginFeedback"] == DEFAULTS
