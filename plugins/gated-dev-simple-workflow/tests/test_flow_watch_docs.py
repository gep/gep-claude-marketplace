"""Watching the ticket source: the /ticket-flow driver, /ticket (where the ticket file is read), the references and the README."""

import json
import re
from pathlib import Path

import pytest

from gated_dev.flow.flow_cli import FlowCli
from gd_testkit import GD, HISTORY

FLOW = GD / "skills" / "ticket-flow" / "SKILL.md"
TICKET = GD / "skills" / "ticket" / "SKILL.md"
REFERENCES = GD / "skills" / "ticket" / "references"


class MarkdownText:
    """One Markdown file: its lines, `## ` sections, numbered steps and `- ` bullets."""

    def __init__(self, path: Path) -> None:
        self.text = path.read_text(encoding="utf-8")

    def line(self, start: str, within: str | None = None) -> str:
        text = self.text if within is None else self.section(within)
        found = next((line for line in text.splitlines() if line.startswith(start)), None)
        assert found, start
        return found

    def section(self, heading: str) -> str:
        found = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", self.text, re.DOTALL | re.MULTILINE)
        assert found, heading
        return found.group(1)

    def step(self, section: str, number: int) -> str:
        found = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", self.section(section), re.DOTALL | re.MULTILINE)
        assert found, number
        return found.group(1)


DRIVER = MarkdownText(FLOW)
RUN = MarkdownText(TICKET)
REFERENCE = MarkdownText(REFERENCES / "flow.md")
CONFIG = MarkdownText(REFERENCES / "config.md")
README = MarkdownText(GD / "README.md")
ORIGIN_SHOW = "git -C <root> show 'origin/<tickets-base>:<ticketsDir>/<KEY>/ticket.md'"


def test_the_description_and_usage_name_watch():
    description = DRIVER.line("description:")
    assert "--watch" in description
    assert ": " not in description.removeprefix("description: "), "a colon and space would break the YAML frontmatter"
    assert "[--watch]" in DRIVER.line("Usage:")


def test_watching_is_defined_once():
    text = DRIVER.text
    assert text.count("**Watching is on**") == 1
    definition = DRIVER.line("**Watching is on**")
    for needle in ("`--watch`", "`flow.watchNew: true`", "this run only", "not stored"):
        assert needle in definition, needle


def test_the_files_source_includes_origin_and_never_updates_the_checkout():
    source = DRIVER.line("- **Files (default, no `tracker`).**")
    for needle in ("of the main checkout, plus those only on `origin/<base>`", "never updated", "`git fetch`"):
        assert needle in source, needle


def test_an_empty_set_stops_only_without_watching():
    step = DRIVER.step("1. Start", 3)
    for needle in ("An empty set (file or GitHub) stops only with watching off", "`--once`", "`--dry-run`", "An error still stops"):
        assert needle in step, needle
    stops = DRIVER.section("4. Stop points")
    for needle in ("watching off", "`--once`", "`--dry-run`"):
        assert needle in stops, needle


def test_the_end_condition():
    step = DRIVER.step("1. Start", 8)
    assert step.startswith("End condition")
    for needle in ("With `--once`, print the report and end", "watching off", "watching on", "section 6", "section 3"):
        assert needle in step, needle
    assert step.index("`--once`") < step.index("watching off") < step.index("watching on") < step.index("Otherwise")


def test_the_pick_reads_origin_only_tickets():
    step = DRIVER.step("2. Pick", 1)
    for needle in ("`originFile`", "`git -C <root> show '<originFile>'`", "`candidates` fetches", "not fatal"):
        assert needle in step, needle


def test_the_wait_gets_the_watch_flag_and_names_the_order():
    wait = DRIVER.section("3. Wait")
    assert "wait --parent 'PARENT' [--watch]`" in wait
    order = DRIVER.line("Of several outcomes", within="3. Wait")
    names = ("`slot-free`", "`lost-watch`", "`merged-orphan`", "`stale`", "`new-ready`", "`idle-check`", "`idle`")
    positions = [order.index(name) for name in names]
    assert positions == sorted(positions)


@pytest.mark.parametrize(
    ("outcome", "needles"),
    [
        ("new-ready", ("not seen before", "pick of section 2 as for `slot-free`", "section 1 step 8")),
        (
            "idle-check",
            ("Jira", "candidate query", "`--candidate KEY`", "hard filter", "not in the flow state, `foreign` or `seen`",
             "while slots are free", "`pass`", "section 1 step 8", "not recorded", "Print nothing when nothing changed"),
        ),
        ("idle", ("nothing runs or is in review", "one pick", "watching off", "final report", "watching on", "notify", "wait again")),
    ],
)  # fmt: skip
def test_the_wait_outcomes(outcome, needles):
    bullet = DRIVER.line(f"- `{outcome}`", within="3. Wait")
    for needle in needles:
        assert needle in bullet, needle


