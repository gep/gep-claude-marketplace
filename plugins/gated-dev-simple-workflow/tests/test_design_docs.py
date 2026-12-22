"""The design stage in the reference docs, the README, the design history, CLAUDE.md and the version files."""

import json
import re

from gd_testkit import GD, HISTORY
from gd_testkit.release_notes import ReleaseNotes

REFERENCES = GD / "skills" / "ticket" / "references"
PIPELINE_SPEC = REFERENCES / "pipeline-spec.md"
MODES = REFERENCES / "modes.md"
CONFIG = REFERENCES / "config.md"
JIRA = REFERENCES / "jira.md"


def _text(path) -> str:
    return path.read_text(encoding="utf-8")


def _row(text: str, start: str) -> str:
    row = next((line for line in text.splitlines() if line.startswith(start)), None)
    assert row, start
    return row


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def test_pipeline_spec_has_the_h8_interaction_point():
    row = _row(_text(PIPELINE_SPEC), "| H8 |")
    assert "design" in row.lower()
    assert "Abort" in row
    assert "Revise" in row


def test_pipeline_spec_stage_per_mode_table_has_a_design_row():
    text = _text(PIPELINE_SPEC)
    row = _row(text, "| design |")
    assert "5a" in row or "SKILL.md" in row
    lines = text.splitlines()
    spec = next(i for i, line in enumerate(lines) if line.startswith("| spec |"))
    assert lines[spec + 1].startswith("| design |")


def test_pipeline_spec_stage_table_has_a_design_row_with_the_h8_exit():
    text = _text(PIPELINE_SPEC)
    row = next(line for line in text.splitlines() if line.startswith("| design (") and "`design.md`" in line)
    assert "**H8 choice**" in row
    assert "design/" in row


def test_pipeline_spec_plan_row_says_design_md_is_committed_at_plan_approval():
    row = _row(_text(PIPELINE_SPEC), "| plan | planner")
    assert "`design.md`" in row


def test_pipeline_spec_events_table_has_design_done():
    assert "| `design-done` |" in _text(PIPELINE_SPEC)


def test_pipeline_spec_state_block_has_the_design_stages_and_the_design_object():
    text = _text(PIPELINE_SPEC)
    state = text.split("`state.json` (ignored", 1)[1].split("```json", 1)[1].split("```", 1)[0]
    stage_line = next(line for line in state.splitlines() if line.strip().startswith('"stage":'))
    assert "design" in stage_line
    assert "awaiting_design_choice" in stage_line
    assert '"design": {' in state
    for key in ("needed", "reason", "by", "concept", "revisions", "autoApproved"):
        assert f'"{key}"' in state.split('"design": {', 1)[1].split("}", 1)[0], key


def test_pipeline_spec_names_the_design_stage_and_the_design_needs_decision_stage():
    text = _text(PIPELINE_SPEC)
    assert "optional design stage" in text
    assert "NEEDS_DECISION" in text and "stage: spec|design|plan|dev|review" in text


def test_modes_has_the_r6_raise_with_design_as_by():
    row = _row(_text(MODES), "| R6 |")
    assert "`design`" in row
    assert "`light` → `medium`" in row
    assert "design" in row


def test_modes_comparison_table_has_a_design_row_and_commits_design_md():
    text = _text(MODES)
    assert "R6" in _row(text, "| Design stage, `design.md`")
    assert "`design.md`" in _row(text, "| Files committed at plan approval |")
    assert "`design/`" in _row(text, "| Files committed at plan approval |")
    initial = _row(text, "| Initial `stage` in `state.json` |")
    assert "design" in initial


def test_modes_records_list_design_among_the_modehistory_by_values():
    text = _text(MODES)
    row = _row(text, "| `modeHistory` |")
    assert "`design`" in row


def test_modes_documents_the_design_needed_line_of_the_mode_section():
    text = _text(MODES)
    section = text.split("### The `## Mode` section of `plan.md`", 1)[1].split("\n## ", 1)[0]
    assert "design needed: <" in section


def test_config_md_has_the_design_row_and_section():
    text = _text(CONFIG)
    row = _row(text, "| `design` |")
    assert "mockups" in row
    section = _section(text, "Design")
    for key in ("when", "paths", "rules", "systemDocs", "mockups", "autoApprove"):
        assert f"`{key}`" in section, key
    assert "never answers" in section


def test_config_md_models_row_has_design_opus():
    assert "`design: opus`" in _row(_text(CONFIG), "| `models` |")


def test_config_md_new_options_paragraph_names_the_design_sub_keys():
    text = _text(CONFIG)
    paragraph = text.split("New options:", 1)[1].split("\n\n", 1)[0]
    assert "`design`" in paragraph
    assert "`models`" in paragraph and "`modes`" in paragraph


