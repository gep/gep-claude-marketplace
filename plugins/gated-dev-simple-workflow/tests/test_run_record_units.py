"""The parsing units of the run record: ReviewFile counts and verdict, PathScrubber, StageRuns, AppliedGuidance."""

import pytest

from gated_dev.run_record.applied_guidance import AppliedGuidance
from gated_dev.run_record.path_scrubber import PathScrubber
from gated_dev.run_record.review_file import ReviewFile
from gated_dev.run_record.run_record import RunRecord
from gated_dev.run_record.stage_runs import StageRuns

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


# --- StageRuns ---


def run(stage: str, start: str, end: str, **extra) -> dict:
    return {"stage": stage, "startedAt": start, "finishedAt": end, **extra}


def test_stage_runs_give_entries_in_start_order_with_derived_rounds():
    entries = [
        run("spec", "2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z", model="opus"),
        run("plan", "2026-12-01T10:06:00Z", "2026-12-01T10:10:00Z"),
        run("dev", "2026-12-01T10:11:00Z", "2026-12-01T11:00:00Z", tier="workhorse", tokens={"input": 1200, "output": 340}),
        run("review", "2026-12-01T11:01:00Z", "2026-12-01T11:10:00Z"),
        run("fix-review", "2026-12-01T11:11:00Z", "2026-12-01T11:30:00Z", tier="godzilla"),
        run("review", "2026-12-01T11:31:00Z", "2026-12-01T11:40:00Z"),
    ]
    stages = StageRuns(entries).stages()
    assert [(s["stage"], s["round"]) for s in stages] == [
        ("spec", 1),
        ("plan", 1),
        ("dev", 1),
        ("review", 1),
        ("fix-review", 1),
        ("review", 2),
    ]
    assert all(tuple(s) == RunRecord.STAGE_KEYS for s in stages)
    assert stages[0]["model"] == "opus"
    assert stages[2]["tier"] == "workhorse"
    assert stages[2]["tokens"] == {"input": 1200, "output": 340}
    assert stages[4]["tier"] == "godzilla"
    assert stages[3] | {"model": None} == stages[3]
    assert all(s["startedAt"] <= s["finishedAt"] for s in stages)


def test_entries_out_of_order_are_sorted_by_start_and_a_round_in_the_state_is_ignored():
    entries = [
        run("review", "2026-12-01T12:00:00Z", "2026-12-01T12:10:00Z", round=7),
        run("review", "2026-12-01T11:00:00Z", "2026-12-01T11:10:00Z", round=9),
    ]
    stages = StageRuns(entries).stages()
    assert [(s["startedAt"], s["round"]) for s in stages] == [("2026-12-01T11:00:00Z", 1), ("2026-12-01T12:00:00Z", 2)]


def test_times_with_an_offset_are_normalised_to_utc_seconds():
    stage = StageRuns([run("plan", "2026-12-01T12:00:00.750+02:00", "2026-12-01T13:30:05+02:00")]).stages()[0]
    assert (stage["startedAt"], stage["finishedAt"]) == ("2026-12-01T10:00:00Z", "2026-12-01T11:30:05Z")


@pytest.mark.parametrize(
    "entry",
    [
        "spec",
        None,
        {"stage": "spec", "startedAt": "2026-12-01T10:00:00Z"},
        {"stage": "spec", "startedAt": "2026-12-01T10:00:00Z", "finishedAt": None},
        {"stage": "spec", "finishedAt": "2026-12-01T10:00:00Z"},
        run("spec", "yesterday", "2026-12-01T10:00:00Z"),
        run("spec", "2026-12-01T10:00:00Z", "later"),
        run("spec", "2026-12-01T10:00:00", "2026-12-01T10:05:00"),  # no time zone
        run("spec", 5, 6),
        run("spec", "2026-12-01T10:05:00Z", "2026-12-01T10:00:00Z"),
        run("lunch", "2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z"),
        run(None, "2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z"),
    ],
)
def test_an_unusable_entry_is_dropped(entry):
    good = run("plan", "2026-12-01T11:00:00Z", "2026-12-01T11:05:00Z")
    assert [s["stage"] for s in StageRuns([entry, good]).stages()] == ["plan"]


