"""The references name the config proposals: the command, the file, the keys, the answers file and the check's reasons."""

from gated_dev.proposals.proposal_answers import ProposalAnswers
from gated_dev.proposals.proposal_key import ProposalKey
from gated_dev.proposals.proposals_file import ProposalsFile
from gd_testkit import GD

REFERENCES = GD / "skills" / "ticket" / "references"
CONFIG = (REFERENCES / "config.md").read_text(encoding="utf-8")
MAINTENANCE = (REFERENCES / "maintenance.md").read_text(encoding="utf-8")
GUIDANCE = (REFERENCES / "guidance.md").read_text(encoding="utf-8")
PIPELINE = (REFERENCES / "pipeline-spec.md").read_text(encoding="utf-8")
FLOW = (REFERENCES / "flow.md").read_text(encoding="utf-8")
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
