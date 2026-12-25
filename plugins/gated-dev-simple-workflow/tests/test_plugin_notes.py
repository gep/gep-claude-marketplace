"""PluginNotes and ReportSection: the `## Notes for the plugin` section of a retrospective report."""

import pytest

from gated_dev.guidance.plugin_note import PluginNote
from gated_dev.guidance.plugin_notes import PluginNotes
from gated_dev.guidance.report_section import ReportSection

PATH = "docs/workflow/retro/retro-3.md"
KEYS = frozenset({"PROJ-1", "PROJ-2", "PROJ-3"})
SECTION = "## Notes for the plugin"
# The section heading is line 3 of a report `report()` builds; its body starts on line 5.
HEAD = f"# Retrospective 3\n\n{SECTION}\n\n"

LABELS = (*PluginNote.ITEMS, PluginNote.EVIDENCE)


def part(label: str, value: str) -> str:
    return f"Evidence: {value}" if label == PluginNote.EVIDENCE else f"- {label}: {value}"


def note(slug: str = "plan/known-flag", *, drop: str | None = None, values: dict[str, str] | None = None) -> str:
    """A note on 8 lines: heading, blank, the four items, blank, Evidence."""
    values = {
        "What happened": "A plan step named a flag the tool does not have.",
        "Numbers": "3 tickets of the window, plan stage.",
        "Suggested change": "The planner checks a flag against the tool help.",
        "Why not guidance or config": "The planner file says nothing about flags.",
        "Evidence": "PROJ-1, PROJ-2",
        **(values or {}),
    }
    items = "".join(f"{part(label, values[label])}\n" for label in PluginNote.ITEMS if label != drop)
    evidence = "" if drop == PluginNote.EVIDENCE else f"\n{part('Evidence', values['Evidence'])}\n"
    return f"### {slug}\n\n{items}{evidence}"


def report(body: str) -> str:
    return f"{HEAD}{body}"


def found(text: str, keys: frozenset[str] = KEYS) -> list[tuple[int | None, str]]:
    problems = PluginNotes(PATH, text, keys).problems()
    assert all(p.file == PATH for p in problems)
    return [(p.line, p.reason) for p in problems]


def reasons(body: str) -> list[str]:
    return [reason for _, reason in found(report(body))]


@pytest.mark.parametrize("none", PluginNotes.NONE)
def test_a_none_form_passes(none):
    assert found(report(f"{none}\n")) == []


@pytest.mark.parametrize(
    "body",
    [
        note(),
        f"{note()}\n{note('dev/test-first')}",
        note().replace("does not have.", "does not have.\n  It is only in an older release.\n\n\tThe step failed."),
        note(values={"Evidence": "PROJ-1,PROJ-2 , PROJ-3,"}),
        "### plan/known-flag\n\nEvidence: PROJ-1, PROJ-2\n- Why not guidance or config: c\n- Suggested change: b\n- Numbers: 2\n- What happened: a\n",
    ],
    ids=["one", "two", "wrapped", "three-keys", "other-order"],
)
def test_complete_notes_pass(body):
    assert found(report(body)) == []


def test_the_section_may_be_the_last_one_in_the_report():
    assert found(f"# Retrospective 3\n\n## Summary\n\nx\n\n{SECTION}\n\nNone") == []


def test_a_fenced_copy_of_the_heading_before_the_section_is_not_the_section():
    assert found(f"# Retrospective 3\n\n```markdown\n{SECTION}\n\nwrong\n```\n\n{SECTION}\n\nNone\n\n## Not changed\n\nNone\n") == []


def test_the_section_ends_at_the_next_heading():
    assert found(report("None\n\n## Not changed\n\n- an observation\n")) == []


@pytest.mark.parametrize(
    "text",
    [
        "# Retrospective 3\n\n## Not changed\n\nNone\n",
        f"# Retrospective 3\n\n```\n{SECTION}\n\nNone\n```\n",
        "# Retrospective 3\n\n### Notes for the plugin\n\nNone\n",
        f"# Retrospective 3\n\n```\n\n{SECTION}\n\nNone\n",
        "",
    ],
    ids=["no-heading", "only-fenced", "other-level", "unclosed-fence", "empty-report"],
)
def test_a_report_without_the_section_is_rejected(text):
    assert found(text) == [(None, "missing section: ## Notes for the plugin")]


