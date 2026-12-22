"""The documentation of `/ticket-init`, of `retro.firstAfter` and the release metadata of the plugin."""

import json
import re

import pytest

from gated_dev.maint.config_proposal import ConfigProposal
from gated_dev.maint.maint_log import MaintLog
from gd_testkit import GD, HISTORY

REPO = GD.parents[1]
REFERENCES = GD / "skills" / "ticket" / "references"
README = (GD / "README.md").read_text(encoding="utf-8")
ROOT_README = (REPO / "README.md").read_text(encoding="utf-8")
CLAUDE_MD = (REPO / "CLAUDE.md").read_text(encoding="utf-8")
MAINTENANCE = (REFERENCES / "maintenance.md").read_text(encoding="utf-8")
GUIDANCE = (REFERENCES / "guidance.md").read_text(encoding="utf-8")
CONFIG = (REFERENCES / "config.md").read_text(encoding="utf-8")
FLOW = (REFERENCES / "flow.md").read_text(encoding="utf-8")
PIPELINE = (REFERENCES / "pipeline-spec.md").read_text(encoding="utf-8")

LINE = "`No project guidance yet: run /ticket-init`"
CHECK_REASONS = (
    "changed outside the allowed paths",
    "missing report",
    "report section missing: ## <name>",
    "report does not say that pull requests were not read",
    "manual rule changed",
    "manual rule removed",
    "retro rule changed",
    "retro rule removed",
    "rule origin must be (bootstrap: <path or #PR>)",
    "evidence not found",
    "pull request not read",
    "forbidden rule",
)


def _section(text: str, heading: str) -> str:
    """The body of the section whose heading line is `heading`, up to the next heading of the same or a higher level."""
    level = len(heading) - len(heading.lstrip("#"))
    body: list[str] | None = None
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(rf"#{{1,{level}}} ", line):
            if body is not None:
                break
            if line == heading:
                body = []
            continue
        if body is not None:
            body.append(line)
    assert body is not None, heading
    return "\n".join(body)


def _flat(text: str) -> str:
    return " ".join(text.split())


def _row(text: str, start: str) -> str:
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, found)
    return found[0]


def test_maintenance_lists_the_bootstrap_kind_and_its_log_entry():
    row = _row(_section(MAINTENANCE, "## Kinds"), "| `bootstrap` |")
    for needle in ("`/ticket-init`", "`models.bootstrap` (`opus`)", "`bootstrap`", "`maint/bootstrap-"):
        assert needle in row, needle
    log = _section(MAINTENANCE, "## The committed log")
    example = re.search(r"```json\n(.*?)```", log, re.DOTALL)
    assert example
    entry = MaintLog(example.group(1), source="the example").last("bootstrap")
    assert sorted(entry) == ["at", "baseCommit", "report"]
    assert entry["report"] == "docs/workflow/bootstrap/report.md"
    assert "A `bootstrap` entry has no other field" in _flat(log)


def test_maintenance_documents_the_due_rules_of_bootstrap_and_of_the_first_retrospective():
    rules = _flat(_section(MAINTENANCE, "## Due rules"))
    assert "`retro.firstAfter`" in rules
    assert "while the log has no `retro` entry" in rules
    assert "`bootstrap`: due while the log" in rules
    assert "A PR closed without a merge does not block a new run" in rules
    assert "`guidanceDir`" in rules


def test_maintenance_command_table_names_the_new_output_and_commands():
    commands = _section(MAINTENANCE, "## `maint.py`")
    due = _row(commands, "| `due ")
    for needle in ("`needed`", "`lastAt`", "`report`", "`guidanceDir`"):
        assert needle in due, needle
    merged = _row(commands, "| `merged-prs`")
    for needle in ("`available`", "`bootstrap.prs`", "`warning:`"):
        assert needle in merged, needle
    proposal = _row(commands, "| `config-proposal")
    for needle in ("`--apply`", "`applied`", *(f"`{key}`" for key in ConfigProposal.KEYS)):
        assert needle in proposal, needle
    assert "the bootstrap kind has no ticket window" in _row(commands, "| `corpus ")


def test_maintenance_documents_the_launch_headless_and_scheduling_of_bootstrap():
    assert "launch.py --maint bootstrap" in _section(MAINTENANCE, "## Launch")
    assert "`/ticket-init`" in _section(MAINTENANCE, "### Headless runs")
    assert "Nothing starts a bootstrap by itself" in _flat(_section(MAINTENANCE, "## Scheduling"))


def test_maintenance_documents_the_bootstrap_session():
    session = _flat(_section(MAINTENANCE, "## Bootstrap session"))
    for needle in (
        "`/ticket-init [--dry-run] [--force]`",
        "`ticket-bootstrap`",
        "guidance.py check --bootstrap",
        "docs(bootstrap): seed the project guidance",
        "Always a PR",
        "never merges into the base branch",
        "multi-select",
        "`--force`",
        "never overrides",
        "`--dry-run`",
        LINE,
    ):
        assert needle in session, needle


def test_guidance_reference_documents_the_origin_and_its_evidence():
    fmt = _flat(_section(GUIDANCE, "## Format"))
    assert "`(bootstrap: <evidence>, <evidence>)`" in fmt
    assert "`#<number>`" in fmt
    assert "without spaces, commas or parentheses" in fmt


