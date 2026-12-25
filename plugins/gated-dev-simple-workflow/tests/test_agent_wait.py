"""Every skill that spawns an agent says what the session does when the agent runs in the background."""

import re

import pytest

from gd_testkit import GD

RULE = (
    "**Wait for the agent.** When the Agent tool offers `run_in_background`, pass `false`. Claude Code can start the agent "
    "in the background all the same (in an interactive session it does so by default): the call then returns at once, without "
    "the agent's final message. In that case print one line that names the running agent, start no further step, do not spawn "
    "the agent again, do not touch its files, never guess its result, and end the turn. The completion notification starts "
    "the next turn and brings the agent's final message: read it exactly like the result of a foreground call, a "
    "`NEEDS_DECISION` block included, and go on from there. A notification that the agent failed or was stopped is a run "
    "without a result line, whatever text it holds. When the developer writes in the meantime, answer and keep waiting."
)
SKILLS = ("ticket-retro", "claude-md-review", "ticket", "ticket-init", "ticket-flow")
# skill -> the section that spawns the agent, the indent of the rule there, the text that reads the result
PLACES = {
    "ticket-retro": ("6. Agent and check", "", "Read its final message:"),
    "claude-md-review": ("7. Review", "   ", "3. **Result.**"),
    "ticket": ("4. Stage prompt and result handling", "", "**Stage runs.**"),
    "ticket-init": ("5. Agent and check", "", "Read its final message:"),
    "ticket-flow": ("7. Preflight checks", "", "- **Result.**"),
}
# the line of the spawn prompt that names the checkout
CHECKOUT_LINES = {"ticket-flow": "ROOT="}
DRY_RUNS = {"ticket-retro": "4. Dry run", "claude-md-review": "6. Dry run", "ticket-init": "3. Dry run"}
OLD_CLAIMS = ("in the foreground", "**foreground**", "Foreground only")


def _text(name: str) -> str:
    return (GD / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


@pytest.mark.parametrize("name", SKILLS)
def test_the_skill_holds_the_wait_rule_once_and_no_old_claim(name):
    text = _text(name)
    assert text.count(RULE) == 1
    for claim in OLD_CLAIMS:
        assert claim not in text, claim


@pytest.mark.parametrize("name", SKILLS)
def test_the_rule_stands_between_the_prompt_and_the_reading_of_the_result(name):
    heading, indent, reader = PLACES[name]
    section = _section(_text(name), heading)
    assert f"\n\n{indent}{RULE}\n" in section
    before = section.split(RULE)[0]
    assert CHECKOUT_LINES.get(name, "WORKTREE=") in before
    assert before.count("```") % 2 == 0, "the rule is inside the prompt block"
    assert section.index(RULE) < section.index(reader)


@pytest.mark.parametrize("name", DRY_RUNS)
def test_the_dry_run_names_the_rule(name):
    assert "**Wait for the agent**" in _section(_text(name), DRY_RUNS[name])


def test_ticket_takes_finished_at_when_the_result_is_there():
    paragraph = _text("ticket").split("**Stage runs.**")[1].split("\n\n")[0]
    assert "not when the call returns" in paragraph
