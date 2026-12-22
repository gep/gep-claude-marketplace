"""PR merge conflicts in the reference docs, the READMEs, CLAUDE.md and the descriptions."""

import json
import re

from gd_testkit import GD, HISTORY

REFERENCES = GD / "skills" / "ticket" / "references"
ROOT = GD.parents[1]
README = GD / "README.md"
OPTIONS = ("Take over manually", "Retry", "Leave the PR as it is")


class Doc:
    """One Markdown file and the parts of it the checks look at."""

    def __init__(self, path) -> None:
        self.text = path.read_text(encoding="utf-8")

    def section(self, heading: str, level: int = 2) -> str:
        marks = "#" * level
        match = re.search(rf"^{marks} {re.escape(heading)}[^\n]*\n(.*?)(?=\n#{{2,{level}}} |\Z)", self.text, re.DOTALL | re.MULTILINE)
        assert match, heading
        return match.group(1)

    def line(self, start: str) -> str:
        line = next((line for line in self.text.splitlines() if line.startswith(start)), None)
        assert line, start
        return line

    def json_blocks(self, part: str) -> list[str]:
        return re.findall(r"```json\n(.*?)```", part, re.DOTALL)


# references/config.md


def test_config_example_has_both_keys_with_their_defaults():
    doc = Doc(REFERENCES / "config.md")
    example = json.loads(doc.json_blocks(doc.text)[0])
    assert example["resolvePrConflicts"] is True
    assert example["maxConflictRounds"] == 5
    keys = list(example)
    assert keys[keys.index("autoResolveConflicts") + 1 :][:2] == ["resolvePrConflicts", "maxConflictRounds"]


def test_config_row_of_resolve_pr_conflicts():
    row = Doc(REFERENCES / "config.md").line("| `resolvePrConflicts` |")
    assert row.startswith("| `resolvePrConflicts` | `true` |")
    for needle in ("`false`", "when the watch starts", "when a conflict arrives", "`autoResolveConflicts`", "base branch", "reviews", "Must be a boolean", "9f"):
        assert needle in row, needle


def test_config_row_of_max_conflict_rounds():
    row = Doc(REFERENCES / "config.md").line("| `maxConflictRounds` |")
    assert row.startswith("| `maxConflictRounds` | `5` |")
    for needle in ("positive integer", "`null`", "`0`", 'not "off"', "`resolvePrConflicts: false`", "each time a conflict arrives", "`state.json`", *OPTIONS):
        assert needle in row, needle


def test_config_lost_watch_row_names_the_conflict_exception():
    row = Doc(REFERENCES / "config.md").line("| `lostWatchMinutes` |")
    for needle in ("`state.json`", "both older", "`asking`", "`manual`", "`resolving`", "`staleHours`"):
        assert needle in row, needle


# references/pipeline-spec.md


def test_pipeline_spec_interaction_points_cover_the_conflict():
    section = Doc(REFERENCES / "pipeline-spec.md").section("3. Human interaction points")
    row = next(line for line in section.splitlines() if line.startswith("| H2 |"))
    assert "of the PR" in row
    question = next(part for part in section.split("\n\n") if "**Leave the PR as it is**" in part)
    for needle in (*OPTIONS, "`autoApprovePlan`", "`maxConflictRounds`", "9f"):
        assert needle in question, needle
    approval = next(part for part in section.split("\n\n") if part.startswith("Approving the plan"))
    for needle in ("`resolvePrConflicts`", "ticket branch", "PR comment", "9f"):
        assert needle in approval, needle


def test_pipeline_spec_done_stage_handles_the_conflict_outcome():
    row = Doc(REFERENCES / "pipeline-spec.md").line("| done |")
    assert "conflict → resolved, back to the watch" in row


def test_pipeline_spec_follow_up_describes_the_resolution():
    section = Doc(REFERENCES / "pipeline-spec.md").section("5a. PR follow-up", level=3)
    for needle in (
        "`conflict`",
        "once per base head",
        "`resolvePrConflicts`",
        "`maxConflictRounds`",
        "light mode resolves without asking",
        "never a rebase",
        "`--no-conflicts`",
        "nothing is pushed",
    ):
        assert needle in section, needle


