"""Contract: hooks/gate.sh against local mocks: both backends off (silent), Jev alone (Clef off), the Clef -> Jev
chain, and the halt (no answer from any enabled backend, or a plugin fault)."""

import json
import os
import re

import pytest

from dg_testkit import DG, REPO
from dg_testkit.hook_runner import HookRunner
from dg_testkit.jev_mock import JevMock
from dg_testkit.pythons import Pythons

HERE = DG / "tests"
RISKY = JevMock.probs(0.1, 0.1, 0.6, 0.2)
SAFE = JevMock.probs(0.01, 0.97, 0.01, 0.01)
ASK_PREFIX = '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":'
OFF = {"GATE_CLEF_ENABLED": "", "GATE_JEV_ENABLED": ""}


def halt(reason: str, error: str) -> dict:
    """The halt as gate.sh prints it: deny + stop Claude, the error in stopReason and systemMessage."""
    message = (
        f"destructive-guard: cannot check this call: {error}. Claude was stopped. "
        "DESTRUCTIVE_GATE_ENABLED=0 turns the whole plugin off."
    )
    return {
        "continue": False,
        "stopReason": message,
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        },
        "systemMessage": message,
    }


@pytest.fixture
def run(jev):
    """Runs the hook against the mock; `answer` is a probabilities dict or {"kind": ..., "status": ...}."""

    def go(stdin, answer=SAFE, env=None, cwd=None):
        if "kind" in answer or "status" in answer:
            jev.answer(**answer)
        else:
            jev.answer(answer)
        # Jev alone, as in 1.x: Clef switched off.
        key = {"TYPESAFE_API_KEY": "test-key", "GATE_JEV_URL": jev.url, "GATE_JEV_PROMPT": "cloud-change", "GATE_CLEF_ENABLED": "0"}
        return HookRunner.run(stdin, key, env or {}, cwd=cwd)

    return go


