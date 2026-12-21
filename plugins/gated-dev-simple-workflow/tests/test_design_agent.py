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
    assert "`## Guidance not applied`, then, always, `## Guidance applied` as the last section" in TASK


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


CONCEPT_LINE = (
    "- `DESIGN_CONCEPT=<letter>` (optional): the UI/UX concept the developer chose in `TICKET_DIR/design.md` "
    "(its `### Concept <letter>` section). Absent means no design stage ran."
)
CONCEPT_READERS = ("ticket-planner", "ticket-dev-godzilla", "ticket-dev-workhorse", "ticket-dev-pawn", "ticket-reviewer")


def test_spec_agent_writes_a_design_section_about_ui_ux_only():
    task = _section(_text("ticket-spec"), "Your task")
    assert "exactly these eight sections" in task
    positions = [task.index(f"`## {name}`") for name in ("Assumptions", "Design", "Open questions")]
    assert positions == sorted(positions)
    assert "needed: yes - <reason>" in task
    assert "needed: no - <reason>" in task
    assert "UI/UX only" in task


def test_planner_reads_the_design_and_plans_the_chosen_concept_only():
    text = _text("ticket-planner")
    assert CONCEPT_LINE in _section(text, "Prompt contract")
    task = _section(text, "Your task")
    assert "`TICKET_DIR/design.md`" in task
    assert "Plan the chosen concept only" in task
    assert "name the departure under `## Risks`" in task


def test_planner_mode_may_carry_a_design_needed_line():
    mode = re.search(r"- `## Mode`:.*", _section(_text("ticket-planner"), "Your task")).group(0)
    assert "`design needed: <one-line reason>`" in mode
    assert "when no `design.md` exists" in mode
    assert "the orchestrator may then run the design stage once and plan again" in mode
    assert "`keep`, `raise to medium: <one-line reason>` or `raise to heavy: <one-line reason>`" in mode


def test_every_downstream_agent_has_the_concept_line_before_the_guidance_line():
    for name in CONCEPT_READERS:
        contract = _section(_text(name), "Prompt contract")
        assert CONCEPT_LINE in contract, name
        assert contract.index("`DESIGN_CONCEPT=") < contract.index("- `PROJECT_GUIDANCE=") < contract.index("If `WORKTREE`")


def test_dev_agents_read_the_chosen_concept():
    for name in CONCEPT_READERS[1:4]:
        task = _section(_text(name), "Your task")
        assert "`TICKET_DIR/design.md` if it exists (the chosen concept:" in task, name


def test_reviewer_checks_the_chosen_concept():
    task = _section(_text("ticket-reviewer"), "Your task")
    assert "`TICKET_DIR/design.md` if it exists" in task
    assert "matches the chosen concept" in task
    for needle in ("states", "text on screen", "reused components", "accessibility notes"):
        assert needle in task, needle
    assert "a departure is at least an `## Important` finding" in task
