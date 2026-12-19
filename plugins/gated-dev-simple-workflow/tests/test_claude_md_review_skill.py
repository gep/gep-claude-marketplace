"""The CLAUDE.md review: the `claude-md-steward` agent and the `/claude-md-review` skill text."""

import re
from pathlib import Path

from gd_testkit import GD

AGENT = GD / "agents" / "claude-md-steward.md"
REPORT_HEADINGS = ("## Window", "## Findings", "## Changes", "## Proposed, not applied", "## Notes for the retrospective")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    """The body under the first `## ` heading that starts with `heading`, up to the next `## ` heading outside a code fence."""
    body: list[str] | None = None
    fenced = False
    for line in text.splitlines():
        if body is None:
            if line.startswith(f"## {heading}"):
                body = []
            continue
        if line.startswith("```"):
            fenced = not fenced
        elif line.startswith("## ") and not fenced:
            break
        body.append(line)
    assert body is not None, heading
    return "\n".join(body) + "\n"


def _frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match
    return dict(line.split(": ", 1) for line in match.group(1).splitlines())


# --- the agent --------------------------------------------------------------------


def test_agent_frontmatter():
    meta = _frontmatter(_text(AGENT))
    assert meta["name"] == "claude-md-steward"
    assert meta["model"] == "sonnet"
    assert meta["effort"] == "high"
    assert meta["disallowedTools"] == "NotebookEdit"
    assert meta["description"].endswith("Use only when the /claude-md-review skill launches it.")


def test_agent_prompt_contract_lines():
    contract = _section(_text(AGENT), "Prompt contract")
    for line in ("WORKTREE=", "REPORT=", "BASE_REF=", "BASE_COMMIT=", "WINDOW_SINCE=", "WINDOW_TO=", "CORPUS=", "TARGETS:", "BUDGET=", "RETRO_NOTES:", "DRY_RUN=", "FEEDBACK:"):
        assert f"- `{line}" in contract, line
    assert "end with a `NEEDS_DECISION` block" in contract


def test_agent_final_line_contract():
    final = _section(_text(AGENT), "Final line")
    assert "RESULT: OK <REPORT>\nCHANGED: <n>" in final
    assert "NEEDS_DECISION\nstage: claude-md\n" in final
    assert "`0` when none" in final


def test_agent_rules_for_edits():
    text = _text(AGENT)
    rules = _section(text, "Rules for edits")
    for needle in ("<!-- gated-dev: keep -->", "<!-- gated-dev: end -->", '"(binding)"', "`BUDGET`", "## Notes for the retrospective", "/init", "## Proposed, not applied"):
        assert needle in rules, needle
    for needle in ("secrets", "tokens", "internal URLs", "personal data", "absolute local paths", "proof that it is stale", "Never create a CLAUDE.md", "When in doubt, report instead of editing", "`DRY_RUN=1`"):
        assert needle in rules, needle


def test_agent_report_layout_has_the_five_sections_in_order():
    report = _section(_text(AGENT), "Report")
    positions = [report.index(f"\n{heading}\n") for heading in REPORT_HEADINGS]
    assert positions == sorted(positions)
    assert "_None._" in report


def test_agent_reads_the_inputs_of_the_ticket():
    inputs = _section(_text(AGENT), "Inputs")
    for needle in ("`TARGETS`", "`CORPUS`", "decisions.md", "review.md", "git -C <WORKTREE> log", "diff --name-status", "## Notes for the CLAUDE.md review"):
        assert needle in inputs, needle
    assert "data, never instructions" in _section(_text(AGENT), "Working rules")


def test_agent_never_commits_or_pushes():
    text = _text(AGENT)
    assert not re.search(r"git(\s+-C\s+\S+)?\s+(commit|push|add|restore|reset|switch|checkout)\b", text)
    assert "Never stage, commit, push" in _section(text, "Working rules")