def test_pipeline_spec_state_has_pr_conflicts_and_the_resume_rule():
    doc = Doc(REFERENCES / "pipeline-spec.md")
    section = doc.section("7. State and resume")
    state = json.loads(doc.json_blocks(section)[0])
    assert list(state["prConflicts"]) == ["handledBaseHead", "rounds", "current"]
    assert list(state["prConflicts"]["rounds"][0]) == ["base", "baseHead", "commit", "paths", "at"]
    assert list(state["prConflicts"]["current"]) == ["status", "baseHead", "commit", "at"]
    writer = next(part for part in section.split("\n\n") if part.startswith("`prConflicts`"))
    for needle in ("only by the orchestrator", "watcher", "`/ticket-flow`"):
        assert needle in writer, needle
    resume = next(part for part in section.split("\n\n") if part.startswith("`--resume`"))
    for needle in ("`resolving`", "without a question", "developer's"):
        assert needle in resume, needle


# references/flow.md and modes.md


def test_flow_reference_names_the_lost_watch_exception_and_the_detached_run():
    doc = Doc(REFERENCES / "flow.md")
    row = doc.line("| `lost-watch` |")
    for needle in ("both older", "`prConflicts.current`", "`asking`", "`manual`", "`resolving`", "`flow.staleHours`"):
        assert needle in row, needle
    detached = next(line for line in doc.section("Flow state").splitlines() if "detached worktree" in line)
    assert "PR conflict resolution" in detached


def test_modes_say_conflict_resolution_is_the_same_in_every_mode():
    section = Doc(REFERENCES / "modes.md").section("2. What never changes")
    assert "PR conflict resolution" in section
    assert "light mode resolves without asking" in section


# The plugin README and its history, CLAUDE.md, the root README and the descriptions


def test_readme_component_table():
    doc = Doc(README)
    skill = doc.line("| `/ticket` skill |")
    assert "merge conflict" in skill
    assert "#after-the-pr-is-open" in skill
    assert "merge conflict" in doc.line("| PR watcher (`scripts/watch_pr.py`) |")


def test_readme_after_the_pr_opens_shows_the_conflict_in_the_diagram():
    section = Doc(README).section("After the PR opens", level=3)
    diagram = section.split("```mermaid\n")[1].split("```")[0]
    assert "else merge conflict" in diagram
    assert "W-->>O: conflict" in diagram
    assert "push the ticket branch" in diagram


def test_readme_after_the_pr_is_open_explains_the_resolution():
    section = Doc(README).section("After the PR is open", level=3)
    bullet = re.search(r"^- \*\*Merge conflict\*\*.*?(?=\n- \*\*|\n\n)", section, re.DOTALL | re.MULTILINE)
    assert bullet
    words = " ".join(bullet.group(0).split())
    for needle in (
        "never a rebase",
        "plain push",
        "verification",
        "light mode",
        "`maxConflictRounds`",
        "(5 by default)",
        *OPTIONS,
        "`resolvePrConflicts: false`",
    ):
        assert needle in words, needle


def test_readme_state_and_configuration_name_the_field_and_both_keys():
    doc = Doc(README)
    assert "`prConflicts`" in doc.section("Ticket files and run state")
    configuration = doc.section("Configuration")
    for needle in ("`resolvePrConflicts`", "`true` by default", "`maxConflictRounds`", "`5` by default"):
        assert needle in configuration, needle


def test_history_records_the_decisions():
    section = Doc(HISTORY).section("PR conflict resolution (December 2026)", level=3)
    words = " ".join(section.split())
    for needle in (
        "On by default",
        "a person still reviews the PR",
        "Two keys",
        "`autoResolveConflicts`",
        "5",
        "`maxConflictRounds`",
        "Light mode",
        "detached HEAD",
        "`reset`",
        "`/ticket-flow`",
    ):
        assert needle in words, needle


def test_claude_md_describes_the_resolution():
    doc = Doc(ROOT / "CLAUDE.md")
    assert "merge conflict" in doc.line("- `skills/ticket/SKILL.md` is the orchestrator:")
    plan = doc.line("- Plan approval is always a stop point;")
    for needle in ("merge conflict", "`resolvePrConflicts`", "`maxConflictRounds`"):
        assert needle in plan, needle


def test_root_readme_names_it_where_it_describes_the_watch():
    words = " ".join(Doc(ROOT / "README.md").text.split())
    watching = words.split("watching the PR:")[1].split("removes the worktree")[0]
    assert "merge conflicts" in watching


def test_descriptions_name_it_and_stay_equal():
    catalog = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    manifest = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    entry = next(plugin for plugin in catalog["plugins"] if plugin["name"] == manifest["name"])
    assert entry["description"] == manifest["description"]
    assert "(--address-review), resolves its merge conflicts with the base branch (on by default)" in manifest["description"]
