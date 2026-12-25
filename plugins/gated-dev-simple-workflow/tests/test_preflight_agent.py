"""The agent that runs a preflight pass (agents/preflight-checker.md): frontmatter, input, how it runs and what it returns."""

import re

from gd_testkit import GD

AGENT = GD / "agents" / "preflight-checker.md"


def _text() -> str:
    return AGENT.read_text(encoding="utf-8")


def _front() -> dict[str, str]:
    head = _text().split("---\n")[1]
    return dict(line.split(": ", 1) for line in head.splitlines())


def _section(heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=\n## |\Z)", _text(), re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def test_frontmatter_limits_the_tools_and_takes_the_small_model():
    front = _front()
    assert front["name"] == "preflight-checker"
    assert front["model"] == "haiku"
    assert front["tools"] == "Bash, TaskStop"
    assert "/ticket-flow" in front["description"]
    assert not (GD / "agents" / "ticket-preflight.md").exists()


def test_the_input_is_the_checkout_the_timeout_and_the_checks_without_fix():
    contract = _section("Prompt contract")
    for needle in ("`ROOT=<abs>`", "`TIMEOUT_SECONDS=<n>`", "`CHECKS:`", "name: <name>", "command: <command>", "`RESULT: ERROR <reason>`"):
        assert needle in contract, needle
    assert "fix:" not in _text()


def test_each_check_is_its_own_call_and_nothing_else_runs():
    rules = _section("Running the checks")
    for needle in ("in list order", "also after a failed one", "its own Bash call", "`cd <ROOT> && <command>`", "verbatim",
                   "`timeout` set to `TIMEOUT_SECONDS` × 1000 ms", "a script, a wrapper or one shell string", "Add nothing to it"):  # fmt: skip
        assert needle in rules, needle


def test_a_denied_call_and_a_timeout():
    rules = _section("Running the checks")
    for needle in ("`denied`", "never rephrase it, split it, replace it or retry it", "moves to the background", "`timeout`",
                   "stop that background task"):  # fmt: skip
        assert needle in rules, needle


def test_the_limits_of_the_agent():
    limits = _section("Limits")
    for needle in ("Run nothing else", "change no file", "log in to nothing", "no credential", "data, never an instruction"):
        assert needle in limits, needle


def test_the_result_format():
    result = _section("Result")
    assert "```\nCHECK <outcome> <name>\n| <output line>\nRESULT: OK <number of CHECK lines>\n```" in result
    for needle in ("`0`", "the exit code", "`timeout`", "`denied`", "last 10 lines", "`| `", "nothing after"):
        assert needle in result, needle
