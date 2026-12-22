"""The GitHub tracker in the reference docs (`config.md`, `pipeline-spec.md`, `modes.md`)."""

import re
from pathlib import Path

from gd_testkit import GD

REFERENCES = GD / "skills" / "ticket" / "references"


class MarkdownDoc:
    """One Markdown file: its table rows and its `## ` sections."""

    def __init__(self, path: Path) -> None:
        self.text = path.read_text(encoding="utf-8")

    def row(self, start: str, within: str | None = None) -> str:
        text = self.text if within is None else self.section(within)
        found = next((line for line in text.splitlines() if line.startswith(start)), None)
        assert found, start
        return found

    def section(self, heading: str) -> str:
        found = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", self.text, re.DOTALL | re.MULTILINE)
        assert found, heading
        return found.group(1)

    def flat(self, text: str | None = None) -> str:
        """The text on one line, so a sentence may wrap anywhere."""
        return " ".join((self.text if text is None else text).split())


CONFIG = MarkdownDoc(REFERENCES / "config.md")
PIPELINE = MarkdownDoc(REFERENCES / "pipeline-spec.md")
MODES = MarkdownDoc(REFERENCES / "modes.md")


def test_config_has_a_github_section_after_the_jira_one():
    headings = re.findall(r"^## (.+)$", CONFIG.text, re.MULTILINE)
    assert headings.index("Tracker: GitHub") == headings.index("Tracker: Jira") + 1
    section = CONFIG.section("Tracker: GitHub")
    assert '"type": "github"' in section
    assert "[github.md](github.md)" in section


def test_config_github_keys_and_defaults():
    heading = "Tracker: GitHub"
    assert "`github`" in CONFIG.row("| `type`", heading)
    statuses = CONFIG.row("| `statuses.inProgress`", heading)
    for needle in ("`In progress`", "`In review`", "`Done`", "`inReview: null`"):
        assert needle in statuses, needle
    start_from = CONFIG.row("| `startFrom`", heading)
    for needle in ("`backlog`", "`planned`", "`Draft`", "no status"):
        assert needle in start_from, needle
    for key in ("assign", "comments", "baseFromParent"):
        CONFIG.row(f"| `{key}`", heading)
    assert not re.search(r"^\| `site`", CONFIG.section(heading), re.MULTILINE)


def test_config_github_section_states_the_limits_of_native_statuses():
    text = CONFIG.flat(CONFIG.section("Tracker: GitHub"))
    for needle in ("no `site` key", "public preview", "silently ignores", "read back", "`tracker` warning", "`gh`", r"`^GH-\d+$`",
                   "`## intake`"):  # fmt: skip
        assert needle in text, needle


def test_config_names_the_flow_sets_and_the_trusted_author_rule():
    text = CONFIG.flat(CONFIG.section("Tracker: GitHub"))
    for needle in ("`GH-<n>`", "`milestone:<title>`", "`label:<name>`", "owner, member or collaborator", "`/ticket GH-<n>`"):
        assert needle in text, needle


def test_config_key_table_covers_both_trackers():
    key_pattern = CONFIG.row("| `keyPattern`")
    assert r"`^[A-Z][A-Z0-9]*-\d+$`" in key_pattern and r"`^GH-\d+$`" in key_pattern
    tracker = CONFIG.row("| `tracker`")
    assert "(#tracker-jira)" in tracker and "(#tracker-github)" in tracker
    assert "Only Jira" not in CONFIG.text
    flow = CONFIG.row("| `flow`")
    for needle in ("Jira parent", "milestone", "label"):
        assert needle in flow, needle
    assert "(#tracker-github)" in CONFIG.row("| `type`", "Tracker: Jira")


def test_config_flow_section_keeps_jql_to_jira():
    intro = CONFIG.flat(CONFIG.section("Flow").split("```", 1)[0])
    for needle in ("GitHub", "`milestone:<title>`", "`label:<name>`"):
        assert needle in intro, needle
    row = CONFIG.row("| `jql`", "Flow")
    assert "Jira flow only" in row
    assert "GitHub" in row and "config error" in row


def test_config_ticket_file_can_come_from_github():
    section = CONFIG.section("The ticket file")
    for needle in ("`tracker: github`", "`labels`"):
        assert needle in section, needle
    assert "Jira or GitHub" in CONFIG.row("| `ticket.md` |", "Files per ticket")


def test_pipeline_spec_tracker_principle_and_authorisation():
    assert "Jira or GitHub" in PIPELINE.row("| Files between stages |")
    authorisation = PIPELINE.flat().split("With a `tracker`, `/ticket <KEY>` itself authorises", 1)[1].split("## 4.", 1)[0]
    for needle in ("`jira.md`", "`github.md`", "closing the issue after the merge"):
        assert needle in authorisation, needle


def test_pipeline_spec_tracker_table_and_state():
    text = PIPELINE.flat()
    assert "details in `jira.md` or `github.md`" in text
    assert "close" in PIPELINE.row("| `merged` | merge cleanup")
    for needle in ('"type": "github"', '"repo": "owner/repo"'):
        assert needle in PIPELINE.text, needle


def test_pipeline_spec_not_in_this_version():
    section = PIPELINE.text.split("## 8. Not in this version", 1)[1].split("\n## ", 1)[0]
    assert "Trackers other than Jira and GitHub." in section
    assert "Picking the next ticket from a tracker" not in section


def test_modes_links_both_tracker_references():
    line = next(part for part in MODES.text.split("\n- ") if part.startswith("Stage agents stay file-based"))
    assert "[jira.md](jira.md)" in line and "[github.md](github.md)" in line
