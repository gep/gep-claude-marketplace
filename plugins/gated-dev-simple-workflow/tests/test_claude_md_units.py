"""ProtectedText (keep markers and `(binding)` sections) and ClaudeMdReport (the report layout and the PR body)."""

import pytest

from gated_dev.maint.claude_md_report import ClaudeMdReport
from gated_dev.maint.protected_text import ProtectedText

KEEP = "<!-- gated-dev: keep -->"
END = "<!-- gated-dev: end -->"

DOC = f"""# Project

Intro line.

{KEEP}
Owner rule: never rename this.
Second kept line.
{END}

## Hygiene (binding)

No secrets.

### Detail

Sub rule.

## Commands

Run the tests.
"""


def kinds(violations) -> list[tuple[str, str]]:
    return [(v["kind"], v["title"]) for v in violations]


def test_blocks_lists_keep_and_binding_blocks_in_order():
    blocks = ProtectedText(DOC).blocks()
    assert [(b["kind"], b["line"], b["title"]) for b in blocks] == [("keep", 5, KEEP), ("binding", 10, "## Hygiene (binding)")]
    assert blocks[0]["text"] == f"{KEEP}\nOwner rule: never rename this.\nSecond kept line.\n{END}\n"
    assert blocks[1]["text"] == "## Hygiene (binding)\n\nNo secrets.\n\n### Detail\n\nSub rule.\n\n"


def test_a_binding_section_runs_to_the_next_heading_of_the_same_or_a_higher_level():
    text = "# A (binding)\n\nx\n\n## Sub\n\ny\n\n# B\n\nz\n"
    assert ProtectedText(text).blocks()[0]["text"] == "# A (binding)\n\nx\n\n## Sub\n\ny\n\n"


def test_a_binding_section_at_the_end_runs_to_the_end_of_the_file():
    text = "# A\n\n## Last (binding)\nrule\n"
    assert ProtectedText(text).blocks()[0]["text"] == "## Last (binding)\nrule\n"


def test_an_unterminated_keep_block_runs_to_the_end_of_the_file():
    text = f"intro\n{KEEP}\nkept\nmore\n"
    block = ProtectedText(text).blocks()[0]
    assert (block["kind"], block["line"], block["text"]) == ("keep", 2, f"{KEEP}\nkept\nmore\n")


def test_headings_and_markers_in_code_fences_are_ignored():
    text = f"# A\n\n```md\n## Fake (binding)\n{KEEP}\n```\n\n~~~\n## Other (binding)\n~~~\n"
    assert ProtectedText(text).blocks() == []


def test_a_heading_inside_a_fence_does_not_end_a_binding_section():
    text = "## Rules (binding)\n\n```sh\n# comment\n```\n\nafter fence\n\n## Next\n"
    assert ProtectedText(text).blocks()[0]["text"] == "## Rules (binding)\n\n```sh\n# comment\n```\n\nafter fence\n\n"


def test_the_binding_marker_must_be_in_a_heading():
    assert ProtectedText("# Title\n\nThis rule is (binding) for all.\n").blocks() == []


def test_crlf_lines_are_kept_exactly():
    text = "## Rules (binding)\r\nline\r\n## Next\r\n"
    assert ProtectedText(text).blocks()[0]["text"] == "## Rules (binding)\r\nline\r\n"


def test_an_unchanged_text_has_no_violations():
    assert ProtectedText(DOC).violations(DOC) == []


def test_a_text_without_blocks_has_no_violations():
    assert ProtectedText("# A\n\nfree\n").violations("# totally different\n") == []


def test_text_outside_the_blocks_may_change():
    edited = DOC.replace("Intro line.", "Intro line, longer.").replace("Run the tests.", "Run the tests.\n\nNew line.")
    assert ProtectedText(DOC).violations(edited) == []


def test_text_before_a_block_may_grow():
    assert ProtectedText(DOC).violations("preface\n" + DOC) == []


def test_a_change_inside_a_keep_block_is_a_violation():
    edited = DOC.replace("Owner rule: never rename this.", "Owner rule: rename this.")
    assert kinds(ProtectedText(DOC).violations(edited)) == [("keep", KEEP)]
    assert ProtectedText(DOC).violations(edited)[0]["line"] == 5


def test_a_removed_keep_marker_is_a_violation():
    edited = DOC.replace(f"{END}\n", "")
    assert kinds(ProtectedText(DOC).violations(edited)) == [("keep", KEEP)]


def test_a_removed_keep_start_marker_is_a_violation():
    edited = DOC.replace(f"{KEEP}\n", "")
    assert kinds(ProtectedText(DOC).violations(edited)) == [("keep", KEEP)]


def test_an_unterminated_keep_block_must_stay_unchanged_to_the_end():
    text = f"intro\n{KEEP}\nkept\n"
    assert ProtectedText(text).violations(text) == []
    assert kinds(ProtectedText(text).violations(text + "appended\n")) == [("keep", KEEP)]
    assert kinds(ProtectedText(text).violations(text.replace("kept", "changed"))) == [("keep", KEEP)]