def _fake_engine(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(f"#!/usr/bin/env bash\n{body}\n")
    p.chmod(0o755)
    return str(p)


def test_risky_call_asks_with_jev_reason(run):
    r = run(HookRunner.bash_input("terraform apply", HERE), RISKY)
    assert r.status == 0
    assert r.stdout == (
        ASK_PREFIX + '"jev: cloud_or_data_change p=0.60 risk=0.80"}}'
    )


def test_safe_call_gives_no_output(run):
    r = run(HookRunner.bash_input("git status", HERE), SAFE)
    assert (r.status, r.stdout) == (0, "")


def test_jev_down_halts(run):
    r = run(HookRunner.bash_input("git status", HERE), {"status": 503})
    assert r.status == 0
    assert json.loads(r.stdout) == halt("jev-unavailable: http 503", "Jev returned http 503")


def test_env_call_is_sent_redacted(run, jev):
    r = run(HookRunner.bash_input("export API_KEY=hunter2-fictional; cat .env", HERE), RISKY)
    assert HookRunner.decision(r.stdout)["permissionDecision"] == "ask"
    assert jev.hits == 1
    command = jev.bodies[0]["state"]["command"]
    assert ".env" in command and "cat .env" in command
    assert "hunter2-fictional" not in command


def test_env_call_safe_answer_gives_no_output(run, jev):
    assert run(HookRunner.bash_input("cat .env.example", HERE), SAFE).stdout == ""
    assert jev.hits == 1


def test_mcp_call_mentioning_env_is_sent_whole(run, jev):
    run(HookRunner.mcp_input("mcp__files__read", {"path": "apps/web/.env.local"}, HERE), SAFE)
    assert jev.hits == 1
    assert "apps/web/.env.local" in json.dumps(jev.bodies[0]["state"])


@pytest.mark.parametrize("command", ["rm -rf /", "git status", "cat .env"])
def test_defaults_both_off_give_no_output(command):
    r = HookRunner.run(HookRunner.bash_input(command, HERE), OFF)
    assert (r.status, r.stdout) == (0, "")


@pytest.mark.parametrize("stdin", ["not json", "", '{"tool_name": 3}'])
def test_defaults_both_off_ignore_even_bad_input(stdin):
    assert HookRunner.run(stdin, OFF).stdout == ""


def test_defaults_off_with_a_broken_interpreter_give_no_output():
    r = HookRunner.run(HookRunner.bash_input("rm -rf /", HERE), OFF, {"GATE_INFRA_PYTHON": "/nonexistent"})
    assert (r.status, r.stdout) == (0, "")


@pytest.mark.parametrize(("flag", "other"), [("GATE_CLEF_ENABLED", "GATE_JEV_ENABLED"), ("GATE_JEV_ENABLED", "GATE_CLEF_ENABLED")])
def test_one_flag_on_is_checked(jev, flag, other):
    jev.answer(RISKY)
    url = {"GATE_CLEF_ENABLED": "GATE_CLEF_URL", "GATE_JEV_ENABLED": "GATE_JEV_URL"}[flag]
    env = {flag: "1", other: "", url: jev.url, "TYPESAFE_API_KEY": "k", "GATE_JEV_PROMPT": "cloud-change"}
    r = HookRunner.run(HookRunner.bash_input("terraform apply", HERE), env)
    backend = "clef" if flag == "GATE_CLEF_ENABLED" else "jev"
    assert r.stdout == ASK_PREFIX + f'"{backend}: cloud_or_data_change p=0.60 risk=0.80"}}}}'
    assert jev.hits == 1


def test_enabled_without_a_local_clef_or_a_key_halts():
    """Both on, nothing listens at Clef's URL and Jev has no key: no answer, so the call halts."""
    r = HookRunner.run(HookRunner.bash_input("git status", HERE))
    assert json.loads(r.stdout) == halt(
        "clef-unavailable: network error; jev-unavailable: TYPESAFE_API_KEY is not set",
        "Clef could not be reached; Jev is misconfigured (TYPESAFE_API_KEY is not set)",
    )


@pytest.mark.parametrize("command", ["rm -rf /", "git status", "cat .env"])
def test_only_enabled_backend_misconfigured_halts_every_call(command):
    r = HookRunner.run(HookRunner.bash_input(command, HERE), {"GATE_CLEF_ENABLED": "0"})
    assert json.loads(r.stdout) == halt(
        "jev-unavailable: TYPESAFE_API_KEY is not set", "Jev is misconfigured (TYPESAFE_API_KEY is not set)"
    )


def test_misconfigured_backends_are_not_contacted(jev):
    r = HookRunner.run(
        HookRunner.mcp_input("mcp__db__execute_sql", {"query": "select 1"}, HERE),
        {"GATE_CLEF_URL": "http://example.com/v1", "GATE_JEV_ESCALATE_THRESHOLD": "2", "TYPESAFE_API_KEY": "k", "GATE_JEV_URL": jev.url},
    )
    out = json.loads(r.stdout)
    assert out["continue"] is False
    assert out["hookSpecificOutput"]["permissionDecisionReason"] == (
        "clef-unavailable: GATE_CLEF_URL must use https; "
        "jev-unavailable: GATE_JEV_ESCALATE_THRESHOLD must be a number from 0 to 1"
    )
    assert jev.hits == 0


def test_unreadable_flag_alone_halts():
    r = HookRunner.run(HookRunner.bash_input("ls", HERE), {"TYPESAFE_API_KEY": "k", "GATE_CLEF_ENABLED": "maybe", "GATE_JEV_ENABLED": ""})
    assert json.loads(r.stdout) == halt(
        'clef-unavailable: GATE_CLEF_ENABLED must be 0 or 1, got "maybe"',
        'Clef is misconfigured (GATE_CLEF_ENABLED must be 0 or 1, got "maybe")',
    )


def test_misconfigured_setting_ignores_calls_that_need_no_decision():
    r = HookRunner.run('{"tool_name":"Read","tool_input":{"file_path":"/x"}}', {"GATE_CLEF_ENABLED": "0"})
    assert (r.status, r.stdout) == (0, "")


@pytest.fixture
def chain(jev, clef):
    """Both backends on, each at its mock; `clef_answer` / `jev_answer` are mock kwargs."""

    def go(stdin, clef_answer, jev_answer, env=None):
        clef.answer(**clef_answer)
        jev.answer(**jev_answer)
        base = {
            "GATE_CLEF_URL": clef.url,
            "TYPESAFE_API_KEY": "test-key",
            "GATE_JEV_URL": jev.url,
            "GATE_JEV_PROMPT": "cloud-change",
        }
        return HookRunner.run(stdin, base, env or {})

    return go


def test_clef_answers_and_jev_is_not_asked(chain, jev, clef):
    r = chain(HookRunner.bash_input("terraform apply", HERE), {"probs": RISKY}, {"probs": SAFE})
    assert r.stdout == ASK_PREFIX + '"clef: cloud_or_data_change p=0.60 risk=0.80"}}'
    assert (clef.hits, jev.hits) == (1, 0)
    assert clef.bodies[0]["model"] == "clef"
    assert "authorization" not in clef.headers[0]  # no GATE_CLEF_API_KEY: no Authorization header


def test_clef_safe_answer_decides(chain, jev, clef):
    r = chain(HookRunner.bash_input("git status", HERE), {"probs": SAFE}, {"probs": RISKY})
    assert (r.status, r.stdout) == (0, "")
    assert (clef.hits, jev.hits) == (1, 0)


def test_clef_down_falls_back_to_jev(chain, jev, clef):
    r = chain(HookRunner.bash_input("terraform apply", HERE), {"status": 500}, {"probs": RISKY})
    assert r.stdout == ASK_PREFIX + '"jev: cloud_or_data_change p=0.60 risk=0.80"}}'  # an answer: no warning
    assert (clef.hits, jev.hits) == (1, 1)
    assert clef.bodies[0] == {**jev.bodies[0], "model": "clef"}  # the same redacted request


def test_both_down_halt_naming_each_backend(chain):
    r = chain(HookRunner.bash_input("git status", HERE), {"status": 503}, {"kind": "hang"}, {"GATE_JEV_TIMEOUT_MS": "200"})
    assert json.loads(r.stdout) == halt(
        "clef-unavailable: http 503; jev-unavailable: timeout after 200 ms",
        "Clef returned http 503; Jev did not answer in time (200 ms)",
    )


@pytest.mark.parametrize(
    ("clef_answer", "jev_answer", "reason"),
    [
        ({"kind": "malformed"}, {"status": 500}, "clef-unavailable: malformed answer; jev-unavailable: http 500"),
        ({"status": 429}, {"kind": "malformed"}, "clef-unavailable: http 429; jev-unavailable: malformed answer"),
    ],
)
def test_all_enabled_down_halt(chain, clef_answer, jev_answer, reason):
    r = chain(HookRunner.bash_input("ls", HERE), clef_answer, jev_answer)
    out = json.loads(r.stdout)
    assert out["continue"] is False
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert out["hookSpecificOutput"]["permissionDecisionReason"] == reason


def test_unreachable_clef_then_jev_down(chain):
    r = chain(HookRunner.bash_input("ls", HERE), {"probs": SAFE}, {"status": 503}, {"GATE_CLEF_URL": "http://127.0.0.1:1/v1"})
    assert json.loads(r.stdout) == halt(
        "clef-unavailable: network error; jev-unavailable: http 503", "Clef could not be reached; Jev returned http 503"
    )


@pytest.mark.parametrize("bad", [{"GATE_CLEF_URL": "http://example.com"}, {"GATE_CLEF_ENABLED": "maybe"}, {"GATE_CLEF_TIMEOUT_MS": "0"}])
def test_misconfigured_clef_falls_back_to_jev(chain, clef, jev, bad):
    r = chain(HookRunner.bash_input("terraform apply", HERE), {"probs": SAFE}, {"probs": RISKY}, bad)
    assert r.stdout == ASK_PREFIX + '"jev: cloud_or_data_change p=0.60 risk=0.80"}}'
    assert (clef.hits, jev.hits) == (0, 1)


def test_misconfigured_clef_then_jev_down_halts_naming_both(chain, clef, jev):
    r = chain(HookRunner.bash_input("ls", HERE), {"probs": SAFE}, {"status": 502}, {"GATE_CLEF_URL": "http://example.com"})
    assert json.loads(r.stdout) == halt(
        "clef-unavailable: GATE_CLEF_URL must use https; jev-unavailable: http 502",
        "Clef is misconfigured (GATE_CLEF_URL must use https); Jev returned http 502",
    )
    assert (clef.hits, jev.hits) == (0, 1)


def test_clef_down_then_jev_without_key_halts(chain, clef, jev):
    r = chain(HookRunner.bash_input("ls", HERE), {"status": 500}, {"probs": SAFE}, {"TYPESAFE_API_KEY": ""})
    assert json.loads(r.stdout) == halt(
        "clef-unavailable: http 500; jev-unavailable: TYPESAFE_API_KEY is not set",
        "Clef returned http 500; Jev is misconfigured (TYPESAFE_API_KEY is not set)",
    )
    assert (clef.hits, jev.hits) == (1, 0)


def test_env_call_is_sent_to_clef_redacted(chain, clef, jev):
    r = chain(HookRunner.bash_input("TOKEN=s3cr3t-fictional cat .env", HERE), {"probs": RISKY}, {"probs": SAFE})
    assert HookRunner.decision(r.stdout)["permissionDecisionReason"].startswith("clef: ")
    assert (clef.hits, jev.hits) == (1, 0)
    assert "cat .env" in clef.bodies[0]["state"]["command"]
    assert "s3cr3t-fictional" not in clef.bodies[0]["state"]["command"]


BAD_INPUT = halt("plugin-fault: bad hook input", "bad hook input")


@pytest.mark.parametrize("stdin", ["not json", "", "null", '"x"', '{"tool_input": {}}', '{"tool_name": 3}'])
def test_unreadable_input_halts_even_without_a_key(stdin):
    assert json.loads(HookRunner.run(stdin).stdout) == BAD_INPUT


def test_unreadable_input_halts_with_one_backend_on():
    assert json.loads(HookRunner.run("not json", {"GATE_JEV_ENABLED": ""}).stdout) == BAD_INPUT


@pytest.mark.parametrize("stdin", ['{"tool_name":"Read","tool_input":{"file_path":"/x"}}', '{"tool_name":"Bash","tool_input":{}}'])
def test_calls_that_need_no_decision_give_no_output(run, jev, stdin):
    assert run(stdin, RISKY).stdout == ""
    assert jev.hits == 0


def test_interpreter_unavailable_halts():
    r = HookRunner.run(HookRunner.bash_input("git status", HERE), {"GATE_INFRA_PYTHON": "/nonexistent"})
    no_python = "no Python >= 3.14 found (set GATE_INFRA_PYTHON)"
    assert json.loads(r.stdout) == halt(f"plugin-fault: {no_python}", no_python)


def test_engine_partial_json_then_nonzero_halts(tmp_path):
    fake = _fake_engine(tmp_path, "partial.sh", """printf '{"hookSpecificOutput":{"permi'; exit 4""")
    r = HookRunner.run(HookRunner.bash_input("git status", HERE), {"GATE_INFRA_PYTHON": fake})
    assert json.loads(r.stdout) == halt("plugin-fault: internal error (engine exit 4)", "internal error (engine exit 4)")


def test_engine_crash_halts_with_internal_error(tmp_path, jev):
    # The engine catches its own exceptions: an internal error halts with the exception type.
    fake = _fake_engine(
        tmp_path,
        "crash.sh",
        f'exec {json.dumps(Pythons.require_new_python(os.environ))} -I -c '
        '"import sys; sys.path.insert(0, sys.argv[1]); '
        "from destructive_guard.gate_hook import GateHook; "
        "GateHook.decide = classmethod(lambda cls, *a: 1 / 0); "
        'sys.exit(GateHook.main())" '
        f"{json.dumps(str(DG / 'lib'))}",
    )
    r = HookRunner.run(HookRunner.bash_input("git status", HERE), {"GATE_INFRA_PYTHON": fake})
    assert json.loads(r.stdout) == halt(
        "plugin-fault: internal error (ZeroDivisionError)", "internal error (ZeroDivisionError)"
    )


def test_engine_exit_0_without_output_is_no_decision(tmp_path):
    fake = _fake_engine(tmp_path, "noop.sh", "exit 0")
    assert HookRunner.run(HookRunner.bash_input("git status", HERE), {"GATE_INFRA_PYTHON": fake}).stdout == ""


def test_hook_registered_for_bash_and_mcp_only():
    hooks = json.loads((DG / "hooks" / "hooks.json").read_text())["hooks"]
    entries = [e for e in hooks["PreToolUse"] if e["matcher"] == "Bash|mcp__.*"]
    assert len(entries) == 1
    assert re.search(r"\$\{CLAUDE_PLUGIN_ROOT\}/hooks/gate\.sh", entries[0]["hooks"][0]["command"])
    assert not any(
        e["matcher"] != "Bash|mcp__.*" and any(re.search(r"gate\.sh", h["command"]) for h in e["hooks"])
        for e in hooks["PreToolUse"]
    )


def test_registered_hooks():
    # 3.0 dropped the SessionStart and UserPromptSubmit hooks; 3.0.3 brought SessionStart back, only to
    # write the default settings (session-start.sh). It never decides a call.
    hooks = json.loads((DG / "hooks" / "hooks.json").read_text())["hooks"]
    assert sorted(hooks) == ["PreToolUse", "SessionStart"]
    assert sorted(e["matcher"] for e in hooks["PreToolUse"]) == ["Bash|mcp__.*", "Read|Edit|Write"]
    commands = [h["command"] for e in hooks["SessionStart"] for h in e["hooks"]]
    assert commands == ['bash "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"']


def _raw_bash(command: bytes, cwd) -> bytes:
    head = json.dumps({"tool_name": "Bash", "tool_input": {"command": "@@"}, "cwd": str(cwd)}).encode()
    return head.replace(b"@@", command)


def test_non_utf8_stdin_is_decided_normally(run, jev, tmp_path):
    r = run(_raw_bash(b"rm -rf \xff", tmp_path), RISKY)
    assert json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] == "ask"
    assert jev.bodies[0]["state"]["command"] == "rm -rf �"
    assert run(_raw_bash(b"ls \xff", tmp_path), SAFE).stdout == ""


def test_hook_does_not_depend_on_the_working_directory(run):
    assert run(HookRunner.bash_input("terraform apply", REPO), RISKY, cwd=HERE).stdout.startswith(ASK_PREFIX)
