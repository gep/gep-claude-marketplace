"""The GitHub tracker in the reference docs (`config.md`, `pipeline-spec.md`, `modes.md`), the README, the design history and the manifests."""

import json
import re
from pathlib import Path

from gd_testkit import GD, HISTORY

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
README = MarkdownDoc(GD / "README.md")
PLUGIN = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
CATALOG = json.loads((GD.parents[1] / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))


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
    for needle in ('"type": "github"', '"host": "github.com"', '"repo": "owner/repo"'):
        assert needle in PIPELINE.text, needle


def test_pipeline_spec_not_in_this_version():
    section = PIPELINE.text.split("## 8. Not in this version", 1)[1].split("\n## ", 1)[0]
    assert "Trackers other than Jira and GitHub." in section
    assert "Picking the next ticket from a tracker" not in section


def test_modes_links_both_tracker_references():
    line = next(part for part in MODES.text.split("\n- ") if part.startswith("Stage agents stay file-based"))
    assert "[jira.md](jira.md)" in line and "[github.md](github.md)" in line


def test_readme_has_a_github_section_after_the_jira_one():
    headings = re.findall(r"^## (.+)$", README.text, re.MULTILINE)
    assert headings.index("GitHub issues") == headings.index("Jira") + 1
    section = README.flat(README.section("GitHub issues"))
    for needle in ('{ "tracker": { "type": "github" } }', "`gh`", "`GH-<n>`", "`Closes #<n>`", "`Pipeline:`",
                   "`statuses`", "`startFrom`", "`assign`", "`comments`", "`baseFromParent`"):  # fmt: skip
        assert needle in section, needle


def test_readme_github_section_states_the_limits_of_native_statuses():
    section = README.flat(README.section("GitHub issues"))
    for needle in ("public preview", "silently ignores", "where statuses are unavailable", "read back", "a warning"):
        assert needle in section, needle


def test_readme_github_section_says_whose_text_reaches_the_agents():
    section = README.flat(README.section("GitHub issues"))
    assert "Only comments of repository owners, members and collaborators are copied" in section
    assert "named with their title only when such a person of this repository opened them" in section
    assert "runs an issue by any author" in section


def test_readme_documents_the_github_flow_and_its_author_rule():
    section = README.section("Running a whole parent")
    part = section.split("**GitHub flow.**", 1)[1]
    for needle in ("/ticket-flow GH-12", "/ticket-flow milestone:", "/ticket-flow label:"):
        assert needle in part, needle
    text = README.flat(part)
    assert "only issues opened by a repository owner, member or collaborator" in text
    assert "`autoApprovePlan`" in text and "`/ticket GH-<n>`" in text


def test_the_design_history_records_the_github_tracker_without_a_version():
    found = re.search(r"^### GitHub tracker \(December 2026\)\n(.*?)(?=^### |^## |\Z)", HISTORY.read_text(encoding="utf-8"), re.DOTALL | re.MULTILINE)
    assert found
    notes = README.flat(found.group(1))
    for needle in ("Native status only", "Native relations only", "Three flow sets", "Trusted comments",
                   "Trusted titles of related issues", "Trusted authors", "Accepted feedback in the flow", "are code",
                   "manual acceptance"):  # fmt: skip
        assert needle in notes, needle


def test_config_readme_and_history_name_both_feedback_labels():
    history = HISTORY.read_text(encoding="utf-8").split("### GitHub tracker (December 2026)", 1)[1].split("\n### ", 1)[0]
    texts = {
        "config.md": CONFIG.flat(CONFIG.section("Tracker: GitHub")),
        "README.md": README.flat(README.section("Running a whole parent").split("**GitHub flow.**", 1)[1]),
        "history.md": README.flat(history),
    }
    for name, text in texts.items():
        assert "`plugin-feedback`" in text and "`accepted`" in text, name
    assert "no config key turns that off" in texts["config.md"]


def test_manifests_name_github_issues_and_the_flow_sets():
    entry = next(p for p in CATALOG["plugins"] if p["name"] == PLUGIN["name"])
    assert entry["description"] == PLUGIN["description"]
    for needle in ("GitHub issues", "parent issue, a milestone or a label"):
        assert needle in PLUGIN["description"], needle
    assert "github" in PLUGIN["keywords"]
