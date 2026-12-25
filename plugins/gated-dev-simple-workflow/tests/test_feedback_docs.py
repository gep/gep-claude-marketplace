"""The documentation of the plugin feedback: the README lists exactly the fields that are sent, the documents name the feature."""

import json
import re
import shlex
from pathlib import Path

import pytest

from gated_dev.feedback.feedback_cli import FeedbackCli
from gated_dev.feedback.feedback_issue import FeedbackIssue
from gated_dev.guidance.plugin_note import PluginNote
from gated_dev.hygiene.scanned_text import ScannedText
from gated_dev.launch.plugin_feedback_config import PluginFeedbackConfig
from gated_dev.maint.maint_log import MaintLog
from gd_testkit import GD, HISTORY

REPO = GD.parents[1]
SENTENCE = "Can offer the retrospective's notes about the plugin as issues in its repository (off by default; you approve each text)."
SUBSECTION = "### Sending notes of the retrospective"


class FeedbackDocs:
    """The documents that describe the feedback, and their parts."""

    REFERENCES = GD / "skills" / "ticket" / "references"
    SHIPPED = (
        GD / "README.md",
        *sorted(GD.glob("skills/**/*.md")),
        *sorted(GD.glob("agents/*.md")),
        REPO / "CLAUDE.md",
    )

    def __init__(self) -> None:
        self.readme = (GD / "README.md").read_text(encoding="utf-8")
        self.config = (self.REFERENCES / "config.md").read_text(encoding="utf-8")
        self.maintenance = (self.REFERENCES / "maintenance.md").read_text(encoding="utf-8")
        self.guidance = (self.REFERENCES / "guidance.md").read_text(encoding="utf-8")
        self.claude_md = (REPO / "CLAUDE.md").read_text(encoding="utf-8")

    def section(self, text: str, heading: str) -> str:
        """The body under the heading line `heading`, up to the next heading of its level or a higher one."""
        level = len(heading) - len(heading.lstrip("#"))
        match = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{1,{level}}} |\Z)", text, re.DOTALL | re.MULTILINE)
        assert match, heading
        return match.group(1)

    def writer(self) -> str:
        """What the guidance reference says the retrospective writes. Its example holds `##` headings, so `section` stops early."""
        return self.guidance.split("\n## The retrospective writes guidance\n", 1)[1].split("\n### `guidance.py check --retro`", 1)[0]

    def flat(self, text: str) -> str:
        return " ".join(text.split())

    def table(self) -> list[list[str]]:
        """The cells of the one table of the README subsection, header first, without the separator row."""
        tables = re.findall(r"(?:^\|.*\n)+", self.section(self.readme, SUBSECTION), re.MULTILINE)
        assert len(tables) == 1
        header, _, *rows = tables[0].splitlines()
        return [[cell.strip() for cell in line.strip("|").split("|")] for line in (header, *rows)]


DOCS = FeedbackDocs()


def test_the_readme_table_lists_every_field_that_is_sent():
    header, *rows = DOCS.table()

    assert header == ["Field", "New issue", "Comment"]
    assert [row[0] for row in rows] == [f"`{name}`" for name in ("Title", *FeedbackIssue.FIELDS, "Label")]
    assert [row[1] for row in rows] == ["yes"] * len(rows)
    assert {row[2] for row in rows} == {"yes", "no"}
    assert [row[0] for row in rows if row[2] == "yes"] == [f"`{name}`" for name in FeedbackIssue.COMMENT_FIELDS]


def test_the_readme_says_how_it_works_and_what_it_does_not_read():
    section = DOCS.flat(DOCS.section(DOCS.readme, SUBSECTION))

    for needle in (
        "Off by default",
        "`pluginFeedback.enabled`",
        "`pluginFeedback.repo`",
        "`Evidence:`",
        "What the check does not read",
        "`billingService`",
        "`@mention`",
        "**Send** · **Skip this note** · **Turn feedback off**",
        "`/ticket-retro --feedback`",
        "one warning",
        "public",
        f"`{FeedbackIssue.LABEL}`",
        "triage",
        FeedbackIssue.TITLE.format(area="<area>", pattern="<pattern>"),
    ):
        assert needle in section, needle


def test_the_readme_example_turns_the_feedback_on():
    example = json.loads(re.search(r"```json\n(.*?)```", DOCS.section(DOCS.readme, SUBSECTION), re.DOTALL).group(1))

    assert PluginFeedbackConfig(example["pluginFeedback"], Path("config.json")).checked() == {"enabled": True, "repo": None}


def test_the_readme_names_the_feedback_in_its_other_places():
    rows = [line for line in DOCS.readme.splitlines() if line.startswith("| ")]
    assert any("`scripts/feedback.py`" in line for line in rows)
    assert "`pluginFeedback`" in DOCS.section(DOCS.readme, "## Configuration")
    retrospective = DOCS.section(DOCS.readme, "### Retrospective")
    assert "/ticket-retro --feedback" in retrospective
    assert "(#sending-notes-of-the-retrospective)" in retrospective


