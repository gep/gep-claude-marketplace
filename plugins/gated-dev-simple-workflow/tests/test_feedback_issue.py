"""From one note of `## Notes for the plugin` to the title, body and comment of a feedback issue."""

import pytest

from gated_dev.feedback.feedback_issue import FeedbackIssue
from gated_dev.guidance.plugin_note import PluginNote
from gated_dev.guidance.plugin_notes import PluginNotes
from gd_testkit import GD
from gd_testkit.issue_form import IssueForm

FORM = GD.parents[1] / ".github" / "ISSUE_TEMPLATE" / "plugin-feedback.yml"
PATH = "docs/workflow/retro/retro-3.md"
VERSION = "0.0.0"

ITEMS = (
    "- What happened: A plan step named a flag the tool does not have.\n"
    "- Numbers: 3 tickets of the window, plan stage.\n"
    "- Suggested change: The planner checks a flag against the tool help.\n"
    "- Why not guidance or config: The planner file says nothing about flags.\n"
)
EVIDENCE = "\nEvidence: PROJ-1, PROJ-2\n"
NOTE = f"### plan/known-flag\n\n{ITEMS}{EVIDENCE}"

BODY = """### Area

plan

### Pattern slug

plan/known-flag

### Plugin version

0.0.0

### What happened

A plan step named a flag the tool does not have.

### Numbers

3 tickets of the window, plan stage.

### Suggested change

The planner checks a flag against the tool help.

### Why guidance or config cannot solve it

The planner file says nothing about flags."""

COMMENT = """### Plugin version

0.0.0

### Numbers

3 tickets of the window, plan stage."""


def notes(body: str) -> list[PluginNote]:
    return PluginNotes(PATH, f"# Retrospective 3\n\n## Notes for the plugin\n\n{body}", frozenset()).notes()


def issue(text: str = NOTE) -> FeedbackIssue:
    [note] = notes(text)
    values = note.values()
    assert values is not None
    return FeedbackIssue(note.slug, values, VERSION)


# --- the notes of a report ----------------------------------------------------


def test_the_notes_of_the_section_in_file_order():
    second = NOTE.replace("plan/known-flag", "dev/test-first")
    assert [note.slug for note in notes(f"{NOTE}\n{second}")] == ["plan/known-flag", "dev/test-first"]


@pytest.mark.parametrize("none", PluginNotes.NONE)
def test_a_none_form_has_no_notes(none):
    assert notes(f"{none}\n") == []


def test_a_report_without_the_section_has_no_notes():
    assert PluginNotes(PATH, f"# Retrospective 3\n\n## Not changed\n\n{NOTE}", frozenset()).notes() == []


def test_the_values_are_the_four_items_and_never_the_evidence():
    [note] = notes(NOTE)
    values = note.values()
    assert tuple(values) == PluginNote.ITEMS
    assert values["Numbers"] == "3 tickets of the window, plan stage."
    assert not any("PROJ-" in value for value in values.values())


def test_the_values_keep_the_order_of_the_items_whatever_the_order_of_the_note():
    lines = ITEMS.splitlines(keepends=True)
    [note] = notes(f"### plan/known-flag\n{EVIDENCE}{''.join(reversed(lines))}")
    assert tuple(note.values()) == PluginNote.ITEMS


def test_wrapped_items_are_dedented_together_and_right_stripped():
    wrapped = NOTE.replace("does not have.", "does not have.   \n    It is only in an older release:  \n      the step failed.\n\n    Twice.")
    [note] = notes(wrapped)
    assert note.values()["What happened"] == (
        "A plan step named a flag the tool does not have.\nIt is only in an older release:\n  the step failed.\nTwice."
    )


def test_an_item_that_starts_on_the_next_line_has_no_empty_first_line():
    [note] = notes(NOTE.replace("- Numbers: 3 tickets", "- Numbers:\n  3 tickets"))
    assert note.values()["Numbers"] == "3 tickets of the window, plan stage."


def test_keys_outside_a_corpus_do_not_make_a_note_incomplete():
    [note] = notes(NOTE.replace("PROJ-1, PROJ-2", "PROJ-8, PROJ-9"))
    assert note.values() is not None


@pytest.mark.parametrize(
    "text",
    [
        NOTE.replace("plan/known-flag", "plan"),
        NOTE.replace("plan/known-flag", "tests/known-flag"),
        NOTE.replace("- Numbers: 3 tickets of the window, plan stage.\n", ""),
        NOTE.replace(EVIDENCE, ""),
        NOTE.replace("3 tickets of the window, plan stage.", "-"),
        f"{NOTE}- Numbers: 4 tickets.\n",
        f"{NOTE}See also the plan stage.\n",
        NOTE.replace("PROJ-1, PROJ-2", "PROJ-1, PROJ-1"),
    ],
    ids=["bad-slug", "unknown-area", "missing-item", "missing-evidence", "empty-item", "repeated-item", "outside-text", "one-key"],
)
def test_an_incomplete_note_has_no_values(text):
    [note] = notes(text)
    assert note.values() is None


# --- the issue ----------------------------------------------------------------


def test_the_title_and_body_of_a_note():
    assert issue().title() == "[plugin-feedback] plan: known-flag"
    assert issue().body() == BODY


def test_the_comment_holds_the_version_and_the_numbers_only():
    assert issue().comment() == COMMENT
    assert FeedbackIssue.COMMENT_FIELDS == ("Plugin version", "Numbers")


def test_wrapped_items_stay_wrapped_in_the_body_and_the_comment():
    wrapped = issue(NOTE.replace("plan stage.", "plan stage.\n  Two rounds each."))
    assert "### Numbers\n\n3 tickets of the window, plan stage.\nTwo rounds each.\n\n### Suggested change\n" in wrapped.body()
    assert wrapped.comment().endswith("plan stage.\nTwo rounds each.")


@pytest.mark.parametrize("key", ["Evidence", "PROJ-1", "PROJ-2"])
def test_no_evidence_in_title_body_or_comment(key):
    for text in (issue().title(), issue().body(), issue().comment()):
        assert key not in text


def test_the_body_has_the_labels_of_the_form_in_its_order():
    form = IssueForm(FORM.read_text(encoding="utf-8"))
    labels = [form.value(element, "label") for element in form.fields()]
    assert list(FeedbackIssue.FIELDS) == labels
    assert [line.removeprefix("### ") for line in issue().body().splitlines() if line.startswith("### ")] == labels


def test_the_title_is_the_title_of_the_form_with_the_placeholders_filled():
    form = IssueForm(FORM.read_text(encoding="utf-8"))
    assert issue().title() == form.top()["title"].strip('"').replace("<area>", "plan").replace("<pattern>", "known-flag")


def test_the_label_is_the_label_of_the_form():
    form = IssueForm(FORM.read_text(encoding="utf-8"))
    assert form.top()["labels"] == f'["{FeedbackIssue.LABEL}"]'


def test_the_parts_are_the_variable_texts_with_the_slug_in_two_halves():
    assert issue().parts() == [
        ("Area", "plan"),
        ("Pattern slug", "known-flag"),
        ("Plugin version", VERSION),
        ("What happened", "A plan step named a flag the tool does not have."),
        ("Numbers", "3 tickets of the window, plan stage."),
        ("Suggested change", "The planner checks a flag against the tool help."),
        ("Why guidance or config cannot solve it", "The planner file says nothing about flags."),
    ]
