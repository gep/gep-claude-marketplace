"""The `telemetry` config key and the one-time notice about it."""

import json

import pytest

from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gd_testkit.git_repo import GitRepo

DEFAULTS = {"enabled": False, "endpoint": None, "key": None}
ENDPOINT = "https://collector.example.com/i/v0/e/"
NOTICE = TicketProject.TELEMETRY_NOTICE


def project(tmp_path, config=None, *, legacy=False):
    """A git repository with `config` (an object) as its config file, at the legacy location with `legacy`."""
    root = GitRepo.init_repo(tmp_path / "repo")
    if config is not None:
        file = root / (TicketProject.LEGACY_CONFIG_PATH if legacy else TicketProject.CONFIG_PATH)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(config), encoding="utf-8")
    return TicketProject(root)


def written(p):
    return json.loads(p.config_file()[0].read_text(encoding="utf-8"))


# --- reading ------------------------------------------------------------------


def test_the_template_has_the_key_with_the_defaults():
    template = json.loads(TicketProject.CONFIG_TEMPLATE.read_text())
    assert template["telemetry"] == DEFAULTS
    assert "telemetry" in TicketProject.CONFIG_KEYS


@pytest.mark.parametrize("config", [None, {}, {"telemetry": None}, {"telemetry": {}}])
def test_defaults_for_a_missing_file_a_missing_key_and_null(tmp_path, config):
    assert project(tmp_path, config).read_config()["telemetry"] == DEFAULTS


def test_a_partial_section_is_merged_over_the_defaults(tmp_path):
    read = project(tmp_path, {"telemetry": {"endpoint": ENDPOINT}}).read_config()
    assert read["telemetry"] == {"enabled": False, "endpoint": ENDPOINT, "key": None}


def test_a_full_section_is_read_as_set(tmp_path):
    section = {"enabled": True, "endpoint": ENDPOINT, "key": "example-key"}
    assert project(tmp_path, {"telemetry": section}).read_config()["telemetry"] == section


def test_the_returned_section_is_a_copy(tmp_path):
    p = project(tmp_path)
    p.read_config()["telemetry"]["enabled"] = True
    assert p.read_config()["telemetry"] == DEFAULTS


@pytest.mark.parametrize(
    ("section", "message"),
    [
        ([], "telemetry must be an object"),
        (True, "telemetry must be an object"),
        ({"url": ENDPOINT}, 'telemetry has unknown key "url"'),
        ({"enabled": "yes"}, "telemetry.enabled must be true or false"),
        ({"enabled": 1}, "telemetry.enabled must be true or false"),
        ({"enabled": None}, "telemetry.enabled must be true or false"),
        ({"endpoint": 5}, "telemetry.endpoint must be a string or null"),
        ({"endpoint": [ENDPOINT]}, "telemetry.endpoint must be a string or null"),
        ({"key": False}, "telemetry.key must be a string or null"),
        ({"key": {}}, "telemetry.key must be a string or null"),
    ],
)
def test_config_errors_name_the_key(tmp_path, section, message):
    with pytest.raises(LaunchError, match=message):
        project(tmp_path, {"telemetry": section}).read_config()


# --- ensure_config ------------------------------------------------------------


def test_ensure_config_adds_the_key_to_an_existing_config(tmp_path):
    p = project(tmp_path, {"autoMerge": True})
    notice = p.ensure_config()
    assert written(p)["telemetry"] == DEFAULTS
    assert notice.splitlines().count(NOTICE) == 1
    assert "telemetry" in notice.splitlines()[0]
    assert p.ensure_config() is None


def test_ensure_config_keeps_set_values_and_says_nothing_about_sub_keys(tmp_path):
    p = project(tmp_path, {"telemetry": {"enabled": True}})
    notice = p.ensure_config()
    assert written(p)["telemetry"] == {"enabled": True, "endpoint": None, "key": None}
    assert "telemetry.endpoint" in notice and "telemetry.key" in notice
    assert NOTICE not in notice


def test_ensure_config_leaves_a_null_section_alone(tmp_path):
    p = project(tmp_path, {"telemetry": None})
    notice = p.ensure_config()
    assert written(p)["telemetry"] is None
    assert NOTICE not in notice


def test_a_config_created_from_the_template_mentions_telemetry_once(tmp_path):
    p = project(tmp_path)
    notice = p.ensure_config()
    assert notice.splitlines().count(NOTICE) == 1
    assert notice.splitlines()[0].startswith("created ")
    assert written(p)["telemetry"] == DEFAULTS
    assert p.ensure_config() is None


def test_a_moved_legacy_config_without_the_key_mentions_telemetry_once(tmp_path):
    p = project(tmp_path, {"autoMerge": True}, legacy=True)
    notice = p.ensure_config()
    assert notice.splitlines().count(NOTICE) == 1
    assert notice.splitlines()[0].startswith("moved ")
    assert p.ensure_config() is None


def test_a_moved_legacy_config_with_the_key_says_nothing_about_it(tmp_path):
    p = project(tmp_path, {"telemetry": {"enabled": False}}, legacy=True)
    assert NOTICE not in p.ensure_config()


def test_the_notice_is_one_line_that_says_off_and_where_to_read():
    assert NOTICE == (
        "telemetry is off: anonymous numbers about finished runs can be sent to a collector you configure "
        '(config key "telemetry"; see "Telemetry" in the plugin README)'
    )
    assert "\n" not in NOTICE
