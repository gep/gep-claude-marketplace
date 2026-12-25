"""The documentation of the retrospective and the release metadata of the plugin."""

import json
import re

import pytest

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.plugin_note import PluginNote
from gated_dev.guidance.plugin_notes import PluginNotes
from gated_dev.guidance.retro_check import RetroCheck
from gd_testkit import GD, HISTORY
from gd_testkit.release_notes import ReleaseNotes

REPO = GD.parents[1]
README = (GD / "README.md").read_text(encoding="utf-8")
HISTORY_TEXT = HISTORY.read_text(encoding="utf-8")
REFERENCES = GD / "skills" / "ticket" / "references"
MAINTENANCE = (REFERENCES / "maintenance.md").read_text(encoding="utf-8")
GUIDANCE = (REFERENCES / "guidance.md").read_text(encoding="utf-8")
CONFIG = (REFERENCES / "config.md").read_text(encoding="utf-8")
CLAUDE_MD = (REPO / "CLAUDE.md").read_text(encoding="utf-8")
NOTES = ReleaseNotes(HISTORY_TEXT, json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"])
DOCS = {"README.md": README, "history.md": HISTORY_TEXT, "maintenance.md": MAINTENANCE, "guidance.md": GUIDANCE, "config.md": CONFIG}


def test_the_readme_documents_the_retrospective():
    for needle in ("/ticket-retro", "git revert", "retro.enabled", "retro.autoApply", "--dry-run", "--force"):
        assert needle in README, needle
    assert "| `gated-dev-simple-workflow:ticket-retrospective` |" in README
    assert "### Retrospective" in README
    assert NOTES.reached("Retrospective")


def test_the_readme_documents_the_richer_run_record():
    for needle in ("run_record.py outcome", "retro.outcomeDays", "## Guidance applied", "guidance.applied"):
        assert needle in README, needle
    assert NOTES.reached("Richer run record")
    assert NOTES.names_an_earlier_release("(until ")
    assert '"outcomeDays": 14' in README


def test_claude_md_describes_the_richer_run_record():
    assert "## Guidance applied" in CLAUDE_MD
    assert "run_record.py outcome" in CLAUDE_MD
    assert "retro.outcomeDays" in CLAUDE_MD
    assert "reader accepts 1 and 2" in CLAUDE_MD


def test_the_readme_no_longer_says_the_maintenance_sessions_have_no_logic():
    for text in (README, HISTORY_TEXT):
        assert "none of their own\nlogic" not in text
        assert "later kinds" not in text.lower()


def test_guidance_reference_describes_how_the_retrospective_writes_guidance():
    assert "Nothing in the pipeline writes guidance automatically yet" not in GUIDANCE
    assert "--retro" in GUIDANCE
    assert "--corpus" in GUIDANCE
    assert "--report" in GUIDANCE
    assert "Stage agents never write guidance" in GUIDANCE


def test_the_retro_check_texts_state_the_number_of_guidance_roles():
    count = {4: "four", 5: "five", 6: "six", 7: "seven"}[len(GuidanceRoles.ROLES)]
    phrase = f"the {count} guidance role files"
    row = next(line for line in GUIDANCE.splitlines() if line.startswith("| `changed outside the allowed paths`"))
    assert phrase in row
    assert phrase in " ".join(RetroCheck.__doc__.split())


def test_config_reference_says_what_auto_apply_does():
    row = next(line for line in CONFIG.splitlines() if line.startswith("| `retro.autoApply`"))
    assert "only stored" not in row
    assert "merge commit" in row
    assert "PR" in row
    assert "neither trigger" in CONFIG


def test_config_reference_documents_retro_outcome_days():
    row = next(line for line in CONFIG.splitlines() if line.startswith("| `retro.outcomeDays`"))
    assert row.split("|")[2].strip() == "`14`"
    assert "run_record.py outcome" in row
    assert "positive integer" in row
    assert CONFIG.count('"outcomeDays": 14') >= 2  # both JSON snippets with `retro`


def test_maintenance_reference_documents_the_retrospective_session():
    assert "--fetch" in MAINTENANCE
    assert "Maint-Merge" in MAINTENANCE
    assert "docs/workflow/retro/retro-1.md" in MAINTENANCE
    assert "`/ticket-retro`" in MAINTENANCE
    assert "arrive with later releases" not in MAINTENANCE
    assert "Later releases wire this into the skills" not in MAINTENANCE


def test_claude_md_lists_the_retrospective():
    assert "ticket-retro" in CLAUDE_MD
    assert "ticket-retrospective" in CLAUDE_MD
    assert "retro-<n>.md" in CLAUDE_MD


def test_docs_use_neutral_ticket_keys():
    for name, text in DOCS.items():
        for key in re.findall(r"\b[A-Z]{2,}-\d+\b", text):
            assert key.rsplit("-", 1)[0] in {"PROJ", "EXP", "UTF", "ISO", "SHA", "GH"}, (name, key)


def test_plugin_json_and_catalog_agree_on_the_release():
    plugin = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    catalog = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    entry = next(p for p in catalog["plugins"] if p["name"] == plugin["name"])
    assert re.fullmatch(r"\d+\.\d+\.\d+", plugin["version"])
    assert entry["version"] == plugin["version"]
    assert entry["description"] == plugin["description"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", catalog["metadata"]["version"])
    assert "stage times" in plugin["description"]
    assert "after the merge" in plugin["description"]
    assert "Commits a small run record (run.json) per finished ticket for later retrospectives." not in plugin["description"]
    assert "/ticket-retro" in plugin["description"]
    assert ".gep-sw-venv" in plugin["description"]
    assert "scripts/bootstrap.sh" in plugin["description"]
    assert "Provides the base of maintenance sessions for the retrospective" not in plugin["description"]


PLUGIN_SECTION = f"## {PluginNotes.SECTION}"
NOTE_REASONS = (
    "not a readable UTF-8 file",
    f"missing section: {PLUGIN_SECTION}",
    "repeated section",
    "empty section",
    "None together with a note",
    "text outside a note",
    "note slug must be",
    "unknown area",
    "missing part",
    "empty part",
    "repeated part",
    "text outside the parts of the note",
    "too little evidence",
    "key not in the corpus",
)


def _between(text: str, start: str, end: str) -> str:
    assert f"\n{start}" in text, start
    return text.split(f"\n{start}", 1)[1].split(f"\n{end}", 1)[0]


def _writer() -> str:
    return _between(GUIDANCE, "## The retrospective writes guidance\n", "### `guidance.py check --retro`")


def _note_reasons() -> str:
    check = _between(GUIDANCE, "### `guidance.py check --retro`\n", "## The bootstrap writes guidance")
    return _between(check, "The report of the run", "A changed `<workflowDir>/config-proposals.json`")


PLUGIN_SECTION_PLACES = {
    "README.md": lambda: _between(README, "### Retrospective\n", "### "),
    "maintenance.md": lambda: _between(MAINTENANCE, "## Retrospective session\n", "## "),
    "guidance.md writer": lambda: _writer(),
    "guidance.md check": lambda: _note_reasons(),
    "CLAUDE.md": lambda: _between(CLAUDE_MD, "- Retrospective (", "- "),
    "history.md": lambda: _between(HISTORY_TEXT, "### Notes for the plugin (December 2026)\n", "### "),
}


@pytest.mark.parametrize("place", PLUGIN_SECTION_PLACES)
def test_the_documents_name_the_plugin_notes_section(place):
    assert PLUGIN_SECTION in PLUGIN_SECTION_PLACES[place]()


def test_the_maintenance_reference_lists_the_section_in_order_and_says_what_the_check_fails_on():
    session = " ".join(_between(MAINTENANCE, "## Retrospective session\n", "## ").split())
    order = ["`Notes for the CLAUDE.md review`", f"`{PluginNotes.SECTION}`", "`Not changed`"]
    assert [session.index(name) for name in order] == sorted(session.index(name) for name in order)
    check = session.split("3. **Check.**", 1)[1].split("4. **Record and commit.**", 1)[0]
    assert PLUGIN_SECTION in check


def test_the_guidance_reference_shows_the_format_of_a_note():
    writer = _writer()
    for label in PluginNote.ITEMS:
        assert f"- {label}: " in writer, label
    assert f"{PluginNote.EVIDENCE}: PROJ-1, PROJ-2" in writer
    for area in PluginNote.AREAS:
        assert f"`{area}`" in writer, area


@pytest.mark.parametrize("reason", NOTE_REASONS)
def test_the_guidance_reference_names_every_reason_of_the_section_check(reason):
    assert f"`{reason}`" in _note_reasons()


def test_the_guidance_reference_says_what_the_section_check_does_not_read():
    flat = " ".join(_note_reasons().split())
    assert "form only" in flat
    assert "a project name, ticket key, path or quote" in flat
