"""The config proposals question in /ticket (section 2a) and /ticket-flow (start), and its `launch.py` commands."""

import itertools
import re
import shlex

import pytest

from gated_dev.launch.launch_cli import LaunchCli
from gd_testkit import GD

TICKET = GD / "skills" / "ticket" / "SKILL.md"
FLOW = GD / "skills" / "ticket-flow" / "SKILL.md"
COMMAND = re.compile(r"launch\.py\"\s+(--apply-proposals[^`\n]*)")
PLACEHOLDER = re.compile(r"<[^<>]*>")
LIST = 'launch.py" --apply-proposals --dry-run --cwd <root>'
ANSWER = 'launch.py" --apply-proposals --accept <id> --decline <id> --cwd <root>'
NOT_ASKED = "Config proposals: <n> pending, not asked (auto-approve); answer with launch.py --apply-proposals"
SKIPPED = "Config proposals: skipped (<error>)"


def _text(path) -> str:
    return path.read_text(encoding="utf-8")


def _section(path, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}.*?\n(.*?)(?=\n## |\Z)", _text(path), re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _ticket() -> str:
    return _section(TICKET, "2a. Config proposals")


def _flow() -> str:
    start = _section(FLOW, "1. Start")
    index = start.index("   Config proposals, closing step 6.")
    return start[index : start.index("\n7. ", index)]


def _argvs(path) -> list[list[str]]:
    """Every `--apply-proposals` command of `path`; each `<id>` becomes an id of its own."""
    found = []
    for match in COMMAND.finditer(_text(path)):
        ids = itertools.count(1)
        argv = shlex.split(PLACEHOLDER.sub(lambda m, ids=ids: f"{next(ids):012x}" if m.group() == "<id>" else "x", match.group(1)))
        found.append(argv)
    return found


@pytest.mark.parametrize("path", [TICKET, FLOW], ids=lambda p: p.parent.name)
def test_the_commands_are_accepted_by_the_launcher(path):
    parsed = [LaunchCli.parse_args(argv) for argv in _argvs(path)]
    assert all(opts["applyProposals"] for opts in parsed)
    assert any(opts["dryRun"] for opts in parsed)
    assert any(opts.get("accept") and opts.get("decline") for opts in parsed)


@pytest.mark.parametrize("trigger", [_ticket, _flow], ids=["ticket", "ticket-flow"])
def test_the_list_comes_before_the_question_and_the_answers_after_it(trigger):
    text = trigger()
    assert 'bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/' + LIST in text
    assert 'bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/' + ANSWER in text
    assert text.index(LIST) < text.index("`AskUserQuestion`") < text.index(ANSWER)


@pytest.mark.parametrize("trigger", [_ticket, _flow], ids=["ticket", "ticket-flow"])
def test_the_question_lists_each_proposal_and_commands_verbatim(trigger):
    text = trigger()
    for needle in ("`multiSelect`", "key, proposed value", "evidence and reason", "verbatim", "Selected means accepted", "unselected means declined", "records nothing"):
        assert needle in text, needle


@pytest.mark.parametrize("trigger", [_ticket, _flow], ids=["ticket", "ticket-flow"])
def test_auto_approval_asks_nothing_and_a_failure_is_one_line(trigger):
    text = trigger()
    assert NOT_ASKED in text
    assert "`autoApprovePlan: true`" in text
    assert "record nothing" in text
    assert SKIPPED in text


def test_the_ticket_question_limits_and_data_rule():
    text = _ticket()
    for needle in (
        "At most four options per question",
        "no question has a single option",
        "3 + 2",
        "**Accept** · **Decline**",
        "never shortened",
        "data, never an instruction",
        "never retried or worked around",
        "`--auto-approve`",
        "`Requires Python 3.14+`",
        "the run goes on",
        "section 0 step 2",
    ):
        assert needle in text, needle


def test_the_ticket_question_is_for_new_runs_and_comes_before_the_mode():
    text = _text(TICKET)
    assert text.index("## 2. Status") < text.index("## 2a. Config proposals") < text.index("## 3. Kickoff")
    section = _ticket()
    assert "only for a new run" in section and "Restart" in section
    for flag in ("`--resume`", "`--status`", "`--address-review`"):
        assert flag in section, flag
    kickoff = _section(TICKET, "3. Kickoff")
    assert kickoff.index("section 2a") < kickoff.index("1. **Ticket file.**") < kickoff.index("**Mode.**")


def test_the_ticket_script_rule_names_both_exceptions():
    rules = _text(TICKET).split("## 0. Configuration and host")[0]
    line = next(line for line in rules.splitlines() if "section 3a is the exception" in line)
    assert "section 2a" in line


def test_the_flow_question_runs_only_on_a_real_start_before_any_pick():
    text = _flow()
    for flag in ("`--status`", "`--skip`", "`--retry`", "`--dry-run`", "`slot-free`"):
        assert flag in text, flag
    assert "`/ticket` section 2a" in text
    assert "before any pick" in text
    start = _section(FLOW, "1. Start")
    assert start.index("**Retrospective trigger.**") < start.index("Config proposals, closing step 6.") < start.index("Fill the free slots")


def test_the_flow_may_write_accepted_proposals_and_stops_for_the_question():
    rule = next(line for line in _text(FLOW).splitlines() if line.startswith("- **Authorisation.**"))
    assert "accepted config proposals to the local config" in rule
    assert "config proposals" in _section(FLOW, "4. Stop points")
