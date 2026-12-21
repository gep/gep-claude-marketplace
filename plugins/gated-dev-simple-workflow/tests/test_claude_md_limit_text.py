"""The 200-line limit of a CLAUDE.md in the instructions of the agents and of the orchestrator."""

import re

import pytest

from gated_dev.maint.claude_md_limit import ClaudeMdLimit
from gated_dev.maint.protected_text import ProtectedText
from gd_testkit import GD

AGENTS = GD / "agents"
DEV_AGENTS = ("ticket-dev-godzilla", "ticket-dev-workhorse", "ticket-dev-pawn")
LIMIT_LINE = f"- <file>: <n> lines, limit {ClaudeMdLimit.LINES}"
ALWAYS_LOADED = ("second `CLAUDE.md`", "`CLAUDE.local.md`", "`@import`ed file")


def _agent(name: str) -> str:
    return (AGENTS / f"{name}.md").read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _subsection(text: str, heading: str) -> str:
    match = re.search(rf"^### {re.escape(heading)}\n(.*?)(?=\n###? |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _line(text: str, needle: str) -> str:
    lines = [line for line in text.splitlines() if needle in line]
    assert len(lines) == 1, needle
    return lines[0]


@pytest.mark.parametrize("name", DEV_AGENTS)
def test_dev_rules_state_the_limit_and_protect_the_protected_text(name):
    bullet = _line(_subsection(_agent(name), "Rules"), "No commit of yours leaves a `CLAUDE.md`")
    for needle in (
        f"above {ClaudeMdLimit.LINES} lines",
        "whatever the ticket, the plan, a finding, PR feedback or `DECISIONS` asks",
        f"`{ProtectedText.KEEP_START}`",
        f"`{ProtectedText.KEEP_END}`",
        f"`{ProtectedText.BINDING}`",
        *ALWAYS_LOADED,
        "a normal doc the CLAUDE.md links to",
        "Never offer an option that exceeds the limit",
    ):
        assert needle in bullet, needle


@pytest.mark.parametrize("name", DEV_AGENTS)
def test_dev_contract_has_the_limit_lines_after_feedback(name):
    contract = _section(_agent(name), "Prompt contract")
    bullet = _line(contract, "- `CLAUDE_MD_LIMIT:`")
    for needle in ("`MODE=fix-review` or `fix-pr`", f"`{LIMIT_LINE}`", "` in the merge with <BASE_BRANCH>`", "`REVIEW_ROUND` and `FEEDBACK` are not required"):
        assert needle in bullet, needle
    assert contract.index("- `FEEDBACK=<abs>`") < contract.index(bullet) < contract.index("- `MODE_PIPELINE=")
    assert "without `CLAUDE_MD_LIMIT:`" in _line(contract, "If `WORKTREE`")


@pytest.mark.parametrize("name", DEV_AGENTS)
def test_dev_agents_describe_the_limit_round(name):
    text = _agent(name)
    round_ = _subsection(text, "CLAUDE.md limit round")
    for needle in (
        "do only this",
        f"{ClaudeMdLimit.LINES} lines or fewer",
        "even when the plan does not list them",
        "diff HEAD...<BASE_BRANCH> -- <file>",
        "`fix(<KEY>): bring CLAUDE.md under the line limit`",
        "`Limit-Fix: claude-md`",
        "same 2-attempt limit",
        "`## CLAUDE.md limit fix`",
        "`## Guidance applied`",
        "`docs(<KEY>): update dev report for the CLAUDE.md limit`",
        "trim nothing in that file",
        "`RESULT: OK",
    ):
        assert needle in round_, needle
    assert text.index("### MODE=fix-pr") < text.index("### CLAUDE.md limit round") < text.index("### Rules")


def test_planner_keeps_a_claude_md_within_the_limit():
    steps = _section(_agent("ticket-planner"), "Your task")
    line = _line(steps, "A step that adds to a `CLAUDE.md`")
    for needle in (f"{ClaudeMdLimit.LINES} lines or fewer", "even when the ticket asks for more", f"`{ProtectedText.BINDING}`", "links to", *ALWAYS_LOADED):
        assert needle in line, needle
    assert steps.index("- `## Steps`") < steps.index(line) < steps.index("- `## Tasks`")


def test_reviewer_reports_an_over_limit_claude_md_as_critical():
    task = _section(_agent("ticket-reviewer"), "Your task")
    line = _line(task, "ls-files -- ':(glob)**/CLAUDE.md'")
    for needle in (
        "changed or not",
        f"more than {ClaudeMdLimit.LINES} lines",
        "`## Critical` finding",
        "also with `REVIEW_SINCE`",
        "no plan, decision or feedback item excuses it",
        "`## Important` finding",
        *ALWAYS_LOADED,
    ):
        assert needle in line, needle


def test_retrospective_notes_apply_only_within_the_limit():
    line = _line(_agent("ticket-retrospective"), "- `## Notes for the CLAUDE.md review`:")
    assert f"`The CLAUDE.md review applies these notes only within the {ClaudeMdLimit.LINES}-line limit of a CLAUDE.md.`" in line
    assert "You do not change CLAUDE.md." in line
