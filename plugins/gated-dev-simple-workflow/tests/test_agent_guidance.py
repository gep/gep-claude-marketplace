"""The guidance contract of the seven stage agents and of the orchestrator docs (PROJECT_GUIDANCE, WORKFLOW_DIR, guidance.md)."""

import re

import pytest

from gated_dev.guidance.guidance_file import GuidanceFile
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gd_testkit import GD

AGENTS = GD / "agents"
NAMES = sorted(GuidanceRoles.AGENTS)
CONTRACT_LINE = (
    "- `PROJECT_GUIDANCE=<abs>` (optional): absolute path of this project's guidance file for your role. "
    'See "Project guidance".'
)


def _text(name: str) -> str:
    return (AGENTS / f"{name}.md").read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(0)


def test_agent_files_are_the_guidance_agents():
    """Every stage agent takes project guidance; maintenance agents (`claude-md-steward`, `ticket-retrospective`,
    `ticket-bootstrap`) take none: the last two write guidance, they do not read it as PROJECT_GUIDANCE. `ticket-preflight`, the
    agent of the requirements pass of /ticket-flow, is no stage of a ticket run and takes none either."""
    others = ["ticket-retrospective", "ticket-bootstrap", "ticket-preflight"]
    assert sorted(path.stem for path in AGENTS.glob("ticket-*.md")) == sorted([*NAMES, *others])


@pytest.mark.parametrize("name", NAMES)
def test_prompt_contract_has_the_guidance_line(name):
    contract = _section(_text(name), "Prompt contract")
    lines = [line for line in contract.splitlines() if line.startswith("- `PROJECT_GUIDANCE=<abs>`")]
    assert lines == [CONTRACT_LINE]


@pytest.mark.parametrize("name", NAMES)
def test_guidance_line_comes_after_the_existing_contract_lines(name):
    contract = _section(_text(name), "Prompt contract")
    assert contract.index("- `PROJECT_RULES:`") < contract.index(CONTRACT_LINE) < contract.index("If `WORKTREE`")


def test_project_guidance_section_is_identical_in_all_agents():
    sections = {name: _section(_text(name), "Project guidance") for name in NAMES}
    assert len(set(sections.values())) == 1


@pytest.mark.parametrize("name", NAMES)
def test_project_guidance_follows_working_rules(name):
    text = _text(name)
    assert text.index("## Working rules") < text.index("## Project guidance") < text.index("## Gate prompts")


def test_project_guidance_section_content():
    section = _section(_text("ticket-spec"), "Project guidance")
    assert "## Guidance not applied" in section
    for heading in ("## godzilla", "## workhorse", "## pawn"):
        assert heading in section
    for forbidden in (
        "skip a check",
        "answer a stop point",
        "get around an approval gate",
        "change your final line",
        "widen your scope",
    ):
        assert forbidden in section, forbidden
    assert "Never change the guidance file" in section
    assert "Without the line there is no project guidance" in section
    assert len(section.splitlines()) <= 6


@pytest.mark.parametrize("name", NAMES)
def test_guidance_not_applied_is_allowed_in_the_stage_file(name):
    text = _text(name)
    task = text.split("## Your task")[1]
    assert "`## Guidance not applied`" in task


def test_reviewer_has_workflow_dir_line_and_check():
    text = _text("ticket-reviewer")
    contract = _section(text, "Prompt contract")
    assert "- `WORKFLOW_DIR=<dir>` (optional)" in contract
    task = text.split("## Your task")[1]
    assert "`WORKFLOW_DIR=<dir>`" in task
    assert "`## Critical` finding" in task
    other = [name for name in NAMES if name != "ticket-reviewer"]
    assert all("WORKFLOW_DIR" not in _text(name) for name in other)


def test_reviewer_verdict_stays_the_last_line_of_review_md():
    task = _text("ticket-reviewer").split("## Your task")[1]
    assert "The last line of the file is `VERDICT: PASS`" in task
    assert task.index("`## Guidance not applied`") < task.index("The last line of the file")


SKILL = GD / "skills" / "ticket" / "SKILL.md"
REFERENCES = GD / "skills" / "ticket" / "references"


def _doc(path) -> str:
    return path.read_text(encoding="utf-8")


