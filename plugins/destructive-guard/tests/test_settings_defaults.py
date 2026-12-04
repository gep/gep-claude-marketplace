"""SessionStart writes the default settings into the settings file of the install scope."""

import json
import stat
from pathlib import Path

import pytest

from destructive_guard.config import GateConfig
from destructive_guard.jev.config import JevConfig
from destructive_guard.settings_defaults import SettingsDefaults
from dg_testkit.check_cli import CheckRunner
from dg_testkit.hook import HookRunner
from dg_testkit.projects import TempProject

ENABLED = {"enabledPlugins": {"destructive-guard@some-marketplace": True}}
DEFAULTS = SettingsDefaults.values()


@pytest.fixture
def scopes(tmp_path):
    """A project and a user config dir, both empty; `env` points the hook at them."""
    project = TempProject.temp_project(tmp_path, {})
    user = tmp_path / "user-config"
    user.mkdir()
    env = {
        "CLAUDE_PROJECT_DIR": str(project),
        "CLAUDE_CONFIG_DIR": str(user),
        "GATE_WRITE_DEFAULTS": "",  # unset (the test env turns it off): on by default
        "TYPESAFE_API_KEY": "k",
    }
    files = {
        "local": project / ".claude" / "settings.local.json",
        "project": project / ".claude" / "settings.json",
        "user": user / "settings.json",
    }
    return env, files


def put(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def session(env: dict, *more: dict) -> str | None:
    r = HookRunner.run_session(env, *more)
    assert r.status == 0
    return json.loads(r.stdout)["systemMessage"] if r.stdout else None


def test_the_defaults_read_back_as_the_unset_configuration():
    assert GateConfig.read(DEFAULTS) == GateConfig.read({})
    key = {"TYPESAFE_API_KEY": "k"}
    assert JevConfig.read({**DEFAULTS, **key}) == JevConfig.read(key)


def test_only_variables_with_a_default_are_written():
    assert set(DEFAULTS) == {
        "GATE_ENABLED", "GATE_ENV_GUARD", "GATE_WRITE_DEFAULTS", "GATE_JEV_URL", "GATE_JEV_MODEL",
        "GATE_JEV_TIMEOUT_MS", "GATE_JEV_ESCALATE_THRESHOLD", "GATE_JEV_PROMPT",
    }  # fmt: skip


@pytest.mark.parametrize("scope", ["local", "project", "user"])
def test_defaults_go_to_the_install_scope(scopes, scope):
    env, files = scopes
    put(files[scope], {"model": "x", **ENABLED})
    msg = session(env)
    assert msg == f"destructive-guard: added the default settings {', '.join(DEFAULTS)} to {files[scope]}"
    written = load(files[scope])
    assert written["env"] == DEFAULTS
    assert written["model"] == "x" and written["enabledPlugins"] == ENABLED["enabledPlugins"]
    assert [p for s, p in files.items() if s != scope and p.exists()] == []


def test_the_most_specific_enabling_scope_wins(scopes):
    env, files = scopes
    put(files["user"], ENABLED)
    put(files["project"], ENABLED)
    put(files["local"], {"enabledPlugins": {"other@m": True}})
    session(env)
    assert "env" in load(files["project"])
    assert "env" not in load(files["user"]) and "env" not in load(files["local"])


def test_a_disabled_plugin_is_not_an_install_scope(scopes):
    env, files = scopes
    put(files["local"], {"enabledPlugins": {"destructive-guard@m": False}})
    put(files["user"], ENABLED)
    session(env)
    assert "env" not in load(files["local"]) and "env" in load(files["user"])


def test_variables_already_set_are_never_touched(scopes):
    env, files = scopes
    put(files["project"], {**ENABLED, "env": {"GATE_JEV_ESCALATE_THRESHOLD": "0.3", "GATE_LOG": "", "OTHER": "y"}})
    msg = session(env, {"GATE_JEV_TIMEOUT_MS": "4000"})  # set elsewhere: user settings or the shell
    block = load(files["project"])["env"]
    assert block["GATE_JEV_ESCALATE_THRESHOLD"] == "0.3" and block["OTHER"] == "y" and block["GATE_LOG"] == ""
    assert "GATE_JEV_TIMEOUT_MS" not in block
    assert "GATE_JEV_TIMEOUT_MS" not in msg and "GATE_JEV_ESCALATE_THRESHOLD" not in msg
    assert list(block)[:3] == ["GATE_JEV_ESCALATE_THRESHOLD", "GATE_LOG", "OTHER"]  # appended, order kept


def test_second_session_is_silent(scopes):
    env, files = scopes
    put(files["user"], ENABLED)
    assert session(env) is not None
    before = files["user"].read_text()
    assert session(env, load(files["user"])["env"]) is None  # Claude Code now passes them to the hook
    assert session(env) is None  # and the file already has them
    assert files["user"].read_text() == before


def test_permissions_are_kept(scopes):
    env, files = scopes
    put(files["user"], ENABLED)
    files["user"].chmod(0o600)
    session(env)
    assert stat.S_IMODE(files["user"].stat().st_mode) == 0o600


@pytest.mark.parametrize("value", ["0", "off"])
def test_switched_off(scopes, value):
    env, files = scopes
    put(files["user"], ENABLED)
    assert session(env, {"GATE_WRITE_DEFAULTS": value}) is None
    assert "env" not in load(files["user"])


def test_bad_switch_value_is_a_notice_only(scopes):
    env, files = scopes
    put(files["user"], ENABLED)
    assert session(env, {"GATE_WRITE_DEFAULTS": "maybe"}) == (
        'destructive-guard: GATE_WRITE_DEFAULTS must be 0 or 1, got "maybe": no default settings written'
    )
    assert "env" not in load(files["user"])


def test_no_enabling_file_writes_nothing(scopes):
    env, files = scopes
    put(files["user"], {"enabledPlugins": {}})
    assert session(env) is None
    assert load(files["user"]) == {"enabledPlugins": {}}


def test_unreadable_files_are_skipped_and_a_bad_env_block_is_reported(scopes):
    env, files = scopes
    files["local"].parent.mkdir(parents=True)
    files["local"].write_text("{not json")
    put(files["project"], {**ENABLED, "env": ["x"]})
    assert session(env) == (
        f"destructive-guard: cannot write the default settings to {files['project']}: its env is not an object"
    )
    assert files["local"].read_text() == "{not json"


def test_joins_the_misconfiguration_warning(scopes):
    env, files = scopes
    put(files["user"], ENABLED)
    msg = session({**env, "TYPESAFE_API_KEY": ""})
    assert msg.startswith("destructive-guard: TYPESAFE_API_KEY is not set: ")
    assert msg.endswith(f"; added the default settings {', '.join(DEFAULTS)} to {files['user']}")


def test_gate_disabled_writes_nothing(scopes):
    env, files = scopes
    put(files["user"], ENABLED)
    assert session(env, {"GATE_ENABLED": "0"}) is None
    assert "env" not in load(files["user"])


def test_check_config_never_writes(scopes):
    env, files = scopes
    put(files["user"], ENABLED)
    assert CheckRunner.run_check("--config", env=env).returncode == 0
    assert "env" not in load(files["user"])