def test_the_config_reference_documents_the_key():
    example = re.search(r"```json\n(\{\n.*?\n\})\n```", DOCS.config, re.DOTALL).group(1)
    assert json.loads(example)["pluginFeedback"] == PluginFeedbackConfig.DEFAULTS
    row = next(line for line in DOCS.config.splitlines() if line.startswith("| `pluginFeedback` |"))
    assert '"enabled": false, "repo": null' in row
    section = DOCS.section(DOCS.config, "## Plugin feedback")
    for key in PluginFeedbackConfig.DEFAULTS:
        assert f"| `{key}` |" in section, key
    assert "<owner>/<name>" in section
    assert "marketplace" in section
    assert "`pluginFeedback`" in DOCS.config.split("New options:", 1)[1].split("\n\n", 1)[0]


def test_the_maintenance_reference_documents_the_step_and_the_session():
    session = DOCS.section(DOCS.maintenance, "## Retrospective session")

    assert "`/ticket-retro [--status] [--force] [--dry-run] [--feedback]`" in DOCS.flat(session)
    check = session.split("3. **Check.**", 1)[1].split("4. **Record and commit.**", 1)[0]
    assert "**Plugin feedback**" in check
    pending = DOCS.flat(DOCS.section(DOCS.maintenance, "### Pending feedback (`--feedback`)"))
    for needle in ("maint/feedback-<date>", "docs(retro): record sent plugin feedback", "Maint-Merge: feedback-<date>", "retro.autoApply"):
        assert needle in pending, needle


def test_the_maintenance_reference_shows_the_log_entry():
    log = DOCS.section(DOCS.maintenance, "## The committed log")
    example = re.search(r"```json\n(.*?)```", log, re.DOTALL).group(1)

    assert MaintLog(example, source="example").feedback()
    assert "maint/feedback-*" in DOCS.flat(log)
    assert "`feedback.py send`" in DOCS.flat(log)


def test_the_maintenance_reference_lists_commands_that_parse():
    section = DOCS.section(DOCS.maintenance, "### `feedback.py`")
    rows = re.findall(r"^\| `((?:offer|send|off)\b[^`]*)` \|", section, re.MULTILINE)

    def unused(*_args, **_kwargs):
        raise AssertionError("parse_args runs nothing")

    cli = FeedbackCli(env={}, run=unused, gh_run=unused, now=unused, user=unused, host=unused, out=unused, err=unused)
    assert {row.split()[0] for row in rows} == set(FeedbackCli.COMMANDS)
    for row in rows:
        command = row.replace("\\|", "|").replace("SHA256", "0" * 64)
        command = re.sub(r"\((--report PATH) \| --pending\)", r"\1", command)
        command = re.sub(r"\[[^\]]*\]", "", command)
        assert cli.parse_args(shlex.split(command))["command"] == row.split()[0]


@pytest.mark.parametrize(
    "text",
    [
        DOCS.writer(),
        next(line for line in DOCS.claude_md.splitlines() if line.startswith("- Plugin feedback (")),
        DOCS.section(HISTORY.read_text(encoding="utf-8"), "### Plugin feedback issues (December 2026)"),
    ],
    ids=["guidance.md", "CLAUDE.md", "history.md"],
)
def test_the_documents_name_the_feature(text):
    assert "pluginFeedback" in text


def test_claude_md_names_the_step_the_flag_and_the_missing_label():
    retrospective = next(line for line in DOCS.claude_md.splitlines() if line.startswith("- Retrospective ("))
    assert "[--feedback]" in retrospective
    assert "6b" in retrospective
    triage = DOCS.flat(DOCS.section(DOCS.claude_md, "## Feedback issues (binding)"))
    assert "adds a missing `plugin-feedback` label at triage" in triage


@pytest.mark.parametrize("path", DOCS.SHIPPED, ids=lambda path: str(path.relative_to(REPO)))
def test_no_shipped_document_says_that_nothing_sends_the_notes(path):
    text = DOCS.flat("\n".join(line for _, line in ScannedText(path.read_text(encoding="utf-8")).lines()))
    assert not re.search(r"no step that sends|nothing sends|nothing is sent anywhere", text, re.IGNORECASE)


def test_the_guidance_reference_keeps_what_the_form_check_reads():
    writer = DOCS.flat(DOCS.writer())

    assert "reads the form only" in writer
    assert f"the `{PluginNote.EVIDENCE}:` line is never sent" in writer


def test_both_descriptions_name_the_feature():
    manifest = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    catalog = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    entry = next(plugin for plugin in catalog["plugins"] if plugin["name"] == manifest["name"])
    assert SENTENCE in manifest["description"]
    assert entry["description"] == manifest["description"]
