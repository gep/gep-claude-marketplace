"""SessionStart writes the default settings into the settings file of the install scope."""

import json
import stat
from pathlib import Path

import pytest

from destructive_guard.classifier.client.classifier_prompt import ClassifierPrompt
from destructive_guard.classifier.settings.backends import Backends
from destructive_guard.settings_defaults import SettingsDefaults
from dg_testkit import DG
from dg_testkit.session_runner import SessionRunner
from dg_testkit.temp_project import TempProject

ENABLED = {"enabledPlugins": {"destructive-guard@some-marketplace": True}}
DEFAULTS = SettingsDefaults({}).values()
# The isolated test env sets these for the gate tests; a session test starts from an unset configuration.
UNSET = {"GATE_CLEF_ENABLED": "", "GATE_JEV_ENABLED": "", "GATE_CLEF_URL": ""}


@pytest.fixture
def scopes(tmp_path):
    """A project and a user config dir, both empty, and a runner pointed at them."""
    project = TempProject.temp_project(tmp_path, {})
    user = tmp_path / "user-config"
    user.mkdir()
    env = {**UNSET, "CLAUDE_PROJECT_DIR": str(project), "CLAUDE_CONFIG_DIR": str(user)}
    files = {
        "local": project / ".claude" / "settings.local.json",
        "project": project / ".claude" / "settings.json",
        "user": user / "settings.json",
    }
    return SessionRunner(env, cwd=project), files


