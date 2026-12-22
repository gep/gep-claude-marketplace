"""The documentation of telemetry: the README lists exactly the fields that can leave the machine."""

import json
import re
import shlex
from pathlib import Path

import pytest

from gated_dev.launch.telemetry_config import TelemetryConfig
from gated_dev.run_record.run_record_cli import RunRecordCli
from gated_dev.telemetry.install_id import InstallId
from gated_dev.telemetry.maint_event import MaintEvent
from gated_dev.telemetry.run_event import RunEvent
from gd_testkit import GD, HISTORY

REPO = GD.parents[1]
REFERENCES = GD / "skills" / "ticket" / "references"
README = (GD / "README.md").read_text(encoding="utf-8")
CONFIG = (REFERENCES / "config.md").read_text(encoding="utf-8")
PIPELINE_SPEC = (REFERENCES / "pipeline-spec.md").read_text(encoding="utf-8")
MAINTENANCE = (REFERENCES / "maintenance.md").read_text(encoding="utf-8")
CLAUDE_MD = (REPO / "CLAUDE.md").read_text(encoding="utf-8")
EVENTS = (RunEvent, MaintEvent)
SENTENCE = "Optional anonymous telemetry, off by default, to a collector you configure."
CODE = re.compile(r"`([^`]*)`")


def _section(text: str, heading: str) -> str:
    """The body under the heading line `heading`, up to the next heading of its level or a higher one."""
    level = len(heading) - len(heading.lstrip("#"))
    match = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{1,{level}}} |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _telemetry() -> str:
    return _section(README, "### Telemetry")


def _event_section(event) -> str:
    """The `####` part of the README's Telemetry section whose heading names the event."""
    parts = [part for part in re.split(r"^#### ", _telemetry(), flags=re.MULTILINE)[1:] if f"`{event.NAME}`" in part.split("\n", 1)[0]]
    assert len(parts) == 1, event.NAME
    return parts[0]


def _first_cells(text: str) -> list[str]:
    """The first column of the one table in `text`, without its header and separator rows."""
    tables = re.findall(r"(?:^\|.*\n)+", text, re.MULTILINE)
    assert len(tables) == 1
    return [line.split("|")[1].strip() for line in tables[0].splitlines()[2:]]


@pytest.mark.parametrize("event", EVENTS, ids=lambda event: event.NAME)
def test_the_readme_table_lists_exactly_the_allowed_fields(event):
    listed = [name for cell in _first_cells(_event_section(event)) for name in CODE.findall(cell)]
    assert sorted(set(listed) - set(event.FIELDS)) == [], "listed, but never sent"
    assert sorted(set(event.FIELDS) - set(listed)) == [], "sent, but not listed"
    assert len(listed) == len(set(listed)), "listed twice"


@pytest.mark.parametrize("event", EVENTS, ids=lambda event: event.NAME)
def test_the_first_column_holds_only_literal_field_names(event):
    for cell in _first_cells(_event_section(event)):
        assert re.fullmatch(r"`[^`]+`(, `[^`]+`)*", cell), cell


def test_the_readme_has_one_table_per_event_and_no_other():
    assert len(re.findall(r"(?:^\|.*\n)+", _telemetry(), re.MULTILINE)) == len(EVENTS)


def test_the_readme_says_it_is_off_and_what_the_collector_sees():
    section = " ".join(_telemetry().split())
    for needle in ("off by default", "IP address", "`distinct_id`", "`api_key`", "$process_person_profile", "never sent"):
        assert needle in section, needle
    for event in EVENTS:
        assert f"`{event.NAME}`" in section, event.NAME
    assert f"{InstallId.FOLDER}/{InstallId.FILE}" in section
    for needle in ("2 seconds", "no retry", "redirect", "SSL_CERT_FILE"):
        assert needle in section, needle


def test_the_readme_example_turns_telemetry_on():
    example = json.loads(re.search(r"```json\n(.*?)```", _telemetry(), re.DOTALL).group(1))
    settings = TelemetryConfig(example["telemetry"], Path("config.json")).checked()
    assert settings["enabled"] is True
    assert settings["endpoint"].startswith("https://collector.example.com/")


def test_the_readme_dry_run_command_is_one_the_cli_accepts():
    found = re.search(r"run_record\.py (telemetry [^\n`]*--dry-run)", _telemetry())
    assert found
    opts = RunRecordCli.parse_args(shlex.split(found.group(1).replace("<KEY>", "PROJ-1")))
    assert (opts["command"], opts["key"], opts["dry_run"]) == ("telemetry", "PROJ-1", True)


def test_the_readme_names_telemetry_in_its_other_places():
    rows = {line.split("|")[1].strip(): line for line in README.splitlines() if line.startswith("| ")}
    for part in ("Run record (`scripts/run_record.py`)", "Maintenance CLI (`scripts/maint.py`)"):
        assert "telemetry" in rows[part], part
    assert "`telemetry`" in _section(README, "## Configuration")
    notes = _section(HISTORY.read_text(encoding="utf-8"), "### Telemetry (December 2026)")
    for needle in ("At most one attempt", "distinct_id", "daemon thread"):
        assert needle in notes, needle


def test_config_reference_documents_the_telemetry_key():
    example = re.search(r"```json\n(\{\n.*?\n\})\n```", CONFIG, re.DOTALL).group(1)
    assert json.loads(example)["telemetry"] == TelemetryConfig.DEFAULTS
    row = next(line for line in CONFIG.splitlines() if line.startswith("| `telemetry` |"))
    assert '"enabled": false' in row
    section = _section(CONFIG, "## Telemetry")
    for key in TelemetryConfig.DEFAULTS:
        assert f"`{key}`" in section, key
    assert "https" in section
    new_options = CONFIG.split("New options:", 1)[1].split("\n\n", 1)[0]
    assert "`telemetry`" in new_options


def test_pipeline_spec_documents_the_warning_and_the_command():
    state = _section(PIPELINE_SPEC, "## 7. State and resume")
    assert "telemetry" in re.search(r'"warnings": \[\{ "stage": "([^"]*)"', state).group(1)
    assert "run_record.py telemetry" in state
    assert "`run.json` is unchanged" in " ".join(state.split())


def test_maintenance_reference_documents_the_command_and_both_closes():
    assert next(line for line in MAINTENANCE.splitlines() if line.startswith("| `telemetry --kind K"))
    for heading in ("## The CLAUDE.md review", "## Retrospective session"):
        assert "`maint.py telemetry`" in _section(MAINTENANCE, heading), heading


def test_claude_md_names_the_telemetry_package():
    assert "scripts/gated_dev/telemetry/" in CLAUDE_MD
    assert "off by default" in next(line for line in CLAUDE_MD.splitlines() if "scripts/gated_dev/telemetry/" in line)


def test_both_descriptions_name_the_option():
    manifest = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    catalog = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    entry = next(plugin for plugin in catalog["plugins"] if plugin["name"] == manifest["name"])
    assert SENTENCE in manifest["description"]
    assert entry["description"] == manifest["description"]
