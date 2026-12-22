"""The maintenance kinds table and the `retro` / `claudeMd` / `bootstrap` config keys."""

import json

import pytest

from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds

RETRO = {"enabled": True, "every": 10, "firstAfter": 3, "autoApply": True, "outcomeDays": 14}
CLAUDE_MD = {"enabled": True, "everyDays": 7, "delivery": "pr", "files": None}
BOOTSTRAP = {"prs": 30}


def project(tmp_path, config):
    """A project root with `config` as its config file (text or object)."""
    directory = tmp_path / ".claude" / "gated-dev-simple-workflow"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "config.json").write_text(config if isinstance(config, str) else json.dumps(config))
    return TicketProject(tmp_path)


# --- kinds --------------------------------------------------------------------


def test_the_shipped_kinds_are_retro_claude_md_and_bootstrap():
    kinds = MaintKinds()
    assert kinds.names() == ("retro", "claude-md", "bootstrap")
    assert (kinds.config_key("claude-md"), kinds.log_key("claude-md"), kinds.model_key("claude-md")) == ("claudeMd", "claudeMd", "claudeMd")
    assert (kinds.command("retro"), kinds.command("claude-md")) == ("/ticket-retro", "/claude-md-review")
    assert kinds.spec("retro")["id"] == "number"
    assert kinds.spec("claude-md")["id"] == "date"
    assert (kinds.config_key("bootstrap"), kinds.log_key("bootstrap"), kinds.model_key("bootstrap")) == ("bootstrap", "bootstrap", "bootstrap")
    assert (kinds.command("bootstrap"), kinds.spec("bootstrap")["id"], kinds.spec("bootstrap")["once"]) == ("/ticket-init", "date", True)
    assert kinds.settings("bootstrap", {}) == BOOTSTRAP
    assert "once" not in kinds.spec("retro")
    assert "once" not in kinds.spec("claude-md")


def test_an_unknown_kind_raises_and_lists_the_kinds():
    with pytest.raises(MaintError, match="unknown kind 'nope'; use retro, claude-md or bootstrap"):
        MaintKinds().spec("nope")
    with pytest.raises(MaintError):
        MaintKinds().command("nope")


def test_a_table_passed_to_the_constructor_adds_a_kind():
    demo = {"configKey": "demo", "logKey": "demo", "modelKey": "demo", "command": "/demo", "id": "number", "defaults": {"enabled": True}}
    kinds = MaintKinds({**MaintKinds.TABLE, "demo": demo})
    assert kinds.names() == ("retro", "claude-md", "bootstrap", "demo")
    assert kinds.command("demo") == "/demo"
    assert MaintKinds().names() == ("retro", "claude-md", "bootstrap")  # the shipped table is not changed


def test_settings_of_a_kind_come_from_the_config_section_over_the_defaults():
    kinds = MaintKinds()
    assert kinds.settings("retro", {}) == RETRO
    assert kinds.settings("retro", {"retro": {"every": 3}}) == {**RETRO, "every": 3}
    assert kinds.settings("claude-md", {"claudeMd": None}) == CLAUDE_MD
    settings = kinds.settings("claude-md", {})
    settings["delivery"] = "merge"
    assert MaintKinds.TABLE["claude-md"]["defaults"]["delivery"] == "pr"  # a copy


# --- config -------------------------------------------------------------------


def test_defaults_without_a_config_and_for_an_empty_one(tmp_path):
    for n, config in enumerate((None, {})):
        root = tmp_path / str(n)
        root.mkdir()
        read = project(root, config).read_config() if config is not None else TicketProject(root).read_config()
        assert read["retro"] == RETRO
        assert read["claudeMd"] == CLAUDE_MD
        assert read["bootstrap"] == BOOTSTRAP
        assert read["models"]["retro"] == "opus"
        assert read["models"]["claudeMd"] == "sonnet"
        assert read["models"]["bootstrap"] == "opus"


def test_null_sections_read_as_the_defaults(tmp_path):
    read = project(tmp_path, {"retro": None, "claudeMd": None, "bootstrap": None}).read_config()
    assert (read["retro"], read["claudeMd"], read["bootstrap"]) == (RETRO, CLAUDE_MD, BOOTSTRAP)


def test_a_partial_section_is_merged_over_the_defaults(tmp_path):
    read = project(
        tmp_path,
        {"retro": {"every": 5, "autoApply": False}, "claudeMd": {"delivery": "merge", "files": ["CLAUDE.md", "docs/a.md"]}},
    ).read_config()
    assert read["retro"] == {"enabled": True, "every": 5, "firstAfter": 3, "autoApply": False, "outcomeDays": 14}
    assert read["claudeMd"] == {"enabled": True, "everyDays": 7, "delivery": "merge", "files": ["CLAUDE.md", "docs/a.md"]}


def test_retro_outcome_days_is_merged_over_the_defaults(tmp_path):
    read = project(tmp_path, {"retro": {"outcomeDays": 3}}).read_config()
    assert read["retro"] == {**RETRO, "outcomeDays": 3}
    assert MaintKinds().settings("retro", {"retro": {"outcomeDays": 30}})["outcomeDays"] == 30


def test_models_for_the_sessions_can_be_set(tmp_path):
    read = project(tmp_path, {"models": {"retro": "sonnet", "claudeMd": "claude-opus-4-5"}}).read_config()
    assert (read["models"]["retro"], read["models"]["claudeMd"]) == ("sonnet", "claude-opus-4-5")
    assert read["models"]["devPawn"] == "haiku"  # the subagent models still allow haiku