def test_the_idle_notifications_come_once_per_idle_period():
    section = DRIVER.section("6. Notifications")
    for needle in ("`waiting for new tickets`", "next launches a ticket", "Once per idle period", "none per source check",
                   "nothing ready while nothing runs", "watching off"):  # fmt: skip
        assert needle in section, needle


def test_retry_makes_a_ticket_reportable_again():
    step = DRIVER.step("1. Start", 4)
    assert "passed-over or reported ticket reportable again" in step


def test_ticket_reads_the_file_from_origin_before_pasted_text_and_intake():
    step = RUN.step("3. Kickoff", 1)
    for needle in ("`origin/<tickets-base>`", "config `baseBranch`, else the remote default branch, else `main`",
                   "`git -C <root> fetch origin <tickets-base>`", f"`{ORIGIN_SHOW}`", "one warning", "without an `origin`",
                   "writes nothing to the main checkout", "`base:` still decides only where the run starts"):  # fmt: skip
        assert needle in step, needle
    assert step.index(ORIGIN_SHOW) < step.index("carries a description") < step.index("**Event `intake`**")


def test_ticket_puts_the_origin_text_in_the_worktree():
    step = RUN.step("3. Kickoff", 6)
    assert "write the text read from `origin/<tickets-base>`" in step


@pytest.mark.parametrize("outcome", FlowCli.EXIT)
def test_the_reference_has_a_row_for_every_wait_outcome(outcome):
    assert REFERENCE.line(f"| `{outcome}` |", within="Wait outcomes")


def test_the_reference_orders_the_outcomes_and_bounds_the_source_check():
    section = REFERENCE.section("Wait outcomes")
    rows = [section.index(f"| `{name}` |") for name in ("slot-free", "lost-watch", "merged-orphan", "stale", "new-ready", "idle-check", "idle")]
    assert rows == sorted(rows)
    for needle in ("first that applies", "`flow.sourcePollSeconds`", "5 source checks in a row", "waiting for new tickets"):
        assert needle in section, needle


def test_the_reference_documents_origin_only_tickets():
    section = REFERENCE.section("Pick: files")
    for needle in ("only on `origin/<base>`", "main checkout's copy wins", "`originFile`", "fetches", "warning", "`flow.py pass"):
        assert needle in section + REFERENCE.section("Pick"), needle
    assert "must be in the main checkout" not in REFERENCE.text


def test_the_reference_documents_the_new_state_fields():
    section = REFERENCE.section("Flow state")
    for needle in ('"seen": {', '"idleReported": false', "`seen`", "`idleReported`", "older version"):
        assert needle in section, needle


def test_the_reference_names_the_limits_of_watching():
    section = REFERENCE.section("Known limits")
    for needle in ("changed text", "main checkout already has", "no maximum idle time", "`status: done`"):
        assert needle in section, needle


@pytest.mark.parametrize("key", ["sourcePollSeconds", "watchNew"])
def test_the_config_reference_has_the_keys(key):
    assert CONFIG.line(f"| `{key}` |", within="Flow")


def test_the_readme_describes_watching():
    many = README.text.split("### Running many tickets: `/ticket-flow`", 1)[1].split("\n## ", 1)[0]
    for needle in ("new ready ticket", "idle"):
        assert needle in many, needle
    whole = README.section("Running a whole parent")
    for needle in ("--watch", "`flow.watchNew: true`", "`flow.sourcePollSeconds`", "`origin/<base>`", "turn of the driver session"):
        assert needle in whole, needle
    assert "`ticket.md` files of the main checkout. The optional" not in " ".join(whole.split())


def test_the_history_records_the_three_decisions():
    found = re.search(r"^### Watching the ticket source \(December 2026\)\n(.*?)(?=^### |^## |\Z)", HISTORY.read_text(encoding="utf-8"), re.DOTALL | re.MULTILINE)
    assert found
    notes = " ".join(found.group(1).split())
    for needle in ("Opt-in idle", "Timed wake-up", "Read from origin", "Wake-ups are suppressed, picks are not"):
        assert needle in notes, needle


def test_the_manifests_say_the_flow_can_wait_for_new_tickets():
    plugin = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    catalog = json.loads((GD.parents[1] / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    entry = next(p for p in catalog["plugins"] if p["name"] == plugin["name"])
    assert entry["description"] == plugin["description"]
    assert "can keep waiting for new tickets" in plugin["description"]