def test_a_repeated_section_is_reported_and_only_the_first_is_read():
    text = report(f"None\n\n## Summary\n\nx\n\n{SECTION}\n\nprose\n\n{SECTION}\n")
    assert found(text) == [(11, "repeated section: ## Notes for the plugin")]


@pytest.mark.parametrize("body", ["", "\n\n  \n", "## Not changed\n\nNone\n"], ids=["end", "blank", "next-heading"])
def test_an_empty_section_is_rejected(body):
    assert found(report(body)) == [(3, "empty section: ## Notes for the plugin (write None when there are no notes)")]


@pytest.mark.parametrize("body", ["none", "N/A", "Nothing to report this time.", "- None", "None\n\nNone"])
def test_other_text_than_a_none_form_is_rejected(body):
    line = 7 if body == "None\n\nNone" else 5
    assert found(report(f"{body}\n")) == [(line, "text outside a note")]


def test_none_followed_by_a_note_is_rejected():
    assert found(report(f"None\n\n{note()}")) == [(5, "None together with a note")]


def test_none_after_a_note_is_text_outside_the_parts():
    assert found(report(f"{note()}\nNone\n")) == [(14, "text outside the parts of the note: plan/known-flag")]


def test_prose_before_the_first_note_is_one_problem_per_run():
    body = f"Two observations.\n\nBoth are about plans.\nNone\nMore.\n\n{note()}"
    assert found(report(body)) == [(5, "text outside a note"), (8, "None together with a note"), (9, "text outside a note")]


def test_a_fenced_note_is_text_outside_a_note():
    assert found(report(f"```markdown\n{note()}```\n")) == [(5, "text outside a note")]


@pytest.mark.parametrize("label", LABELS)
def test_a_missing_part_is_rejected(label):
    assert found(report(note(drop=label))) == [(5, f"missing part: plan/known-flag: {label}")]


@pytest.mark.parametrize("value", ["", "-", "...", "\u200b"], ids=["blank", "dash", "dots", "zero-width"])
@pytest.mark.parametrize("label", LABELS)
def test_an_empty_part_is_rejected(label, value):
    text = report(note(values={label: value}))
    line = 1 + text.split("\n").index(part(label, value))
    assert found(text) == [(line, f"empty part: plan/known-flag: {label}")]


@pytest.mark.parametrize(
    ("label", "spelled"),
    [("Suggested change", "- Suggested changes: x"), ("Numbers", "- **Numbers:** 3"), ("Numbers", "- numbers: 3"), ("Numbers", "  - Numbers: 3")],
    ids=["plural", "bold", "lower-case", "indented"],
)
def test_a_misspelled_label_is_outside_text_and_the_part_is_missing(label, spelled):
    body = note(drop=label).replace("### plan/known-flag\n\n", f"### plan/known-flag\n\n{spelled}\n")
    assert found(report(body)) == [(5, f"missing part: plan/known-flag: {label}"), (7, "text outside the parts of the note: plan/known-flag")]


def test_evidence_as_a_list_item_is_outside_text():
    body = note(drop="Evidence") + "\n- Evidence: PROJ-1, PROJ-2\n"
    assert reasons(body) == ["missing part: plan/known-flag: Evidence", "text outside the parts of the note: plan/known-flag"]


@pytest.mark.parametrize("label", LABELS)
def test_a_repeated_part_is_rejected_once_at_the_second_one(label):
    again = part(label, "PROJ-1, PROJ-2")
    text = report(f"{note()}{again}\n{again}\n")
    lines = [number for number, line in enumerate(text.split("\n"), 1) if line.startswith(part(label, ""))]
    assert found(text) == [(lines[1], f"repeated part: plan/known-flag: {label}")]


def test_text_after_the_evidence_line_is_rejected_once_per_run():
    body = f"{note()}  PROJ-3\n\nSee also the plan stage.\n"
    assert found(report(body)) == [(13, "text outside the parts of the note: plan/known-flag")]


def test_an_evidence_line_indented_under_an_item_leaves_the_part_missing():
    body = note(drop="Evidence") + "  Evidence: PROJ-1, PROJ-2\n"
    assert reasons(body) == ["missing part: plan/known-flag: Evidence"]