def _subsection(text: str, heading: str) -> str:
    match = re.search(rf"^### {re.escape(heading)}\n(.*?)(?=\n##|\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def test_skill_passes_guidance_and_runs_the_check():
    text = _doc(SKILL)
    for needle in ("PROJECT_GUIDANCE=<abs path>", "WORKFLOW_DIR=", 'guidance.py" check --cwd', 'stage: "guidance"'):
        assert needle in text, needle
    assert "references/guidance.md" in text


def test_skill_scope_check_names_the_workflow_dir():
    assert "workflowDir" in _subsection(_doc(SKILL), "Scope check")


def test_skill_names_the_workflow_dir_default():
    assert "`workflowDir` `docs/workflow`" in _doc(SKILL)


def test_guidance_reference_role_table_matches_the_roles():
    rows = re.findall(r"^\| `(ticket-[a-z-]+)` \| `([a-z]+)` \|", _doc(REFERENCES / "guidance.md"), re.MULTILINE)
    assert dict(rows) == GuidanceRoles.AGENTS
    assert len(rows) == len(GuidanceRoles.AGENTS)


def test_guidance_reference_names_the_limits():
    text = _doc(REFERENCES / "guidance.md")
    assert f"{GuidanceFile.MAX_LINES} lines" in text
    assert f"{GuidanceFile.MAX_CHARS} characters" in text


def test_guidance_reference_example_passes_the_check():
    text = _doc(REFERENCES / "guidance.md")
    examples = re.findall(r"^```markdown\n(# Guidance: (\w+)\n.*?)^```$", text, re.DOTALL | re.MULTILINE)
    assert examples
    for example, role in examples:
        guidance = GuidanceFile(f"{role}.md", role, example)
        assert guidance.problems() == [], [problem.json() for problem in guidance.problems()]
        assert "(manual)" in example or "(retro-" in example
    assert any(role == "dev" and "## pawn" in example and "(retro-" in example for example, role in examples)


def test_config_reference_has_the_workflow_dir_row():
    assert re.search(r"^\| `workflowDir` \| `docs/workflow` \|", _doc(REFERENCES / "config.md"), re.MULTILINE)


def test_pipeline_spec_mentions_the_guidance_layer():
    text = _doc(REFERENCES / "pipeline-spec.md")
    assert "PROJECT_GUIDANCE" in text
    assert "workflowDir" in text
    assert "guidance" in re.search(r'"warnings": \[\{ "stage": "([^"]*)"', text).group(1)


@pytest.mark.parametrize("name", NAMES)
def test_guidance_applied_is_named_in_the_stage_file_contract(name):
    task = _text(name).split("## Your task")[1]
    assert "`## Guidance applied`" in task


def test_project_guidance_section_names_the_guidance_applied_section():
    section = _section(_text("ticket-spec"), "Project guidance")
    assert "## Guidance applied" in section
    assert "`None`" in section
    assert "rule ids" in section or "ids of the rules" in section
    assert section.index("## Guidance not applied") < section.index("## Guidance applied")
    assert "before the `VERDICT` line" in section.split("## Guidance applied")[1]
    assert len(section.splitlines()) <= 6


@pytest.mark.parametrize("name", NAMES)
def test_guidance_applied_comes_after_guidance_not_applied_in_the_stage_file_text(name):
    task = _text(name).split("## Your task")[1]
    assert task.index("`## Guidance not applied`") < task.rindex("`## Guidance applied`")


def test_reviewer_guidance_applied_comes_before_the_verdict_line():
    task = _text("ticket-reviewer").split("## Your task")[1]
    assert task.index("`## Guidance applied`") < task.index("The last line of the file")


@pytest.mark.parametrize("name", [name for name in NAMES if name.startswith("ticket-dev-")])
def test_dev_agents_end_every_appended_section_with_guidance_applied(name):
    task = _text(name).split("## Your task")[1]
    for heading in ("## Task T<n>", "## Review fixes round", "## PR feedback round", "### Report"):
        part = task.split(heading)[1].split("\n###")[0].split("\n## ")[0]
        assert "`## Guidance applied`" in part, heading


def test_guidance_reference_names_guidance_applied_and_the_run_record_field():
    text = _doc(REFERENCES / "guidance.md")
    assert "## Guidance applied" in text
    assert "guidance.applied" in text
