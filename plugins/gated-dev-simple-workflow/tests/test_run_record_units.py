"""The parsing units of the run record: ReviewFile counts and verdict, PathScrubber."""

import pytest

from gated_dev.run_record.path_scrubber import PathScrubber
from gated_dev.run_record.review_file import ReviewFile

REVIEW = """# Review: PROJ-1

## Critical
- a.py:1 — wrong — fix
- b.py:2 — unsafe — fix

## Important
- c.py:3 — slow — fix

## Minor
- d.py:4 — nit — fix
- e.py:5 — nit — fix
- f.py:6 — nit — fix

VERDICT: CHANGES_REQUIRED
"""


def test_counts_of_findings_in_all_three_sections():
    assert ReviewFile(REVIEW).counts() == {"critical": 2, "important": 1, "minor": 3}


def test_none_counts_zero():
    text = "## Critical\nNone\n\n## Important\nNone\n\n## Minor\nNone\n\nVERDICT: PASS\n"
    assert ReviewFile(text).counts() == {"critical": 0, "important": 0, "minor": 0}
    assert ReviewFile("## Critical\n- None\n## Minor\n- None.\n- x\n").counts() == {"critical": 0, "important": 0, "minor": 1}


def test_other_sections_and_nested_lines_are_not_counted():
    text = (
        "## Critical\n- a — b — c\n  - nested note\n\n## Important\nNone\n\n## Minor\nNone\n\n"
        "## Guidance not applied\n- G-review-1 — would skip a check\n- G-review-2 — other\n\nVERDICT: PASS\n"
    )
    assert ReviewFile(text).counts() == {"critical": 1, "important": 0, "minor": 0}


def test_a_missing_section_counts_zero():
    assert ReviewFile("## Critical\n- a\n").counts() == {"critical": 1, "important": 0, "minor": 0}
    assert ReviewFile("").counts() == {"critical": 0, "important": 0, "minor": 0}
    assert ReviewFile("- before any section\n").counts() == {"critical": 0, "important": 0, "minor": 0}


@pytest.mark.parametrize(
    ("text", "verdict"),
    [
        ("## Critical\nNone\n\nVERDICT: PASS\n", "PASS"),
        (REVIEW, "CHANGES_REQUIRED"),
        ("VERDICT: PASS\n\n\n", "PASS"),
        ("VERDICT: PASS", "PASS"),
        ("## Critical\nNone\n", None),
        ("VERDICT: MAYBE\n", None),
        ("VERDICT: PASS\nRESULT: OK /x\n", None),
        ("", None),
    ],
)
def test_verdict(text, verdict):
    assert ReviewFile(text).verdict == verdict


WT = "/work/trees/proj-1"
HOME = "/Users/someone"


def scrubber():
    return PathScrubber(WT, HOME)


def test_the_worktree_prefix_goes_and_the_bare_worktree_becomes_a_dot():
    assert scrubber().text(f"{WT}/src/a.py failed") == "src/a.py failed"
    assert scrubber().text(f"cd {WT} && make") == "cd . && make"
    assert scrubber().text(f"in {WT}") == "in ."
    assert scrubber().text(f"{WT}/") == ""
    assert PathScrubber(WT + "/", HOME).text(f"{WT}/x") == "x"


def test_a_longer_sibling_of_the_worktree_is_not_cut():
    assert scrubber().text(f"{WT}2/x/y") == "<path>"


def test_the_home_directory_becomes_a_tilde():
    assert scrubber().text(f"{HOME}/notes.txt") == "~/notes.txt"
    assert scrubber().text(f"{HOME}") == "~"
    assert scrubber().text(f"see {HOME}, then") == "see ~, then"


def test_a_leftover_absolute_path_becomes_a_placeholder():
    assert scrubber().text("open /var/x/y now") == "open <path> now"
    assert scrubber().text("'/opt/tool/bin/run' failed") == "'<path>' failed"
    assert scrubber().text(r"C:\Users\x\f.txt failed") == "<path> failed"
    assert scrubber().text("D:/data/x") == "<path>"
    assert scrubber().text(f"{WT}/a and /var/x/y") == "a and <path>"


@pytest.mark.parametrize(
    "plain",
    [
        "https://github.com/a/b",
        "pawn -> workhorse",
        "a/b",
        "/ticket",
        "run /ticket now",
        "docs/tickets/PROJ-1/run.json",
        "~/x/y",
        "",
    ],
)
def test_text_that_is_no_absolute_path_is_unchanged(plain):
    assert scrubber().text(plain) == plain


def test_no_worktree_and_no_home_only_scrub_generic_paths():
    scrub = PathScrubber(None, None)
    assert scrub.text("/a/b/c") == "<path>"
    assert PathScrubber("", "/").text("x /a/b") == "x <path>"


def test_value_walks_dicts_and_lists_and_returns_a_new_object():
    original = {
        f"{WT}/key": [f"{WT}/a", {"inner": f"{HOME}/b", "n": 3, "flag": True, "none": None}],
        "plain": "ok",
    }
    scrubbed = scrubber().value(original)
    assert scrubbed == {f"{WT}/key": ["a", {"inner": "~/b", "n": 3, "flag": True, "none": None}], "plain": "ok"}
    assert original[f"{WT}/key"][0] == f"{WT}/a"