@pytest.mark.parametrize("area", PluginNote.AREAS)
def test_every_area_passes(area):
    assert found(report(note(f"{area}/known-flag"))) == []


def test_the_areas():
    assert PluginNote.AREAS == ("spec", "design", "plan", "dev", "review", "orchestrator", "flow", "maint", "config", "docs")


def test_an_unknown_area_is_rejected():
    areas = "spec, design, plan, dev, review, orchestrator, flow, maint, config, docs"
    assert found(report(note("tests/x"))) == [(5, f"unknown area: tests/x: the area must be one of {areas}")]


@pytest.mark.parametrize(
    "slug",
    ["plan", "Plan/known-flag", "plan/Known-Flag", "plan/known_flag", "plan/a--b", "plan/a/b", "plan/"],
)
def test_a_slug_in_another_form_is_rejected(slug):
    assert found(report(note(slug))) == [(5, f"note slug must be <area>/<kebab-case>: {slug}")]


@pytest.mark.parametrize("heading", ["### ", "###"], ids=["with-space", "bare"])
def test_an_empty_slug_is_named_as_missing(heading):
    body = note().replace("### plan/known-flag", heading)
    assert found(report(body)) == [(5, "note slug must be <area>/<kebab-case>: (no slug)")]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("PROJ-1", ["too little evidence: plan/known-flag names 1 ticket(s), at least 2 are needed"]),
        ("PROJ-1, PROJ-1", ["too little evidence: plan/known-flag names 1 ticket(s), at least 2 are needed"]),
        ("PROJ-1, PROJ-2, PROJ-9", ["key not in the corpus: plan/known-flag: PROJ-9"]),
        (
            "PROJ-1 and PROJ-2",
            [
                "too little evidence: plan/known-flag names 1 ticket(s), at least 2 are needed",
                "key not in the corpus: plan/known-flag: PROJ-1 and PROJ-2",
            ],
        ),
        ("PROJ-1, PROJ-2\u200b", ["key not in the corpus: plan/known-flag: PROJ-2\u200b"]),
    ],
    ids=["one-key", "same-key-twice", "unknown-key", "words", "zero-width"],
)
def test_the_evidence_keys_are_checked(value, expected):
    assert found(report(note(values={"Evidence": value}))) == [(12, reason) for reason in expected]


def test_the_problems_of_every_note_are_reported_in_file_order():
    first = note("tests/x", drop="Numbers", values={"Evidence": "PROJ-1"})
    second = note("dev/test-first", values={"What happened": ""})
    text = report(f"{first}\n{note()}\n{second}")
    lines = text.split("\n")
    assert found(text) == [
        (5, "unknown area: tests/x: the area must be one of spec, design, plan, dev, review, orchestrator, flow, maint, config, docs"),
        (5, "missing part: tests/x: Numbers"),
        (lines.index("Evidence: PROJ-1") + 1, "too little evidence: tests/x names 1 ticket(s), at least 2 are needed"),
        (lines.index("- What happened: ") + 1, "empty part: dev/test-first: What happened"),
    ]


def test_a_report_section_gives_its_lines_with_their_numbers():
    section = ReportSection("# T\r\n\r\n## A  \r\nx\r\n```\r\n## B\r\n```\r\n### C\r\n## D\r\ny\r\n", "A")
    assert section.heading() == 3
    assert section.lines() == [(4, "x", False), (5, "```", True), (6, "## B", True), (7, "```", True), (8, "### C", False)]
    assert section.repeated() == []


@pytest.mark.parametrize("end", ["# Top", "## Next", "  ## Indented", "##"])
def test_a_report_section_ends_at_a_heading_of_level_1_or_2(end):
    assert ReportSection(f"## A\nx\n{end}\ny\n", "A").lines() == [(2, "x", False)]


def test_a_report_section_without_the_heading_has_no_lines():
    section = ReportSection("## Ab\n\n### A\n\n```\n## A\n```\n", "A")
    assert (section.heading(), section.lines(), section.repeated()) == (None, None, [])


def test_a_report_section_lists_further_headings():
    assert ReportSection("## A\n## B\n## A\n```\n## A\n```\n## A\n", "A").repeated() == [3, 7]