@pytest.mark.parametrize(
    "tokens",
    [
        None,
        "many",
        {},
        {"input": 1},
        {"output": 1},
        {"input": -1, "output": 2},
        {"input": 1, "output": True},
        {"input": 1.5, "output": 2},
        {"input": "1", "output": 2},
        {"total": 3},
    ],
)
def test_unusable_tokens_give_null_and_nothing_is_computed(tokens):
    entry = run("dev", "2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z", tokens=tokens)
    assert StageRuns([entry]).stages()[0]["tokens"] is None
    assert StageRuns([run("dev", "2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z")]).stages()[0]["tokens"] is None


def test_extra_keys_inside_valid_tokens_are_dropped_and_zero_is_kept():
    entry = run("dev", "2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z", tokens={"input": 0, "output": 5, "total": 5, "cache": 1})
    assert StageRuns([entry]).stages()[0]["tokens"] == {"input": 0, "output": 5}


@pytest.mark.parametrize(
    ("stage", "tier", "expected"),
    [
        ("dev", "pawn", "pawn"),
        ("fix-review", "godzilla", "godzilla"),
        ("fix-pr", "workhorse", "workhorse"),
        ("dev", "titan", None),
        ("dev", 3, None),
        ("dev", None, None),
        ("review", "godzilla", None),
        ("spec", "pawn", None),
    ],
)
def test_a_tier_is_kept_only_for_dev_stages_and_only_when_it_is_a_tier(stage, tier, expected):
    entry = run(stage, "2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z", tier=tier)
    assert StageRuns([entry]).stages()[0]["tier"] == expected


@pytest.mark.parametrize(("model", "expected"), [("sonnet", "sonnet"), ("", None), (None, None), (3, None)])
def test_a_model_is_a_non_empty_string_or_null(model, expected):
    entry = run("plan", "2026-12-01T10:00:00Z", "2026-12-01T10:05:00Z", model=model)
    assert StageRuns([entry]).stages()[0]["model"] == expected


@pytest.mark.parametrize("entries", [None, {}, "spec", 3, []])
def test_no_list_gives_no_stages(entries):
    assert StageRuns(entries).stages() == []


# --- AppliedGuidance ---


def test_ids_come_from_the_bullets_under_guidance_applied():
    text = "# Dev report\n\n## Steps done\n- 1 abc\n\n## Guidance applied\n- G-dev-2\n- G-dev-1 — kept the commit small\n"
    assert AppliedGuidance(text, "dev").ids() == ["G-dev-1", "G-dev-2"]


@pytest.mark.parametrize("text", ["## Guidance applied\nNone\n", "## Guidance applied\n- None\n", "# Report\n\n## Steps done\n- 1 G-dev-2\n", ""])
def test_none_and_a_missing_section_give_no_ids(text):
    assert AppliedGuidance(text, "dev").ids() == []


def test_ids_of_another_role_and_under_other_headings_are_not_collected():
    text = (
        "## Steps done\n- G-dev-1 mentioned here\n\n"
        "## Guidance not applied\n- G-dev-3 — would skip a check\n\n"
        "## Guidance applied\n- G-dev-2\n- G-review-4\n- G-plan-1\n\n"
        "## Deviations from the plan\nNone (G-dev-9)\n"
    )
    assert AppliedGuidance(text, "dev").ids() == ["G-dev-2"]
    assert AppliedGuidance(text, "review").ids() == ["G-review-4"]


def test_several_sections_are_united_without_duplicates_in_natural_order():
    text = (
        "## Guidance applied\n- G-dev-10\n- G-dev-2\n\n## Review fixes round 1\n- x\n\n"
        "## Guidance applied\n- G-dev-2\n- G-dev-1\n"
    )
    assert AppliedGuidance(text, "dev").ids() == ["G-dev-1", "G-dev-2", "G-dev-10"]


def test_a_section_in_a_review_before_the_verdict_line_reads():
    text = "## Critical\nNone\n\n## Minor\nNone\n\n## Guidance applied\n- G-review-3\n\nVERDICT: PASS\n"
    assert AppliedGuidance(text, "review").ids() == ["G-review-3"]


def test_a_longer_number_or_a_suffix_is_not_a_partial_match():
    text = "## Guidance applied\n- G-dev-2x\n- XG-dev-3\n- G-devs-4\n"
    assert AppliedGuidance(text, "dev").ids() == []
