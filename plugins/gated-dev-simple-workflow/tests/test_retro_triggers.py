"""The retrospective trigger in /ticket (section 9d) and /ticket-flow (start and `slot-free`).

The commands are parsed by the real command line parsers in `test_retro_skill.py` (`DOCS` lists both files); here the
placement and the "never a stop" rule are checked.
"""

import re

import pytest

from gd_testkit import GD
from test_retro_skill import invocations

TICKET = GD / "skills" / "ticket" / "SKILL.md"
FLOW = GD / "skills" / "ticket-flow" / "SKILL.md"
DUE = 'maint.py" due --kind retro --fetch --cwd <root>'
LAUNCH = 'launch.py" --maint retro --cwd <root>'
LINES = ("Retrospective opened: <branch>", "Retrospective not due: <reason>", "Warning: retrospective trigger failed: <message>; continuing")


def _section(path, heading: str) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(heading)}.*?\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _step(section: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", section, re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(1)


def _merge_cleanup() -> str:
    return _section(TICKET, "9d. Merge cleanup")


@pytest.mark.parametrize("path", [TICKET, FLOW], ids=lambda p: p.parent.name)
def test_the_trigger_commands_and_lines(path):
    text = path.read_text(encoding="utf-8")
    assert DUE in text
    assert LAUNCH in text
    for line in LINES:
        assert line in text, line


@pytest.mark.parametrize("name", ["ticket", "ticket-flow"])
def test_the_trigger_commands_are_parsed_by_the_span_test(name):
    assert ["due", "--kind", "retro", "--fetch", "--cwd", "x"] in [argv for doc, argv in invocations("maint") if doc == name]
    assert ["--maint", "retro", "--cwd", "x"] in [argv for doc, argv in invocations("launch") if doc == name]


def test_the_ticket_trigger_follows_the_notification_and_precedes_the_removal():
    section = _merge_cleanup()
    notify, trigger, removal = (_step(section, n) for n in (3, 4, 5))
    assert "notify.py" in notify
    assert trigger.startswith("**Retrospective trigger.**")
    assert DUE in trigger
    assert LAUNCH in trigger
    assert removal.startswith("Remove the worktree, as the very last action")
    assert section.index("notify.py") < section.index("Retrospective trigger") < section.index("Remove the worktree")


def test_the_ticket_trigger_never_stops_the_cleanup():
    trigger = _step(_merge_cleanup(), 4)
    assert "never a stop" in trigger
    assert "never a question" in trigger
    assert "warning" in trigger.lower()
    for case in ("a non-zero exit", "output that is not JSON", "Requires Python 3.14+", "a launch refusal", "a denied call"):
        assert case in trigger.lower() or case in trigger, case
    assert "`retro.enabled: false`" in trigger
    assert "a re-run is safe" in trigger.lower()


def test_the_removal_step_references_follow_the_renumbering():
    text = TICKET.read_text(encoding="utf-8")
    section = _merge_cleanup()
    assert "whether the worktree will be removed (step 5)" in section
    assert "step 5 still removes the worktree" in section
    assert "(step 4)" not in section
    assert "step 4 still removes" not in section
    assert "before the notification, the retrospective trigger and the worktree removal" in text


def test_the_flow_trigger_is_in_section_1_and_the_slot_free_bullet():
    start = _section(FLOW, "1. Start")
    trigger = _step(start, 6)
    assert trigger.startswith("**Retrospective trigger.**")
    assert DUE in trigger
    assert LAUNCH in trigger
    assert "never a stop" in trigger
    assert "never a question" in trigger
    assert "`--dry-run`" in trigger and "never launch" in trigger
    assert _step(start, 7).startswith("Fill the free slots")
    assert _step(start, 8).startswith("End condition")
    bullet = next(line for line in _section(FLOW, "3. Wait").splitlines() if line.startswith("- `slot-free`"))
    assert "status `merged`" in bullet
    assert "section 1, step 6" in bullet
    assert bullet.index("section 1, step 6") < bullet.index("fill the free slots")
    assert "end as in section 1 step 8" in bullet
    assert "steps 1 to 6" in start + FLOW.read_text(encoding="utf-8")


def test_the_flow_does_not_wait_for_the_retrospective():
    assert "does not wait for the retrospective" in FLOW.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", [TICKET, FLOW], ids=lambda p: p.parent.name)
def test_a_plain_host_runs_the_retrospective_in_this_session(path):
    text = path.read_text(encoding="utf-8")
    trigger = _step(_merge_cleanup(), 4) if path == TICKET else _step(_section(FLOW, "1. Start"), 6)
    assert "`/ticket-retro --force`" in trigger
    assert "in this session" in trigger
    assert "host `orca`" in trigger and "`iterm`" in trigger
    assert "host `plain`" in trigger
    assert "Retrospective run in this session: <branch>" in trigger
    assert "no tickets | aborted" in trigger
    assert "never a stop" in trigger
    assert "never a question" in trigger
    assert "Retrospective run in this session: <branch>" in text


def test_the_flow_dry_run_never_runs_the_retrospective():
    trigger = _step(_section(FLOW, "1. Start"), 6)
    assert "`--dry-run`" in trigger and "never launch or run it" in trigger