def put(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def test_the_defaults_read_back_as_the_unset_configuration():
    key = {"TYPESAFE_API_KEY": "k"}
    assert Backends.read({**DEFAULTS, **key}).__dict__ == Backends.read(key).__dict__
    assert ClassifierPrompt.prompt_from_env(DEFAULTS) == ClassifierPrompt.prompt_from_env({})


def test_every_variable_with_a_default_is_written():
    texts = [v for v, _ in ClassifierPrompt.TEXT_OVERRIDES]
    assert list(DEFAULTS) == [
        "DESTRUCTIVE_GATE_ENABLED", "GATE_CLEF_ENABLED", "GATE_JEV_ENABLED", "GATE_ENV_GUARD", "GATE_WRITE_DEFAULTS",
        "GATE_CLEF_URL", "GATE_CLEF_MODEL", "GATE_CLEF_TIMEOUT_MS",
        "GATE_JEV_URL", "GATE_JEV_MODEL", "GATE_JEV_TIMEOUT_MS", "GATE_JEV_ESCALATE_THRESHOLD", "GATE_JEV_PROMPT",
        *texts,
    ]  # fmt: skip
    assert DEFAULTS["GATE_CLEF_ENABLED"] == "0" and DEFAULTS["GATE_JEV_PROMPT"] == "destructive"
    builtin = ClassifierPrompt.builtin_prompt("destructive")
    assert DEFAULTS["GATE_JEV_INSTRUCTIONS"] == builtin["instructions"]
    assert DEFAULTS["GATE_JEV_INPUTS"] == builtin["context"]["inputs"]


def test_every_documented_variable_with_a_default_is_written():
    readme = (DG / "README.md").read_text()
    table = readme.split("| Variable | Default | Meaning |", 1)[1].split("\n\n", 1)[0]
    documented = [line.split("`")[1] for line in table.splitlines() if line.startswith("| `")]
    without_default = {"GATE_LOG", "GATE_INFRA_PYTHON", "GATE_CLEF_API_KEY", "TYPESAFE_API_KEY"}
    assert sorted(set(documented) - without_default) == sorted(DEFAULTS)


def test_the_texts_follow_the_selected_prompt():
    values = SettingsDefaults({"GATE_JEV_PROMPT": "cloud-change"}).values()
    assert values["GATE_JEV_INSTRUCTIONS"] == ClassifierPrompt.builtin_prompt("cloud-change")["instructions"]
    assert values["GATE_JEV_PROMPT"] == "destructive"  # the default; the set variable itself is never written


def test_an_unreadable_prompt_writes_no_texts():
    values = SettingsDefaults({"GATE_JEV_PROMPT": "nope"}).values()
    assert not any(v in values for v, _ in ClassifierPrompt.TEXT_OVERRIDES)
    assert "GATE_JEV_URL" in values


@pytest.mark.parametrize("scope", ["local", "project", "user"])
def test_defaults_go_to_the_install_scope(scopes, scope):
    runner, files = scopes
    put(files[scope], {"model": "x", **ENABLED})
    msg = runner.message()
    assert msg == f"destructive-guard: added the default settings {', '.join(DEFAULTS)} to {files[scope]}"
    written = load(files[scope])
    assert written["env"] == DEFAULTS
    assert written["model"] == "x" and written["enabledPlugins"] == ENABLED["enabledPlugins"]
    assert [p for s, p in files.items() if s != scope and p.exists()] == []


def test_runs_with_no_classifier_enabled_and_the_gate_stays_off(scopes):
    runner, files = scopes
    put(files["user"], ENABLED)
    runner.message()
    block = load(files["user"])["env"]
    assert block["GATE_CLEF_ENABLED"] == "0" and block["GATE_JEV_ENABLED"] == "0"


def test_the_most_specific_enabling_scope_wins(scopes):
    runner, files = scopes
    put(files["user"], ENABLED)
    put(files["project"], ENABLED)
    put(files["local"], {"enabledPlugins": {"other@m": True}})
    runner.message()
    assert "env" in load(files["project"])
    assert "env" not in load(files["user"]) and "env" not in load(files["local"])


def test_a_disabled_plugin_is_not_an_install_scope(scopes):
    runner, files = scopes
    put(files["local"], {"enabledPlugins": {"destructive-guard@m": False}})
    put(files["user"], ENABLED)
    runner.message()
    assert "env" not in load(files["local"]) and "env" in load(files["user"])


def test_variables_already_set_are_never_touched(scopes):
    runner, files = scopes
    put(files["project"], {**ENABLED, "env": {"GATE_JEV_ESCALATE_THRESHOLD": "0.3", "GATE_LOG": "", "OTHER": "y"}})
    msg = runner.message({"GATE_JEV_TIMEOUT_MS": "4000"})  # set elsewhere: user settings or the shell
    block = load(files["project"])["env"]
    assert block["GATE_JEV_ESCALATE_THRESHOLD"] == "0.3" and block["OTHER"] == "y" and block["GATE_LOG"] == ""
    assert "GATE_JEV_TIMEOUT_MS" not in block
    assert "GATE_JEV_TIMEOUT_MS" not in msg and "GATE_JEV_ESCALATE_THRESHOLD" not in msg
    assert list(block)[:3] == ["GATE_JEV_ESCALATE_THRESHOLD", "GATE_LOG", "OTHER"]  # appended, order kept


def test_a_new_variable_of_an_update_is_added(scopes):
    """A file written by an older version lacks the new variables: the next session adds only those."""
    runner, files = scopes
    older = {k: v for k, v in DEFAULTS.items() if k not in ("GATE_JEV_ENVIRONMENT", "GATE_JEV_INPUTS")}
    put(files["user"], {**ENABLED, "env": {**older, "GATE_JEV_MODEL": "jev-pinned"}})
    msg = runner.message()
    assert msg == f"destructive-guard: added the default settings GATE_JEV_ENVIRONMENT, GATE_JEV_INPUTS to {files['user']}"
    block = load(files["user"])["env"]
    assert block["GATE_JEV_MODEL"] == "jev-pinned"  # pinned values stay
    assert block["GATE_JEV_INPUTS"] == DEFAULTS["GATE_JEV_INPUTS"]


def test_second_session_is_silent(scopes):
    runner, files = scopes
    put(files["user"], ENABLED)
    assert runner.message() is not None
    before = files["user"].read_text()
    assert runner.message(load(files["user"])["env"]) is None  # Claude Code now passes them to the hook
    assert runner.message() is None  # and the file already has them
    assert files["user"].read_text() == before


def test_permissions_are_kept(scopes):
    runner, files = scopes
    put(files["user"], ENABLED)
    files["user"].chmod(0o600)
    runner.message()
    assert stat.S_IMODE(files["user"].stat().st_mode) == 0o600


@pytest.mark.parametrize("flag", ["GATE_WRITE_DEFAULTS", "DESTRUCTIVE_GATE_ENABLED"])
@pytest.mark.parametrize("value", ["0", "off"])
def test_switched_off(scopes, flag, value):
    runner, files = scopes
    put(files["user"], ENABLED)
    assert runner.message({flag: value}) is None
    assert "env" not in load(files["user"])


def test_plugin_off_starts_no_python(scopes, tmp_path):
    runner, files = scopes
    put(files["user"], ENABLED)
    marker = tmp_path / "python-started"
    fake = tmp_path / "python.sh"
    fake.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n")
    fake.chmod(0o755)
    proc = runner.run({"DESTRUCTIVE_GATE_ENABLED": "0", "GATE_INFRA_PYTHON": str(fake)})
    assert proc.returncode == 0 and proc.stdout == ""
    assert not marker.exists()


def test_bad_switch_value_is_a_notice_only(scopes):
    runner, files = scopes
    put(files["user"], ENABLED)
    assert runner.message({"GATE_WRITE_DEFAULTS": "maybe"}) == (
        'destructive-guard: GATE_WRITE_DEFAULTS must be 0 or 1, got "maybe": no default settings written'
    )
    assert "env" not in load(files["user"])


def test_no_enabling_file_writes_nothing(scopes):
    runner, files = scopes
    put(files["user"], {"enabledPlugins": {}})
    assert runner.message() is None
    assert load(files["user"]) == {"enabledPlugins": {}}


def test_an_env_that_is_not_an_object_is_a_notice(scopes):
    runner, files = scopes
    put(files["user"], {**ENABLED, "env": []})
    assert runner.message() == f"destructive-guard: cannot write the default settings to {files['user']}: its env is not an object"


def test_no_python_is_silent(scopes, tmp_path):
    runner, files = scopes
    put(files["user"], ENABLED)
    proc = runner.run({"GATE_INFRA_PYTHON": str(tmp_path / "missing-python")})
    assert proc.returncode == 0 and proc.stdout == ""
    assert "env" not in load(files["user"])