def test_the_bootstrap_pr_count_and_model_can_be_set(tmp_path):
    read = project(tmp_path, {"bootstrap": {"prs": 5}, "models": {"bootstrap": "sonnet"}}).read_config()
    assert (read["bootstrap"], read["models"]["bootstrap"]) == ({"prs": 5}, "sonnet")


@pytest.mark.parametrize(
    ("section", "message"),
    [
        ({"retro": []}, "retro must be an object"),
        ({"claudeMd": "weekly"}, "claudeMd must be an object"),
        ({"retro": {"each": 3}}, 'retro has unknown key "each"'),
        ({"retro": {"everyDays": 3}}, 'retro has unknown key "everyDays"'),
        ({"claudeMd": {"every": 3}}, 'claudeMd has unknown key "every"'),
        ({"retro": {"enabled": "yes"}}, "retro.enabled must be true or false"),
        ({"retro": {"enabled": None}}, "retro.enabled must be true or false"),
        ({"retro": {"autoApply": 1}}, "retro.autoApply must be true or false"),
        ({"claudeMd": {"enabled": 0}}, "claudeMd.enabled must be true or false"),
        *[({"retro": {"every": bad}}, "retro.every must be a positive integer") for bad in (True, 0, -1, 1.5, "7", None)],
        *[({"retro": {"outcomeDays": bad}}, "retro.outcomeDays must be a positive integer") for bad in (True, 0, -1, 1.5, "7", None)],
        *[({"retro": {"firstAfter": bad}}, "retro.firstAfter must be a positive integer") for bad in (True, 0, -1, 1.5, "3", None)],
        *[({"claudeMd": {"everyDays": bad}}, "claudeMd.everyDays must be a positive integer") for bad in (False, 0, -3, 0.5, "7")],
        ({"claudeMd": {"delivery": "push"}}, "claudeMd.delivery must be pr or merge"),
        ({"claudeMd": {"delivery": None}}, "claudeMd.delivery must be pr or merge"),
        ({"claudeMd": {"files": "CLAUDE.md"}}, "claudeMd.files must be null or a list"),
        ({"claudeMd": {"files": [""]}}, "claudeMd.files must be null or a list"),
        ({"claudeMd": {"files": [1]}}, "claudeMd.files must be null or a list"),
        ({"claudeMd": {"files": ["/etc/passwd"]}}, "claudeMd.files must be null or a list"),
        ({"claudeMd": {"files": ["../outside.md"]}}, "claudeMd.files must be null or a list"),
        ({"claudeMd": {"files": ["a/../../b.md"]}}, "claudeMd.files must be null or a list"),
        ({"models": {"retro": "haiku"}}, "models.retro must not be haiku: it is a session model"),
        ({"models": {"claudeMd": "claude-haiku-x"}}, "models.claudeMd must not be haiku: it is a session model"),
        ({"models": {"retro": "gpt"}}, "models.retro must be opus, sonnet, haiku or a claude-... model id"),
        ({"bootstrap": []}, "bootstrap must be an object"),
        ({"bootstrap": {"enabled": True}}, 'bootstrap has unknown key "enabled"'),
        *[({"bootstrap": {"prs": bad}}, "bootstrap.prs must be a positive integer") for bad in (True, 0, -1, 1.5, "30", None)],
        ({"models": {"bootstrap": "haiku"}}, "models.bootstrap must not be haiku: it is a session model"),
    ],
)
def test_config_errors_name_the_key(tmp_path, section, message):
    with pytest.raises(LaunchError, match=message):
        project(tmp_path, section).read_config()


def test_the_template_lists_the_new_keys_with_the_defaults():
    template = json.loads(TicketProject.CONFIG_TEMPLATE.read_text())
    assert template["retro"] == RETRO
    assert template["claudeMd"] == CLAUDE_MD
    assert template["bootstrap"] == BOOTSTRAP
    assert template["models"]["retro"] == "opus"
    assert template["models"]["claudeMd"] == "sonnet"
    assert template["models"]["bootstrap"] == "opus"
    assert {"retro", "claudeMd", "bootstrap"} <= TicketProject.CONFIG_KEYS


# --- ensure_config ------------------------------------------------------------


def test_ensure_config_adds_the_missing_maintenance_keys_and_keeps_the_set_ones(tmp_path):
    p = project(tmp_path, {"retro": {"every": 5}, "models": {"plan": "sonnet"}})
    before = p.read_config()
    notice = p.ensure_config()
    for key in ("retro.enabled", "retro.firstAfter", "retro.autoApply", "retro.outcomeDays", "claudeMd", "bootstrap", "models.retro", "models.claudeMd", "models.bootstrap"):
        assert key in notice
    written = json.loads(p.config_file()[0].read_text(encoding="utf-8"))
    assert written["retro"] == {"every": 5, "enabled": True, "firstAfter": 3, "autoApply": True, "outcomeDays": 14}
    assert written["claudeMd"] == CLAUDE_MD
    assert (written["models"]["retro"], written["models"]["claudeMd"], written["models"]["plan"]) == ("opus", "sonnet", "sonnet")
    assert (written["bootstrap"], written["models"]["bootstrap"]) == (BOOTSTRAP, "opus")
    assert p.read_config() == before  # same meaning: the defaults were already in effect
    assert p.ensure_config() is None


def test_ensure_config_keeps_a_null_section(tmp_path):
    p = project(tmp_path, {"retro": None})
    p.ensure_config()
    written = json.loads(p.config_file()[0].read_text(encoding="utf-8"))
    assert written["retro"] is None
    assert written["claudeMd"] == CLAUDE_MD
    assert p.read_config()["retro"] == RETRO
