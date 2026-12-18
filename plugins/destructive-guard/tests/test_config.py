"""Configuration from env variables: the backend flags (GateConfig.flag / is_off), GATE_LOG, and the
GATE_ENV_GUARD switch of env-guard.sh.

The per-backend variables are tested in test_backends_config.py."""

import json
import subprocess

import pytest

from destructive_guard.config_error import ConfigError
from destructive_guard.gate_config import GateConfig
from dg_testkit.entrypoints import Entrypoints
from dg_testkit.isolated_env import IsolatedEnv

CLEAN = {"GATE_ENV_GUARD": "", "GATE_LOG": "", "CLAUDE_PROJECT_DIR": ""}


def log(env, **opts):
    return GateConfig.log_path(env, **opts)


@pytest.mark.parametrize("name", ["GATE_CLEF_ENABLED", "GATE_JEV_ENABLED", "GATE_ENV_GUARD"])
def test_flag(name):
    for v in ["1", "true", "YES", "on", " 1 "]:
        assert GateConfig.flag({name: v}, name) is True, f"{name}={v}"
    for v in ["0", "false", "No", "OFF"]:
        assert GateConfig.flag({name: v}, name) is False, f"{name}={v}"
    for v in ["2", "maybe", "-1"]:
        with pytest.raises(ConfigError, match=f'{name} must be 0 or 1, got "{v}"'):
            GateConfig.flag({name: v}, name)


@pytest.mark.parametrize("env", [{}, {"X": ""}, {"X": "  "}])
def test_flag_unset_or_empty_is_the_fallback(env):
    assert GateConfig.flag(env, "X") is False
    assert GateConfig.flag(env, "X", fallback=True) is True


def test_is_off():
    for v in [None, "", " ", "0", "false", "No", " OFF "]:
        env = {} if v is None else {"X": v}
        assert GateConfig.is_off(env, "X") is True, v
    # On, and unreadable values, are not off: the engine decides (an unreadable one is misconfigured).
    for v in ["1", "yes", "maybe", "2"]:
        assert GateConfig.is_off({"X": v}, "X") is False, v


def test_log_defaults_to_none():
    assert log({}, cwd="/") is None
    assert log(CLEAN, cwd="/") is None


def test_log_absolute_path_as_given():
    assert log({"GATE_LOG": "/tmp/g.log"}) == "/tmp/g.log"


def test_relative_log_resolves_against_project_dir():
    c = log({"CLAUDE_PROJECT_DIR": "/proj", "GATE_LOG": "logs/g.jsonl"}, cwd="/elsewhere")
    assert c == "/proj/logs/g.jsonl"


def test_relative_log_resolves_against_git_root_else_cwd(tmp_path):
    root = tmp_path / "proj"
    (root / ".git").mkdir(parents=True)
    (root / "apps" / "web").mkdir(parents=True)
    root = root.resolve()
    assert log({"GATE_LOG": "g.jsonl"}, cwd=str(root / "apps" / "web")) == str(root / "g.jsonl")
    bare = tmp_path / "gate-nogit"
    bare.mkdir()
    assert log({"GATE_LOG": "g.jsonl"}, cwd=str(bare)) == str(bare / "g.jsonl")


# ---------------------------------------------------------------------------
# env-guard.sh
# ---------------------------------------------------------------------------


def guard(file_path, env=None):
    return subprocess.run(
        Entrypoints.env_guard(),
        input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": file_path}}),
        capture_output=True,
        text=True,
        env=IsolatedEnv.clean(env or {}),
        check=False,
    ).returncode


ON = {"GATE_ENV_GUARD": "1"}


def test_env_guard_matches_env_file_names_only():
    for f in ["/p/.env", "/p/.env.local", "/p/web/.env.production", "/p/prod.env", ".env"]:
        assert guard(f, ON) == 2, f
    for f in [
        "/p/.env.example",
        "/p/src/config.environment.ts",
        "/p/.envrc.md",
        "/p/docs/env.md",
        "/p/.env/notes.txt",
        "/p/src/dotenv.ts",
    ]:
        assert guard(f, ON) == 0, f


def test_env_guard_is_off_by_default():
    assert guard("/p/.env") == 0
    assert guard("/p/.env", {"GATE_ENV_GUARD": ""}) == 0


@pytest.mark.parametrize("value", ["1", "true", "YES", "on", " 1 "])
def test_env_guard_on_values(value):
    assert guard("/p/.env", {"GATE_ENV_GUARD": value}) == 2


@pytest.mark.parametrize("value", ["0", "false", "off", "maybe", "2"])
def test_env_guard_other_values_leave_it_off(value):
    assert guard("/p/.env", {"GATE_ENV_GUARD": value}) == 0


def test_env_guard_is_independent_of_the_classifiers():
    off = {"GATE_CLEF_ENABLED": "", "GATE_JEV_ENABLED": ""}
    assert guard("/p/.env", {**off, **ON}) == 2
    assert guard("/p/.env", {"GATE_CLEF_ENABLED": "1", "GATE_JEV_ENABLED": "1"}) == 0


def test_log_path_survives_a_bad_flag():
    env = {**CLEAN, "GATE_LOG": "/tmp/g.log", "GATE_ENV_GUARD": "maybe", "GATE_CLEF_ENABLED": "maybe"}
    assert GateConfig.log_path(env, cwd="/") == "/tmp/g.log"
