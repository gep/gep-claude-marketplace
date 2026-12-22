"""The GitHub tracker in the skills (`/ticket`) and the tracker-free stage agents."""

import re

from gd_testkit import GD

SKILL = GD / "skills" / "ticket" / "SKILL.md"
AGENTS = GD / "agents"


def _text() -> str:
    return SKILL.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _step(section: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", section, re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(0)


def _head() -> str:
    """Frontmatter, intro and the rules that hold everywhere."""
    return _text().split("\n## 0. ")[0]


def test_description_and_intro_name_both_trackers():
    description = next(line for line in _text().splitlines() if line.startswith("description:"))
    assert "a Jira or GitHub issue when the project configures a tracker" in description
    intro = _head().split("Rules that hold everywhere:")[0]
    for needle in ("comes from a Jira or GitHub issue when the project configures a tracker", "`references/jira.md`", "`references/github.md`"):
        assert needle in intro, needle


def test_the_tracker_reference_is_defined_once():
    rule = next(line for line in _head().splitlines() if line.startswith("- Tracker steps:"))
    for needle in ("**the tracker reference**", "`references/jira.md` for `tracker.type` `jira`", "`references/github.md` for `github`",
                   "same section numbers", "what the tracker reference says for that event"):  # fmt: skip
        assert needle in rule, needle


def test_no_step_reads_a_numbered_section_of_the_jira_reference_only():
    assert "references/jira.md" in _text()
    assert not re.search(r"references/jira\.md`? §", _text())


def test_configuration_names_the_key_pattern_of_each_type():
    step = _step(_section(_text(), "0. Configuration and host"), 2)
    assert r"`^[A-Z][A-Z0-9]*-\d+$` for `jira` and `^GH-\d+$` for `github`" in step


def test_tracker_is_checked_before_anything_is_created():
    step = _step(_section(_text(), "0. Configuration and host"), 4)
    for needle in ("the tracker reference (§1)", "site or repository (§2)", "stop with the message of §1"):
        assert needle in step, needle


def test_issue_forms_become_a_key_before_the_pattern_check():
    step = _step(_section(_text(), "1. Arguments"), 1)
    for needle in ("`<n>`", "`#<n>`", "issue URL", "`GH-<n>`", "`references/github.md` §2"):
        assert needle in step, needle
    assert step.index("`GH-<n>`") < step.index("`keyPattern`")


def test_kickoff_uses_the_tracker_reference():
    kickoff = _section(_text(), "3. Kickoff")
    assert "**Tracker intake** (the tracker reference §3)" in kickoff
    assert "stops kickoff with the tracker's error" in kickoff
    assert "`site` (Jira) or `repo` (GitHub)" in _step(kickoff, 6)
    assert "**Tracker `started`** (assign, to In Progress, comment)" in kickoff
    assert "To Do" not in _text()


def test_pr_body_closes_the_github_issue():
    step = _step(_section(_text(), "9a. Complete"), 4)
    row = next(line for line in step.splitlines() if "`## Spec & plan`" in line)
    for needle in ("the issue link from **Tracker `pr-body`**", "with a GitHub tracker the PR body contains the line `Closes #<n>`"):
        assert needle in row, needle


def test_merge_cleanup_closes_the_github_issue_and_keeps_going():
    step = _step(_section(_text(), "9d. Merge cleanup"), 2)
    for needle in ("with a GitHub tracker this also closes the issue when the merge did not", "so a lagging tracker must not keep a worktree"):
        assert needle in step, needle


def test_a_ticket_started_by_hand_has_no_author_check():
    for needle in ("author_association", "OWNER", "COLLABORATOR", "untrusted"):
        assert needle not in _text(), needle


def test_stage_agents_know_no_github_tracker():
    files = sorted(AGENTS.glob("*.md"))
    assert files
    for path in files:
        assert not re.search(r"gh (api|issue|pr)\b|github\.md|tracker: github", path.read_text(encoding="utf-8")), path
