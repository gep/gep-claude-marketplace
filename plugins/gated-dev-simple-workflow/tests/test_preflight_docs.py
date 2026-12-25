"""The preflight checks in `config.md`, `flow.md`, the README, the design history and the root CLAUDE.md."""

import json
import re

from gated_dev.launch.preflight_config import PreflightConfig
from gd_testkit import GD, HISTORY

REFERENCES = GD / "skills" / "ticket" / "references"
CONFIG = REFERENCES / "config.md"
FLOW = REFERENCES / "flow.md"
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


def test_config_md_describes_the_key_its_sub_keys_defaults_and_limits():
    section = _section(CONFIG, "Flow")
    assert _row(section, "| `preflight` |")
    mode = _row(section, "| `mode` |")
    for needle in ("`checks`", "`off`", "`full`", "neither built-in nor declared", "[requirements pass](flow.md#requirements-pass)"):
        assert needle in mode, needle
    assert "for now" not in mode
    timeout = _row(section, "| `timeoutSeconds` |")
    assert "`30`" in timeout and "1 to 600" in timeout
    checks = _row(section, "| `checks` |")
    for needle in ("`[]`", "`name`", "`command`", "`fix`", "single line", "unique", "built-in"):
        assert needle in checks, needle


def test_config_md_has_an_example_and_the_notes():
    section = _section(CONFIG, "Flow")
    examples = [json.loads("{" + block + "}") for block in re.findall(r"```json\n(\"flow\": .*?)\n```", section, re.DOTALL)]
    assert examples[0]["flow"]["preflight"] == PreflightConfig.DEFAULTS
    assert any(check["command"] == "cloudctl auth status" for example in examples for check in example["flow"]["preflight"]["checks"])
    flat = _flat(section)
    for needle in ("never run", "does not judge", "read-only", "must not ask for input", "permission settings", *PreflightConfig.BUILT_IN):
        assert needle in flat, needle


def test_config_md_says_how_an_existing_flow_section_reads_the_new_key():
    paragraph = _flat(_text(CONFIG).split("New options:", 1)[1].split("\n\n", 1)[0])
    for needle in ("are not added to an existing section", "reads as its default", "`flow.preflight`", "without a change to the file"):
        assert needle in paragraph, needle
    row = _row(_text(CONFIG), "| `flow` |")
    assert '"mode": "checks"' in row


def test_flow_md_has_the_section_between_slots_and_the_state():
    text = _text(FLOW)
    assert text.index("## Slots") < text.index("## Preflight checks") < text.index("## Flow state")
    section = _section(FLOW, "Preflight checks")
    for needle in (*PreflightConfig.BUILT_IN, "flow.py preflight", "before each ticket launch", "`--status`", "`--dry-run`", "section 7", "no output"):
        assert needle in section, needle


def test_flow_md_documents_the_state_the_notification_and_the_limit():
    state = _section(FLOW, "Flow state")
    for needle in ('"preflight": {', '"exitCode"', "`preflight.checks`", "`exitCode` is `null`"):
        assert needle in state, needle
    assert "`preflight`" in _row(state, "- A file of an older version")
    assert "failed preflight check" in _row(_section(FLOW, "Wait outcomes"), "The driver sends a desktop notification")
    limit = _row(_section(FLOW, "Known limits"), "- Push access")
    for needle in ("`gh`", "git credential", "branch rule"):
        assert needle in limit, needle


def test_the_readme_describes_the_checks():
    text = _text(README)
    whole = _section(README, "Running a whole parent")
    paragraph = next(part for part in whole.split("\n\n") if part.startswith("**Preflight checks.**"))
    flat = _flat(paragraph)
    for needle in ("`flow.preflight`", "GitHub CLI", "`origin/<base>`", "push", "`--status`", "never run"):
        assert needle in flat, needle
    diagram = text.split("### Running many tickets: `/ticket-flow`", 1)[1].split("```mermaid", 1)[1].split("```", 1)[0]
    assert diagram.index("Preflight checks") < diagram.index("launch.py")
    assert "config.md#flow" in _section(README, "Configuration")
    assert "`flow.preflight`" in _section(README, "Configuration")


def test_config_md_and_the_readme_say_that_a_search_or_test_command_ends_with_or_false():
    readme = next(part for part in _section(README, "Running a whole parent").split("\n\n") if part.startswith("**Preflight checks.**"))
    for text in (_section(CONFIG, "Flow"), readme):
        flat = _flat(text)
        for needle in ("`grep`", "`rg`", "`test`/`[`", "`find`", "`diff`", "exit code 1 as success", "must end with `|| false`",
                       "reported as `Exit code 1`"):  # fmt: skip
            assert needle in flat, needle


def test_the_history_records_the_decisions():
    found = re.search(r"^### Preflight checks \(December 2026\)\n(.*?)(?=^### |^## |\Z)", _text(HISTORY), re.DOTALL | re.MULTILINE)
    assert found
    notes = _flat(found.group(1))
    for needle in ("approval gate", "`git push --dry-run`", "stores no output", "logs in"):
        assert needle in notes, needle


def test_the_root_claude_md_names_the_key_and_the_command():
    bullet = _row(_text(CLAUDE_MD), "- `skills/ticket-flow/SKILL.md`")
    assert "`flow.preflight`" in bullet
    assert "`flow.py preflight`" in bullet


def test_the_docs_name_the_agent_that_runs_the_checks_and_its_model():
    row = _row(_text(CONFIG), "| `models` |")
    assert "`preflightChecks: haiku`" in row and "`preflight-checker`" in row
    for text in (_section(CONFIG, "Flow"), _section(FLOW, "Preflight checks"), _section(README, "Running a whole parent"),
                 _row(_text(CLAUDE_MD), "- `skills/ticket-flow/SKILL.md`")):  # fmt: skip
        flat = _flat(text)
        assert "`preflight-checker`" in flat and "`models.preflightChecks`" in flat
        for claim in ("driver session runs each command", "session runs each command", "driver runs the preflight checks"):
            assert claim not in flat, claim
    assert _row(_section(README, "Agents"), "| `gated-dev-simple-workflow:preflight-checker` |")
    assert "`preflight-checker`" in _row(_text(CLAUDE_MD), "- Agents in `agents/`")
    assert "preflight-checker" in _row(_text(README), "| `/ticket-flow` skill")


def test_flow_md_says_that_the_cli_takes_the_outcomes_as_reported():
    limits = _flat(_section(FLOW, "Known limits"))
    assert "`preflight-checker`" in limits and "cannot check" in limits