def test_guidance_reference_describes_the_bootstrap_as_the_second_writer():
    assert "The one automatic writer is the retrospective session" not in GUIDANCE
    writer = _flat(_section(GUIDANCE, "## The bootstrap writes guidance"))
    for needle in ("`/ticket-init`", "`ticket-bootstrap`", "second automatic writer", "`(manual)`", "`retro-<n>`", "pull request"):
        assert needle in writer, needle
    check = _section(GUIDANCE, "### `guidance.py check --bootstrap`")
    assert "check --bootstrap --prs FILE --report PATH [--files DIR] [--cwd DIR]" in check
    for reason in CHECK_REASONS:
        assert f"`{reason}`" in check, reason


def test_guidance_reference_says_the_retrospective_may_change_bootstrap_rules():
    writer = _flat(_section(GUIDANCE, "## The retrospective writes guidance"))
    assert "`bootstrap` rules" in writer
    assert "five guidance role files" in _section(GUIDANCE, "### `guidance.py check --retro`")


def test_config_reference_lists_the_new_keys_in_both_snippets_and_tables():
    assert CONFIG.count('"firstAfter": 3') >= 2
    assert CONFIG.count('"bootstrap": { "prs": 30 }') >= 2
    assert '"bootstrap": "opus"' in _section(CONFIG, "## Maintenance")
    for key, default in (("`retro.firstAfter`", "`3`"), ("`bootstrap.prs`", "`30`")):
        row = _row(CONFIG, f"| {key}")
        assert row.split("|")[2].strip() == default, row
        assert "positive integer" in row, row
    assert "`bootstrap: opus`" in _row(CONFIG, "| `models` |")
    assert "`models.bootstrap`" in _row(_section(CONFIG, "## Maintenance"), "| `models.retro`")


def test_config_reference_names_the_filled_sub_keys_and_validates_them():
    assert "the sub-keys of `retro`, `claudeMd`, `bootstrap` and `telemetry` are added with their defaults" in _flat(CONFIG)
    validation = _flat(_section(CONFIG, "## Maintenance"))
    assert "`every`, `firstAfter`, `everyDays`, `outcomeDays` or `prs` that is not a positive integer" in validation


@pytest.mark.parametrize("text", [FLOW, PIPELINE], ids=["flow.md", "pipeline-spec.md"])
def test_the_start_of_a_flow_and_of_a_run_name_the_trigger_line(text):
    flat = _flat(text)
    assert LINE in flat
    assert "never a stop" in flat[flat.index(LINE) - 400 : flat.index(LINE) + 400]


def test_the_readme_documents_the_bootstrap():
    assert "| `/ticket-init` skill, `ticket-bootstrap` agent |" in README
    row = _row(README, "| `gated-dev-simple-workflow:ticket-bootstrap` |")
    assert "`/ticket-init`" in row
    section = _flat(_section(README, "### Bootstrap (`/ticket-init`)"))
    for needle in (
        "/ticket-init --dry-run",
        "/ticket-init --force",
        "<workflowDir>/guidance/",
        "<workflowDir>/bootstrap/report.md",
        "one PR",
        "never merges",
        "multi-select",
        "`bootstrap.prs`",
        *(f"`{key}`" for key in ConfigProposal.KEYS),
        LINE,
    ):
        assert needle in section, needle


def test_the_readme_config_and_maintenance_paragraphs_cover_three_kinds():
    config = _flat(_section(README, "## Configuration"))
    for needle in ('`{"prs": 30}`', "`models.bootstrap`", '"firstAfter": 3'):
        assert needle in config, needle
    sessions = _flat(_section(README, "### Maintenance sessions"))
    assert "Three kinds of session" in sessions
    assert "Two kinds of session" not in README
    assert "`/ticket-init`" in sessions
    assert "`retro.firstAfter`" in _flat(_section(README, "### Retrospective"))


def test_the_history_entry_names_a_month_and_the_decisions():
    history = _flat(_section(HISTORY.read_text(encoding="utf-8"), "### Cold-start bootstrap (December 2026)"))
    for needle in ("`retro.firstAfter`", "PR", "`(bootstrap: ", "committed"):
        assert needle in history, needle


def test_claude_md_and_the_root_readme_name_the_bootstrap():
    for needle in ("`/ticket-init`", "`ticket-bootstrap`", "`guidance.py check --bootstrap`", "`retro.firstAfter`", "`bootstrap`"):
        assert needle in CLAUDE_MD, needle
    bullets = [line for line in _section(ROOT_README, "### Gated Dev Workflow: from ticket to pull request").splitlines() if line.startswith("- ")]
    assert any("`/ticket-init`" in line for line in bullets)


def test_plugin_json_and_catalog_name_the_bootstrap_and_agree():
    plugin = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    catalog = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    entry = next(p for p in catalog["plugins"] if p["name"] == plugin["name"])
    assert entry["description"] == plugin["description"]
    assert entry["version"] == plugin["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", plugin["version"])
    assert "/ticket-init" in plugin["description"]
    assert "retro.firstAfter" in plugin["description"]


def test_the_new_text_uses_neutral_keys():
    for name, text in {"README.md": README, "maintenance.md": MAINTENANCE, "guidance.md": GUIDANCE, "config.md": CONFIG, "flow.md": FLOW}.items():
        for key in re.findall(r"\b[A-Z]{2,}-\d+\b", text):
            assert key.rsplit("-", 1)[0] in {"PROJ", "EXP", "GH", "UTF", "ISO", "SHA"}, (name, key)
