"""The designer agent (stage `design`): frontmatter, prompt contract, the files it may write and the shape of design.md."""

import re

from gd_testkit import GD

AGENTS = GD / "agents"


def _text(name: str) -> str:
    return (AGENTS / f"{name}.md").read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(0)


def _frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match
    return dict(line.split(": ", 1) for line in match.group(1).splitlines())


DESIGNER = _text("ticket-designer")
TASK = _section(DESIGNER, "Your task")


def test_frontmatter_matches_the_planner_tier_and_restrictions():
    meta = _frontmatter(DESIGNER)
    planner = _frontmatter(_text("ticket-planner"))
    assert meta["name"] == "ticket-designer"
    assert (meta["model"], meta["effort"]) == ("opus", "high")
    assert meta["disallowedTools"] == "Edit, NotebookEdit" == planner["disallowedTools"]
    assert "design.md" in meta["description"]
    assert "UI/UX" in meta["description"]


def test_sections_are_those_of_the_planner_in_the_same_order():
    headings = re.findall(r"^## (.+)$", DESIGNER, re.MULTILINE)
    assert headings == re.findall(r"^## (.+)$", _text("ticket-planner"), re.MULTILINE)
    assert headings == [
        "Prompt contract",
        "Working rules",
        "Project guidance",
        "Gate prompts",
        "When to escalate",
        "Final line",
        "Your task",
    ]


def test_contract_lists_the_design_lines():
    contract = _section(DESIGNER, "Prompt contract")
    for line in (
        "- `WORKTREE=<abs>`",
        "- `KEY=<key>`",
        "- `TICKET_DIR=<abs>`",
        "- `BASE_BRANCH=<ref>`",
        "- `MODE_PIPELINE=heavy|medium|light`",
        "- `DESIGN_MOCKUPS=true|false`",
        "- `DESIGN_SYSTEM_DOCS:`",
        "- `DECISIONS:`",
        "- `PROJECT_RULES:`",
        "- `FEEDBACK:`",
        "- `PROJECT_GUIDANCE=<abs>`",
    ):
        assert line in contract, line
    assert "A listed file that does not exist is noted under `## Context`" in contract
    assert contract.index("`MODE_PIPELINE=") < contract.index("`DESIGN_MOCKUPS=") < contract.index("`DECISIONS:`")
    assert contract.index("`DESIGN_SYSTEM_DOCS:`") < contract.index("`DECISIONS:`")


def test_only_design_md_and_the_design_directory_are_writable():
    assert "`TICKET_DIR/design.md`" in TASK
    assert "`TICKET_DIR/design/`" in TASK
    assert "You may write only `TICKET_DIR/design.md` and files under `TICKET_DIR/design/`" in TASK
    for other in ("ticket.md", "spec.md", "decisions.md", "state.json"):
        assert other in TASK.split("Your scope")[0]
    assert "fails the stage on any other change" in TASK


def test_design_md_has_the_four_sections_in_order_and_concept_headings():
    positions = [TASK.index(heading) for heading in ("`## Context`", "`## Concepts`", "`## Recommendation`", "`## Open questions`")]
    assert positions == sorted(positions)
    assert "### Concept <letter>: <name>" in TASK
    assert "`A`, `B`, `C` in order" in TASK
    assert "two or three concepts" in TASK
    assert "first line is `Concept <letter>`" in TASK
    assert "`## Guidance not applied` as the last section" in TASK


def test_each_concept_covers_the_states_text_components_and_accessibility():
    for needle in ("`empty`", "`loading`", "`error`", "`no permission`", "user flow", "the text on screen", "keyboard", "focus", "contrast"):
        assert needle in TASK, needle
    assert "reuses" in TASK
    assert "trade-offs" in TASK


def test_chosen_line_is_the_orchestrators():
    assert "Never write a `Chosen:` line" in TASK
    assert "the orchestrator appends it" in TASK


def test_mockups_are_static_self_contained_files_per_concept():
    assert "`TICKET_DIR/design/concept-<letter in lower case>.html`" in TASK
    assert "`concept-a.html`, `concept-b.html`, `concept-c.html`" in TASK
    for needle in ("Inline CSS only", "no script", "no external URL, font or image", "no network and no build step"):
        assert needle in TASK, needle
    assert "With `DESIGN_MOCKUPS=false`, write no `design/` directory" in TASK
    assert "delete the mockups" in TASK


def test_scope_is_ui_ux_and_architecture_is_left_to_the_planner():
    assert "Your scope is UI/UX" in TASK
    assert "the planner's business" in TASK
    assert "planner" in _section(DESIGNER, "When to escalate")
    assert "`## Open questions`" in _section(DESIGNER, "When to escalate")


def test_gate_prompts_section_equals_the_planners():
    assert _section(DESIGNER, "Gate prompts") == _section(_text("ticket-planner"), "Gate prompts")


def test_final_line_has_result_ok_and_a_design_needs_decision_block():
    final = _section(DESIGNER, "Final line")
    assert "`RESULT: OK <absolute path of the file you wrote>`" in final
    assert "NEEDS_DECISION\nstage: design\n" in final
    assert "`RESULT: OK <abs path of design.md>`" in TASK


def test_the_agent_calls_no_python_directly():
    assert "python3" not in DESIGNER
