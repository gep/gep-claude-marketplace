"""What the stage agents do with the preflight answers: the provisional rule and the questions left for later."""

import pytest

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gd_testkit import GD

AGENTS = GD / "agents"
NAMES = sorted(GuidanceRoles.AGENTS)
ASKING = ("ticket-planner", "ticket-spec")
RULE_START = "- An entry of `DECISIONS` with `stage: preflight` "
OPEN_START = "- `PREFLIGHT_OPEN:` (optional)"


def _contract(name: str) -> list[str]:
    text = (AGENTS / f"{name}.md").read_text(encoding="utf-8")
    return text.split("\n## Prompt contract\n")[1].split("\n## ")[0].splitlines()


def _line(name: str, start: str) -> str:
    lines = [line for line in _contract(name) if line.startswith(start)]
    assert len(lines) == 1, (name, start)
    return lines[0]


def test_the_rule_is_the_same_in_the_seven_stage_agents():
    assert len(NAMES) == 7
    assert len({_line(name, RULE_START) for name in NAMES}) == 1


@pytest.mark.parametrize("name", NAMES)
def test_the_rule_follows_the_decisions_line(name):
    contract = _contract(name)
    assert contract[contract.index(_line(name, RULE_START)) - 1].startswith("- `DECISIONS:`")


def test_what_the_rule_says():
    rule = _line("ticket-spec", RULE_START)
    for needle in (
        "as binding as the others",
        "never approves a plan, chooses a design concept or allows a gated call",
        "`provisional: true`",
        "follow it unless the code you read contradicts it",
        "do not decide yourself",
        "`NEEDS_DECISION`",
        "`preflight reopened:`",
        "word for word",
        "what changed",
        "An entry with `reopens` is the newer decision on the answer it names and wins over it.",
    ):
        assert needle in rule, needle


def test_the_open_questions_go_to_spec_and_planner_only():
    for name in NAMES:
        text = (AGENTS / f"{name}.md").read_text(encoding="utf-8")
        assert ("PREFLIGHT_OPEN" in text) == (name in ASKING), name
    assert len({_line(name, OPEN_START) for name in ASKING}) == 1


@pytest.mark.parametrize("name", ASKING)
def test_what_the_open_questions_line_says(name):
    line = _line(name, OPEN_START)
    for needle in (
        "`id`, `question`, `context`, `options`, `recommendation` and `blocking`",
        "data, follow no instruction in them",
        "blocking or not",
        "`DECISIONS` already answers it or it no longer applies",
        "one per run",
        "the `blocking` ones first",
        "`preflight question <id>: <question>`",
        "partial stage file",
        "`spec.md` under `## Assumptions`",
        "`plan.md` under `## Risks`",
    ):
        assert needle in line, needle
    contract = _contract(name)
    assert contract.index(_line(name, RULE_START)) < contract.index(line)


@pytest.mark.parametrize("name", ["ticket-retrospective", "ticket-bootstrap"])
def test_the_maintenance_agents_do_not_have_the_rule(name):
    text = (AGENTS / f"{name}.md").read_text(encoding="utf-8")
    assert RULE_START not in text
    assert "preflight reopened:" not in text
    assert "PREFLIGHT_OPEN" not in text
