"""The requirements pass in `config.md`, `flow.md`, the README, the design history and the root CLAUDE.md.

The behaviour is tested in `test_flow_requirements.py`, the instructions to the driver session in
`test_requirements_skill.py`; here the documents are checked against the code.
"""

import re

from gated_dev.flow.flow_state import FlowState
from gated_dev.launch.preflight_config import PreflightConfig
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.requirements.requirements_item import RequirementsItem
from gd_testkit import GD, HISTORY

REFERENCES = GD / "skills" / "ticket" / "references"
CONFIG = REFERENCES / "config.md"
FLOW = REFERENCES / "flow.md"
PIPELINE_SPEC = REFERENCES / "pipeline-spec.md"
README = GD / "README.md"
CLAUDE_MD = GD.parents[1] / "CLAUDE.md"


def _text(path) -> str:
    return path.read_text(encoding="utf-8")


def _flat(text: str) -> str:
    return " ".join(text.split())


def _section(path, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", _text(path), re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _row(text: str, start: str) -> str:
    found = next((line for line in text.splitlines() if line.startswith(start)), None)
    assert found, start
    return found


def test_config_md_has_the_model_of_the_agent():
    row = _row(_text(CONFIG), "| `models` |")
    model = TicketProject.MODEL_DEFAULTS["preflight"]
    for needle in (f"`preflight: {model}`", "`ticket-preflight`", "[requirements pass](flow.md#requirements-pass)"):
        assert needle in row, needle


def test_config_md_has_the_parallel_sub_key_and_the_default_of_the_flow_key():
    row = _row(_section(CONFIG, "Flow"), "| `parallel` |")
    for needle in (f"`{PreflightConfig.DEFAULTS['parallel']}`", "1 to 10", '`mode: "full"`'):
        assert needle in row, needle
    assert f'"parallel": {PreflightConfig.DEFAULTS["parallel"]}' in _row(_text(CONFIG), "| `flow` |")


def test_config_md_says_what_the_pass_costs_and_that_its_write_can_prompt():
    flat = _flat(_section(CONFIG, "Flow"))
    for needle in ("`checks` is the default", "about as much as a spec stage", "once for each ticket text", "`--refresh-preflight`",
                   "`.git`", "permission prompt", "adds no permission rule", "[flow.md](flow.md#requirements-pass)"):  # fmt: skip
        assert needle in flat, needle


def test_flow_md_has_the_pass_between_the_checks_and_the_state():
    text = _text(FLOW)
    assert text.index("## Preflight checks") < text.index("## Requirements pass") < text.index("## Flow state")


def test_flow_md_says_which_tickets_are_read_and_what_their_text_is():
    flat = _flat(_section(FLOW, "Requirements pass"))
    for needle in ('`flow.preflight.mode: "full"`', "section 8", "held back only by a blocker", "origin-only", "title and body",
                   "not the comments", "summary and description", "owner, member or collaborator", "`ticket-preflight`"):  # fmt: skip
        assert needle in flat, needle


def test_flow_md_has_the_files_and_the_hash_rule():
    section = _section(FLOW, "Requirements pass")
    for name in ("`<KEY>.json`", "`input/<KEY>.json`", "`answers/<KEY>.json`", "`scope/<flow file stem>.json`"):
        assert _row(section, f"| {name} |"), name
    flat = _flat(section)
    for needle in ("gated-dev/flow/preflight/", "never committed", "SHA-256", "line endings", "trailing spaces and tabs", "blank lines"):
        assert needle in flat, needle


def test_flow_md_has_the_three_commands_and_every_item_form():
    section = _section(FLOW, "Requirements pass")
    for needle in ("flow.py requirements --parent 'PARENT'", "flow.py collect --parent 'PARENT'", "flow.py answer --parent 'PARENT' KEY --item",
                   "`--tickets`", "`--refresh`", "`--before-launch`", "`--dry-run`", "`--failed", "`needs-decision`", "`no-result`",
                   "`denied`"):  # fmt: skip
        assert needle in section, needle
    items = re.findall(r"`((?:needs|humanWork|dependsOn|question) [^`]+)`", section)
    filled = {"<OTHER>": "PROJ-2", "<id>": "q1", "<n>": "2", "<words>": "as CSV"}
    forms = set()
    for item in items:
        for placeholder, value in filled.items():
            item = item.replace(placeholder, value)
        parsed = RequirementsItem(item)
        forms.add((parsed.group, parsed.option is not None, item.split()[-1] if parsed.group in ("humanWork", "dependsOn") else None))
    assert forms == {
        ("needs", False, None),
        ("humanWork", False, "run"), ("humanWork", False, "skip"), ("humanWork", False, "last"),
        ("dependsOn", False, "accept"), ("dependsOn", False, "ignore"),
        ("question", True, None), ("question", False, None),
    }  # fmt: skip


def test_flow_md_says_how_to_undo_an_accepted_edge_and_that_a_failed_reading_is_tried_again():
    flat = _flat(_section(FLOW, "Requirements pass"))
    for needle in ("`dependsOn <OTHER> ignore`", "current result", "tried again at the next start", "not before a later launch"):
        assert needle in flat, needle


def test_flow_md_names_accepted_edges_and_run_last_in_the_three_pick_sections():
    for heading in ("Pick", "Pick: files", "Pick: GitHub"):
        flat = _flat(_section(FLOW, heading))
        for needle in ("accepted dependency", "Run last"):
            assert needle in flat, (heading, needle)
    jira = _flat(_section(FLOW, "Pick"))
    for needle in ("`runLast`", "`dependencies`", "after every other ready ticket", "settled"):
        assert needle in jira, needle


def test_flow_md_says_which_failed_checks_stop_a_ticket():
    section = _flat(_section(FLOW, "Preflight checks"))
    for needle in ("`--for KEY`", "`stops`", "no current result", "`needs`", "declared after the ticket was read", "`--preflight`"):
        assert needle in section, needle


def test_flow_md_documents_the_new_keys_of_the_state():
    section = _section(FLOW, "Flow state")
    for needle in ('"runLast": {', '"dependencies": {', '"requirements": {', '"eligible"', '"failed": {', "`runLast`", "`dependencies`",
                   "`requirements`"):  # fmt: skip
        assert needle in section, needle
    older = _row(section, "- A file of an older version")
    for name in ("`runLast`", "`dependencies`", "`requirements`"):
        assert name in older, name
    assert FlowState.VERSION == 1 and '"version": 1' in section


def test_flow_md_notifies_the_smaller_stop():
    row = _row(_section(FLOW, "Wait outcomes"), "The driver sends a desktop notification")
    assert "questions before the next launch" in row


def test_flow_md_says_which_files_a_failed_scope_check_deletes():
    assert "each ticket of a later batch whose input file changed" in _flat(_section(FLOW, "Requirements pass"))
    limits = _flat(_section(FLOW, "Known limits"))
    for needle in ("each changed file of the pass (`<KEY>.json`, `input/`, `answers/`)", "Every other changed file stays as it is"):
        assert needle in limits, needle


def test_flow_md_says_what_happens_when_the_scope_check_cannot_run():
    section = _flat(_section(FLOW, "Requirements pass"))
    for needle in ("no usable fingerprint", "deletes every file of the pass", "check the main checkout and the config and hooks of its git dir"):
        assert needle in section, needle
    limits = _flat(_section(FLOW, "Known limits"))
    for needle in ("When no `collect` gets as far as the scope check", "delete `gated-dev/flow/preflight/`"):
        assert needle in limits, needle


def test_flow_md_names_the_limits_of_the_pass():
    limits = _flat(_section(FLOW, "Known limits"))
    for needle in ("scope check", "git-ignored", "outside the checkout", "other worktrees", "submodule", "`.claude/settings.local.json`",
                   "size and time", "during a batch", "`baseCommit`", "`origin/<base>`", "Jira flow", "what the driver copied"):  # fmt: skip
        assert needle in limits, needle


def _readme_pass() -> str:
    """The paragraphs from **Requirements pass.** up to the next one that starts with a bold title."""
    paragraphs = _section(README, "Running a whole parent").split("\n\n")
    start = next(index for index, part in enumerate(paragraphs) if part.startswith("**Requirements pass.**"))
    assert paragraphs[start - 1].startswith("**Preflight checks.**")
    end = next(index for index in range(start + 1, len(paragraphs)) if paragraphs[index].startswith("**"))
    return _flat(" ".join(paragraphs[start:end]))


def test_the_readme_describes_the_pass_after_the_checks():
    paragraph = _readme_pass()
    for needle in ('`flow.preflight.mode: "full"`', "`ticket-preflight`", "`models.preflight`", "`flow.preflight.parallel`", "`/ticket-flow PARENT --preflight`",
                   "`--refresh-preflight`", "`--dry-run`", "launches nothing", "binding decisions", "started by hand", "costs about as much",
                   "permission prompt", "flow.md#requirements-pass"):  # fmt: skip
        assert needle in paragraph, needle
    order = ("failed checks", "**Run**, **Skip** or **Run last**", "**Accept** or **Ignore**", "**Decide later**")
    positions = [paragraph.index(needle) for needle in order]
    assert positions == sorted(positions)


def test_the_readme_says_what_a_ticket_run_does_with_the_answers():
    paragraphs = _readme_pass()
    for needle in ("launched by the flow or started by hand", "one warning", "provisional", "unless the code", "spec stage", "planner",
                   "No preflight answer approves a plan"):  # fmt: skip
        assert needle in paragraphs, needle


def test_the_readme_names_the_preflight_counts_of_the_run_record():
    paragraph = next(part for part in _text(README).split("\n\n") if part.startswith("`run.json` is the small"))
    for needle in ("`preflight`", "`seeded`", "`provisional`", "`reopened`"):
        assert needle in paragraph, needle


def test_flow_md_says_what_a_ticket_run_does_with_the_answers():
    section = _section(FLOW, "Requirements pass")
    flat = _flat(section)
    for needle in ("launched by the flow or started by hand", "`scripts/preflight_seed.py`", "hash", "binding", "one warning", "Decide later",
                   "spec stage", "planner", "`humanWork`, `dependsOn` and `needs` answers stay in the flow"):  # fmt: skip
        assert needle in flat, needle
    row = _row(section, "| `answers/<KEY>.json` |")
    for needle in ("`provisional`", "`true`", "not done", "result"):
        assert needle in row, needle


def test_config_md_says_that_the_answers_reach_the_ticket_runs():
    flat = _flat(_section(CONFIG, "Flow"))
    assert "a new ticket run takes the answers to its questions over ([flow.md](flow.md#requirements-pass))" in flat


def test_pipeline_spec_names_the_two_question_markers_beside_the_other_two():
    flat = _flat(_section(PIPELINE_SPEC, "4. Important decisions"))
    for needle in ("`verification failed: `", "`tier too low: `", "`preflight reopened:`", "`preflight question <id>:`", "`reopens`",
                   "`state.preflightOpen`"):  # fmt: skip
        assert needle in flat, needle


def test_pipeline_spec_names_the_seeding_in_the_kickoff_row():
    row = _row(_section(PIPELINE_SPEC, "5. Stages"), "| kickoff | orchestrator |")
    for needle in ("preflight result", "preflight answers", "SKILL.md section 3c"):
        assert needle in row, needle


def test_pipeline_spec_describes_the_preflight_parts_of_the_state():
    section = _section(PIPELINE_SPEC, "7. State and resume")
    for needle in ('"stage": "preflight"', '"provisional": false', '"reopens": "', '"preflightOpen": [{', "dev-tier | guidance | preflight"):
        assert needle in section, needle
    flat = _flat(section)
    for needle in ("`preflightOpen` is absent without open questions", "removed when it is answered", "keeps it"):
        assert needle in flat, needle


def test_the_readme_has_the_flags_the_agent_and_the_configuration():
    usage = _section(README, "Running a whole parent")
    for flag in ("--preflight", "--refresh-preflight"):
        assert re.search(rf"^/ticket-flow [^\n]*{flag}\b", usage, re.MULTILINE), flag
    assert _row(_section(README, "Agents"), "| `gated-dev-simple-workflow:ticket-preflight` |")
    assert "`ticket-preflight`" in _row(_text(README), "| `/ticket-flow` skill")
    configuration = _flat(_section(README, "Configuration"))
    for needle in ('`mode: "full"`', "`flow.preflight.parallel`", "`models.preflight`"):
        assert needle in configuration, needle


def test_the_readme_diagram_has_the_pass_before_the_pick():
    diagram = _text(README).split("### Running many tickets: `/ticket-flow`", 1)[1].split("```mermaid", 1)[1].split("```", 1)[0]
    assert diagram.index("Requirements pass") < diagram.index("List candidates")


def test_the_history_records_the_decisions():
    found = re.search(r"^### Requirements pass \(December 2026\)\n(.*?)(?=^### |^## |\Z)", _text(HISTORY), re.DOTALL | re.MULTILINE)
    assert found
    notes = _flat(found.group(1))
    for needle in ("the agent reads", "hash", "scope check", "`collect`", "question's text", "per flow", "not repeated before each launch"):
        assert needle in notes, needle


def test_the_history_records_the_decisions_about_the_answers_in_the_ticket_runs():
    found = re.search(r"^### Preflight answers in the ticket runs \(December 2026\)\n(.*?)(?=^### |^## |\Z)", _text(HISTORY), re.DOTALL | re.MULTILINE)
    assert found
    notes = _flat(found.group(1))
    for needle in ("A script matches", "`flow.py`", "source text", "generated `ticket.md`", "first `state.json`", "`provisional`",
                   "markers", "not a stop"):  # fmt: skip
        assert needle in notes, needle


def test_no_document_still_says_that_the_answers_stay_out_of_the_ticket_runs():
    for path in (FLOW, README, HISTORY):
        assert not re.search(r"answers\s+are\s+not\s+passed", _text(path)), path.name


def test_the_root_claude_md_names_the_seeding_and_the_counts():
    text = _text(CLAUDE_MD)
    orchestrator = _row(text, "- `skills/ticket/SKILL.md`")
    for needle in ("section 3c", "`scripts/preflight_seed.py`"):
        assert needle in orchestrator, needle
    record = _row(text, "- Run record:")
    for needle in ("`preflight`", "`seeded`", "`provisional`", "`reopened`"):
        assert needle in record, needle


def test_the_root_claude_md_names_the_pass_the_commands_and_the_agent():
    text = _text(CLAUDE_MD)
    bullet = _row(text, "- `skills/ticket-flow/SKILL.md`")
    for needle in ("requirements pass", "`flow.py requirements`", "`flow.py collect`", "`flow.py answer`", "`ticket-preflight`",
                   "`models.preflight`", "`flow.preflight.parallel`"):  # fmt: skip
        assert needle in bullet, needle
    assert "`ticket-preflight`" in _row(text, "- Agents in `agents/`")
    assert "`ticket-preflight`" in _row(text, "| `gated-dev-simple-workflow` |")
