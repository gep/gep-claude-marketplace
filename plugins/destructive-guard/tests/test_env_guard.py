"""Contract: hooks/env-guard.sh (port of env-guard.test.mjs). Opt-in: on only with GATE_ENV_GUARD=1 (true, yes, on)."""

import json
import shutil
import subprocess

import pytest

from dg_testkit import DG
from dg_testkit.entrypoints import Entrypoints
from dg_testkit.isolated_env import IsolatedEnv

ON = {"GATE_ENV_GUARD": "1"}


def status(argv, file_path, env=None, tool="Read"):
    """Exit status of the guard; it is switched on unless `env` sets GATE_ENV_GUARD itself."""
    proc = subprocess.run(
        argv,
        input=json.dumps({"tool_name": tool, "tool_input": {"file_path": file_path}}),
        capture_output=True,
        text=True,
        env=IsolatedEnv.clean(ON, env or {}),
        check=False,
    )
    return proc.returncode


@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
@pytest.mark.parametrize("path", ["/p/.env", "/p/.env.local", "/p/apps/web/.env.production"])
def test_blocks_env_files(tool, path):
    assert status(Entrypoints.env_guard(), path, tool=tool) == 2


@pytest.mark.parametrize("path", ["/p/.env.example", "/p/src/index.ts", "/p/README.md", ""])
def test_allows_example_and_ordinary_files(path):
    assert status(Entrypoints.env_guard(), path) == 0


@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
@pytest.mark.parametrize("value", ["", "0", "false", "maybe"])
def test_off_by_default_and_unless_switched_on(tool, value):
    assert status(Entrypoints.env_guard(), "/p/.env", {"GATE_ENV_GUARD": value}, tool=tool) == 0


@pytest.mark.parametrize("value", ["0", "false", " OFF "])
def test_plugin_off_turns_the_guard_off(value):
    assert status(Entrypoints.env_guard(), "/p/.env", {"DESTRUCTIVE_GATE_ENABLED": value}) == 0


@pytest.mark.parametrize("value", ["1", "maybe"])
def test_plugin_on_or_unreadable_keeps_the_guard(value):
    assert status(Entrypoints.env_guard(), "/p/.env", {"DESTRUCTIVE_GATE_ENABLED": value}) == 2


def test_registered_for_read_edit_write():
    hooks = json.loads((DG / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
    [entry] = [e for e in hooks if e["matcher"] == "Read|Edit|Write"]
    assert entry["hooks"][0]["command"] == 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/env-guard.sh"'


def test_works_without_jq(tmp_path):
    # A PATH holding only the tools the script needs, so jq cannot be found.
    for tool in ("cat", "sed", "head", "tr"):
        (tmp_path / tool).symlink_to(shutil.which(tool))
    argv = ["/bin/bash", *Entrypoints.env_guard()[1:]]
    env = {"PATH": str(tmp_path), **ON}
    assert status(argv, "/p/.env", env) == 2
    assert status(argv, "/p/.env.example", env) == 0
    assert status(argv, "/p/src/a.ts", env) == 0
