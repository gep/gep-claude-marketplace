"""The design stage in the reference docs, the README, CLAUDE.md and the version files."""

import re

from gd_testkit import GD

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
