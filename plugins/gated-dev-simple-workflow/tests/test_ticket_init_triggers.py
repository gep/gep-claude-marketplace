"""The `/ticket-init` hint in /ticket (section 3b) and /ticket-flow (section 1 step 5), and `retro.firstAfter` in the skills.

The commands are parsed by the real command line parsers in `test_retro_skill.py` (`DOCS` lists both files); here the
placement, the two conditions and the "never a stop" rule are checked.
"""

import re

import pytest

from gd_testkit import GD
from test_retro_skill import invocations

TICKET = GD / "skills" / "ticket" / "SKILL.md"
FLOW = GD / "skills" / "ticket-flow" / "SKILL.md"
RETRO = GD / "skills" / "ticket-retro" / "SKILL.md"
LINE = "`No project guidance yet: run /ticket-init`"
RUN = 'bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" '


def _section(path, heading: str) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(heading)}.*?\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _step(section: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", section, re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(1)


def _ticket_hint() -> str:
    return _section(TICKET, "3b. First-use guidance hint")


def _flow_hint() -> str:
    step = _step(_section(FLOW, "1. Start"), 5)
    start = step.index("   First-use guidance hint")
    end = step.find("\n\n", start)
    return step[start : end if end >= 0 else len(step)]


HINTS = pytest.mark.parametrize("hint", [_ticket_hint, _flow_hint], ids=["ticket", "ticket-flow"])


@HINTS
def test_the_line_is_printed_under_exactly_the_two_conditions(hint):
    text = hint()
    assert text.count(LINE) == 1
    assert "Only when `guidanceDir` is `false`" in text
    assert "no guidance directory" in text
    assert "and `lastAt` is `null` (no bootstrap entry in the maintenance log)" in text
    assert "print nothing" in text


@HINTS
def test_the_hint_never_stops_asks_or_starts_anything(hint):
    text = hint()
    assert "never a stop and never a question" in text
    assert "starts nothing" in text
    for case in ("a non-zero exit", "`Requires Python 3.14+`", "output that is not JSON", "a denied call"):
        assert case in text, case
    assert "prints nothing" in text
    assert "launch.py" not in text
    assert "AskUserQuestion" not in text


def test_the_commands_of_the_hint():
    assert RUN + "due --kind bootstrap --cwd <root>" in _ticket_hint()
    assert RUN + "due --kind bootstrap --fetch --cwd <root>" in _flow_hint()
    parsed = dict.fromkeys((doc, tuple(argv)) for doc, argv in invocations("maint") if "bootstrap" in argv)
    assert ("ticket", ("due", "--kind", "bootstrap", "--cwd", "x")) in parsed
    assert ("ticket-flow", ("due", "--kind", "bootstrap", "--fetch", "--cwd", "x")) in parsed


def test_the_ticket_hint_is_section_3b_reached_from_the_guidance_paragraph():
    text = TICKET.read_text(encoding="utf-8")
    assert text.index("## 3a. ") < text.index("## 3b. First-use guidance hint") < text.index("## 4. ")
    guidance = next(line for line in _section(TICKET, "3. Kickoff").splitlines() if line.strip().startswith("**Guidance**"))
    assert "without the directory there is nothing to check" in guidance
    assert "section 3b" in guidance
    hint = _ticket_hint()
    assert "`<wt>/<workflowDir>/guidance/` does not exist" in hint
    assert "only for a new run" in hint
    for flag in ("`--resume`", "`--status`", "`--address-review`"):
        assert flag in hint, flag


def test_the_python_exception_names_3b_next_to_3a():
    rules = TICKET.read_text(encoding="utf-8").split("## 0. Configuration and host")[0]
    rule = next(line for line in rules.splitlines() if "section 3a is the exception" in line)
    assert "section 3b" in rule


def test_the_flow_hint_follows_the_claude_md_check_and_skips_the_other_modes():
    step = _step(_section(FLOW, "1. Start"), 5)
    assert step.index("CLAUDE.md review check, closing step 5.") < step.index("First-use guidance hint")
    hint = _flow_hint()
    assert "Not with `--status`, `--skip` or `--retry`" in hint


@pytest.mark.parametrize("path", [TICKET, FLOW], ids=["ticket", "ticket-flow"])
def test_the_retrospective_triggers_name_first_after_next_to_every(path):
    trigger = _step(_section(TICKET, "9d. Merge cleanup"), 4) if path == TICKET else _step(_section(FLOW, "1. Start"), 6)
    assert "`retro.every`" in trigger
    assert "`retro.firstAfter`" in trigger


def test_the_retro_skill_reads_first_after_and_shows_needed():
    assert "`every` `10`, `firstAfter` `3`," in _section(RETRO, "0. Rules")
    status = _section(RETRO, "2. Status")
    assert "`needed`" in status and "`every`" not in status
    where = _section(RETRO, "3. Where it runs")
    assert "the count against `needed`" in where
    assert "`every`" not in where
