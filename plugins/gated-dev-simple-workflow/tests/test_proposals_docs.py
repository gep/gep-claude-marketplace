"""The documentation of the config proposals: the command, the file, the keys, the answers file and the check's reasons."""

import json

from gated_dev.proposals.proposal_answers import ProposalAnswers
from gated_dev.proposals.proposal_key import ProposalKey
from gated_dev.proposals.proposals_file import ProposalsFile
from gd_testkit import GD, HISTORY

REFERENCES = GD / "skills" / "ticket" / "references"
CONFIG = (REFERENCES / "config.md").read_text(encoding="utf-8")
MAINTENANCE = (REFERENCES / "maintenance.md").read_text(encoding="utf-8")
GUIDANCE = (REFERENCES / "guidance.md").read_text(encoding="utf-8")
PIPELINE = (REFERENCES / "pipeline-spec.md").read_text(encoding="utf-8")
FLOW = (REFERENCES / "flow.md").read_text(encoding="utf-8")
README = (GD / "README.md").read_text(encoding="utf-8")
CLAUDE_MD = (GD.parents[1] / "CLAUDE.md").read_text(encoding="utf-8")
ANSWERS = "gated-dev/proposals/answers.json"
COMMAND = "--apply-proposals [--dry-run] [--accept ID]... [--decline ID]... [--cwd DIR]"


def section(text: str, heading: str) -> str:
    """The text from the line `heading` to the next heading of the same or a higher level."""
    lines = text.splitlines()
    start = lines.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    fenced = False
    body = [heading]
    for line in lines[start + 1 :]:
        fenced ^= line.startswith("```")
        if not fenced and line.startswith("#") and len(line) - len(line.lstrip("#")) <= level:
            break
        body.append(line)
    return "\n".join(body)


def test_the_config_reference_documents_the_command_the_file_and_the_answers():
    text = section(CONFIG, "## Config proposals")
    for needle in (COMMAND, f"<workflowDir>/{ProposalsFile.NAME}", ANSWERS, '"version": 1', "origin/<base>", "autoApprovePlan"):
        assert needle in text, needle
    assert f'"{ProposalAnswers.ACCEPTED}"' in text
    assert ProposalAnswers.DECLINED in text


def test_the_config_reference_names_every_key_and_what_is_never_proposed():
    text = section(CONFIG, "## Config proposals")
    for key in (*ProposalKey.LISTS, *ProposalKey.SCALARS, *ProposalKey.FORBIDDEN, *ProposalKey.FORBIDDEN_TREES):
        assert f"`{key}`" in text, key
    for field in ("key", "current", "proposed", "evidence", "reason"):
        assert f'"{field}"' in text, field


def test_the_config_reference_says_how_an_answer_ends():
    text = section(CONFIG, "## Config proposals")
    assert "only grow" in text
    assert "is a new question" in text
    assert "undo" in text.lower()


def test_the_maintenance_reference_names_the_proposals_in_the_retrospective_session():
    text = section(MAINTENANCE, "## Retrospective session")
    for needle in ("PROPOSALS", "CONFIG", ProposalsFile.NAME, "## Config proposals", "diff -ruN"):
        assert needle in text, needle


def test_the_guidance_reference_lists_the_allowed_path_and_the_reasons_of_the_proposals():
    text = section(GUIDANCE, "### `guidance.py check --retro`")
    for needle in (
        f"<workflowDir>/{ProposalsFile.NAME}",
        "proposal <position> (<key>): ",
        "not a readable UTF-8 file",
        "not valid JSON",
        "not a JSON object",
        "unknown top-level key",
        "version must be 1",
        "proposals must be a list",
        "missing field",
        "unknown field",
        "forbidden key",
        "unknown key",
        "current must be",
        "invalid proposed value",
        "changes nothing",
        "drops an entry of current",
        "forbidden wording",
        "evidence must be a list of ticket keys",
        "too little evidence",
        "key not in the corpus",
        "reason must be a non-blank string",
        "reason holds",
        "replaced by a later proposal",
        "earlier proposal removed or changed",
    ):
        assert needle in text, needle


def test_the_pipeline_spec_says_the_question_is_not_an_interaction_point():
    text = section(PIPELINE, "## 3. Human interaction points")
    assert "config proposals" in text
    assert "not an H-point" in text


def test_the_flow_reference_puts_the_question_before_the_first_pick():
    text = section(FLOW, "## Pick")
    assert "config proposals" in text
    assert "before the first pick" in text


def test_the_readme_says_what_may_be_proposed_and_how_to_answer():
    text = section(README, "### Retrospective")
    for needle in (ProposalsFile.NAME, "--apply-proposals", "accept", "decline", "## Config proposals"):
        assert needle in text, needle
    for key in (*ProposalKey.LISTS, *ProposalKey.SCALARS):
        assert f"`{key}`" in text, key


def test_the_readme_names_the_command_where_the_launcher_and_the_config_are_described():
    for heading in ("## Launching several tickets", "## Configuration"):
        assert "--apply-proposals" in section(README, heading), heading


def test_the_history_records_the_decisions_under_a_month():
    text = section(HISTORY.read_text(encoding="utf-8"), "### Config proposals (December 2026)")
    for needle in ("Seven keys", "only grow", "per clone", "origin/<base>", "checked again", "--auto-approve"):
        assert needle in text, needle


def test_claude_md_describes_the_config_proposals():
    for needle in (ProposalsFile.NAME, COMMAND, ANSWERS, "gated_dev/proposals/"):
        assert needle in CLAUDE_MD, needle


def test_the_description_says_that_nothing_is_applied_without_an_answer():
    description = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["description"]
    assert "proposes changes to seven config keys" in description
    assert "nothing is applied without your answer" in description