def test_jira_md_lists_design_done_among_the_events():
    text = _text(JIRA)
    events = text.split("Events:", 1)[1].split("\n\n", 1)[0]
    assert "`design-done`" in events


README = GD / "README.md"
CLAUDE_MD = GD.parents[1] / "CLAUDE.md"


def _state_diagram() -> str:
    text = _text(README)
    return text.split("stateDiagram-v2", 1)[1].split("```", 1)[0]


def _design_notes() -> str:
    text = _text(HISTORY)
    heading = ReleaseNotes(text, _manifest()["version"]).heading("Design stage")
    return text.split(heading, 1)[1].split("\n### ", 1)[0].split("\n## ", 1)[0]


def test_readme_state_diagram_has_the_design_states_and_edges():
    diagram = _state_diagram()
    for edge in (
        "[*] --> design",
        "spec --> design",
        "design --> awaiting_design_choice",
        "awaiting_design_choice --> design: revise",
        "awaiting_design_choice --> plan: concept chosen",
        "plan --> design: design needed (once)",
        "design --> aborted",
        "awaiting_design_choice --> aborted",
    ):
        assert edge in diagram, edge


def test_readme_flowchart_shows_the_design_agent_and_the_choice():
    text = _text(README)
    flowchart = text.split("flowchart TD", 1)[1].split("```", 1)[0]
    assert "ticket-designer" in flowchart
    assert "design.md" in flowchart


def test_readme_agents_table_has_the_designer_row():
    row = _row(_text(README), "| `gated-dev-simple-workflow:ticket-designer` |")
    assert "1b. design (optional)" in row
    assert "`design.md`" in row and "`design/`" in row


def test_readme_parts_table_names_the_designer():
    row = _row(_text(README), "| Stage agents |")
    assert "`ticket-designer`" in row


def test_readme_files_table_has_the_design_rows_committed_at_plan_approval():
    row = _row(_text(README), "| `design.md`, `design/` |")
    assert "at plan approval" in row


def test_readme_state_sentence_lists_the_design_stages():
    text = _text(README)
    sentence = text.split("`state.json` records the stage", 1)[1].split("It also holds", 1)[0]
    assert "`spec` → `design` → `awaiting_design_choice` → `plan`" in sentence


def test_readme_configuration_and_modes_mention_the_design_key_and_r6():
    text = _text(README)
    config = text.split("\n## Configuration\n", 1)[1].split("\n## Agents\n", 1)[0]
    assert "`design`" in config and "`models.design`" in config
    assert "`autoApprove`" in config
    modes = text.split("\n## Modes\n", 1)[1].split("\n## Ticket files and run state\n", 1)[0]
    assert "R6" in modes


def test_design_notes_cover_scope_rule_order_fallback_guard_and_h8():
    notes = _design_notes()
    assert "D1" in notes and "UI/UX" in notes
    assert "front matter" in notes and "design.when" in notes
    assert "state.design" in notes and "at most once" in notes
    assert "H8" in notes and "free text" in notes
    assert "version 1" in notes


def test_claude_md_names_the_designer_agent_and_the_design_stage():
    text = _text(CLAUDE_MD)
    agents = next(line for line in text.splitlines() if line.startswith("- Agents in `agents/`"))
    assert "`ticket-designer` → `design.md`" in agents
    assert "H8" in agents and "`design`" in agents
    ships = next(line for line in text.splitlines() if line.startswith("| `gated-dev-simple-workflow` |"))
    assert "designer" in ships


def _manifest() -> dict:
    return json.loads(_text(GD / ".claude-plugin" / "plugin.json"))


def _catalog_entry() -> dict:
    catalog = json.loads(_text(GD.parents[1] / ".claude-plugin" / "marketplace.json"))
    return next(entry for entry in catalog["plugins"] if entry["name"] == "gated-dev-simple-workflow")


def test_plugin_and_catalog_versions_and_descriptions_agree():
    assert _manifest()["version"] == _catalog_entry()["version"]
    assert _manifest()["description"] == _catalog_entry()["description"]


def test_description_names_the_design_stage():
    assert "design" in _manifest()["description"].lower()


def test_design_stage_heading_names_a_version_the_plugin_has_reached():
    heading = re.search(r"^### Design stage \((\d+)\.(\d+)\.(\d+),", _text(HISTORY), re.MULTILINE)
    assert heading
    introduced = tuple(int(part) for part in heading.groups())
    current = tuple(int(part) for part in _manifest()["version"].split("."))
    assert introduced <= current
    assert current >= (1, 4, 0)
