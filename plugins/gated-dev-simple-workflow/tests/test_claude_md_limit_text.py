"""The 200-line limit of a CLAUDE.md in the /ticket skill and in the agent instructions."""

import re

import pytest

from gd_testkit import GD

SKILL = GD / "skills" / "ticket" / "SKILL.md"
COMMAND = "`git -C <wt> grep -c '' HEAD -- ':(glob)**/CLAUDE.md'`"
DEV_AGENTS = ("ticket-dev-godzilla", "ticket-dev-workhorse", "ticket-dev-pawn")
AGENTS = (*DEV_AGENTS, "ticket-planner", "ticket-reviewer", "ticket-retrospective")


def _section(heading: str) -> str:
    text = SKILL.read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _limit_line(name: str) -> str:
    text = (GD / "agents" / f"{name}.md").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if "`CLAUDE.md`" in line or "a CLAUDE.md" in line]
    matching = [line for line in lines if re.search(r"\b200[ -]line", line)]
    assert len(matching) == 1, name
    return matching[0]


def test_section_8a_has_the_check_and_the_limit():
    section = _section("8a.")
    for needle in (COMMAND, "more than 200 lines", "every mode, every flag", "Not configurable", "`TICKET_DIR/claude-md-limit.md`", "`MODE=fix-pr`"):
        assert needle in section, needle


def test_section_8a_offers_no_push_and_no_merge():
    stop = next(line for line in _section("8a.").splitlines() if "Still over" in line)
    assert re.findall(r"\*\*([^*]+)\*\*", stop) == ["Shorten it by hand, then check again (recommended)", "Abort"]
    assert "push and merge nothing" in stop
    assert "No option pushes or merges" in stop


def test_an_auto_merged_fix_is_reviewed():
    fix = next(line for line in _section("8a.").splitlines() if "Over 200" in line)
    assert fix.index("With `autoMerge`") < fix.index("through section 8 ")


@pytest.mark.parametrize(
    ("heading", "push"),
    [("9a.", "push -u origin"), ("9b.", "push with a plain"), ("9e.", "push origin HEAD:refs/heads/<baseBranch>")],
)
def test_every_push_follows_the_check(heading, push):
    section = _section(heading)
    assert section.index("check of section 8a") < section.index(push)


@pytest.mark.parametrize("name", AGENTS)
def test_agents_name_the_limit(name):
    _limit_line(name)


@pytest.mark.parametrize("name", DEV_AGENTS)
def test_dev_agents_protect_text_and_keep_the_overflow_out_of_loaded_files(name):
    line = _limit_line(name)
    for needle in ("`(binding)` sections", "keep blocks", "never move the overflow into another always-loaded file"):
        assert needle in line, needle


def test_reviewer_finding_is_critical():
    assert "`## Critical` finding" in _limit_line("ticket-reviewer")