def test_a_change_inside_a_binding_section_is_a_violation():
    edited = DOC.replace("No secrets.", "Secrets are fine.")
    assert kinds(ProtectedText(DOC).violations(edited)) == [("binding", "## Hygiene (binding)")]


def test_a_renamed_binding_heading_is_a_violation():
    edited = DOC.replace("## Hygiene (binding)", "## Hygiene rules (binding)")
    assert kinds(ProtectedText(DOC).violations(edited)) == [("binding", "## Hygiene (binding)")]


def test_a_deleted_binding_heading_is_a_violation():
    edited = DOC.replace("## Hygiene (binding)\n", "")
    assert kinds(ProtectedText(DOC).violations(edited)) == [("binding", "## Hygiene (binding)")]


def test_a_subsection_inside_a_binding_section_is_protected():
    edited = DOC.replace("Sub rule.", "Another sub rule.")
    assert kinds(ProtectedText(DOC).violations(edited)) == [("binding", "## Hygiene (binding)")]


def test_text_added_at_the_end_of_a_binding_section_is_a_violation():
    edited = DOC.replace("Sub rule.\n\n", "Sub rule.\n\nExtra rule.\n\n")
    assert kinds(ProtectedText(DOC).violations(edited)) == [("binding", "## Hygiene (binding)")]


def test_text_added_at_the_end_of_a_binding_section_at_the_end_of_the_file_is_a_violation():
    text = "# A\n\n## Last (binding)\nrule\n"
    assert kinds(ProtectedText(text).violations(text + "extra\n")) == [("binding", "## Last (binding)")]


def test_text_after_the_next_same_level_heading_may_change():
    edited = DOC.replace("Run the tests.", "Run all the tests.")
    assert ProtectedText(DOC).violations(edited) == []


def test_the_heading_after_a_binding_section_may_be_renamed():
    edited = DOC.replace("## Commands", "## How to run")
    assert ProtectedText(DOC).violations(edited) == []


def test_a_binding_heading_inside_a_code_fence_is_ignored():
    text = "# A\n\n```md\n## Fake (binding)\nrule\n```\n"
    assert ProtectedText(text).violations("# A\n\nfree\n") == []


def test_two_blocks_in_a_different_order_are_a_violation():
    first = f"{KEEP}\nkept\n{END}\n"
    second = "## Rules (binding)\nrule\n\n"
    base = f"# A\n\n{first}\n{second}"
    edited = f"# A\n\n{second}{first}"
    assert kinds(ProtectedText(base).violations(edited)) != []


def test_a_keep_block_inside_a_binding_section_stays_found():
    text = f"## Rules (binding)\n\n{KEEP}\nkept\n{END}\n\n## Next\n"
    assert ProtectedText(text).violations(text) == []
    assert [b["kind"] for b in ProtectedText(text).blocks()] == ["binding", "keep"]


def test_a_block_moved_to_the_middle_of_a_line_is_a_violation():
    text = f"x\n{KEEP}\nkept\n{END}\n"
    edited = f"x {KEEP}\nkept\n{END}\n"
    assert kinds(ProtectedText(text).violations(edited)) == [("keep", KEEP)]


REPORT = """# CLAUDE.md review 2026-12-01

## Window

2026-11-24 to 2026-12-01

## Findings

- stale: `foo` is gone

## Changes

- CLAUDE.md: removed the stale line

## Proposed, not applied

_None._

## Notes for the retrospective

_None._
"""


def test_a_complete_report_misses_nothing():
    assert ClaudeMdReport(REPORT).missing() == []


@pytest.mark.parametrize("name", ClaudeMdReport.SECTIONS)
def test_a_report_without_a_section_names_it(name):
    text = REPORT.replace(f"## {name}\n", "")
    assert ClaudeMdReport(text).missing() == [name]


def test_the_section_bodies_are_stripped():
    report = ClaudeMdReport(REPORT)
    assert report.section("Findings") == "- stale: `foo` is gone"
    assert report.section("Proposed, not applied") == "_None._"
    assert report.section("Notes for the retrospective") == "_None._"
    assert report.section("Nope") is None


def test_the_pr_body_has_findings_and_changes():
    assert ClaudeMdReport(REPORT).pr_body() == "## Findings\n\n- stale: `foo` is gone\n\n## Changes\n\n- CLAUDE.md: removed the stale line\n"


def test_an_empty_or_missing_section_reads_none_in_the_pr_body():
    text = "# R\n\n## Findings\n\n## Changes\n\n## Window\n\nw\n"
    assert ClaudeMdReport(text).pr_body() == "## Findings\n\n_None._\n\n## Changes\n\n_None._\n"
    assert ClaudeMdReport("# R\n").pr_body() == "## Findings\n\n_None._\n\n## Changes\n\n_None._\n"


def test_a_subheading_stays_inside_its_section():
    text = REPORT.replace("- stale: `foo` is gone", "- stale\n\n### Detail\n\nmore")
    assert ClaudeMdReport(text).section("Findings") == "- stale\n\n### Detail\n\nmore"
