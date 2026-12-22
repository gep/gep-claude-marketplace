"""The audit classes: what one ticket says about each step, and what the uses of a step add up to."""

import pytest

from gated_dev.audit.audit_ticket import AuditTicket
from gated_dev.audit.design_recommendation import DesignRecommendation
from gated_dev.audit.scaffolding_audit import ScaffoldingAudit
from gated_dev.audit.step_audit import StepAudit
from gated_dev.audit.step_use import StepUse
from gd_testkit.audit_record import AuditRecord

HEADER = "| Step | Runs | Time | Tokens in / out | Changed | Result |\n| --- | --- | --- | --- | --- | --- |"
DESIGN = "# Design\n\n## Recommendation\n\nConcept B\n\nIt is simpler.\n"
TOKENS = {"input": 100, "output": 10}
RAN = {"ran": True, "concept": "B", "revisions": 0, "autoApproved": False}


def uses(record, design=None) -> dict:
    """`{(group, name): StepUse}` of one record."""
    found = AuditTicket(record, design).uses()
    keyed = {(use.group, use.name): use for use in found}
    assert len(keyed) == len(found)
    return keyed


def rows(tickets, window=10) -> dict:
    """`{step: [runs, time, tokens, changed, result]}` of the table."""
    lines = ScaffoldingAudit(tickets, window).table().split("\n")
    assert "\n".join(lines[:2]) == HEADER
    return {cells[0]: cells[1:] for cells in (line.strip("| ").split(" | ") for line in lines[2:])}


def reviewed(count, *, start=1, **overrides) -> list:
    """`count` tickets with one review run each."""
    return [AuditTicket(AuditRecord(f"PROJ-{n}", **overrides).record()) for n in range(start, start + count)]


def use(runs=1, changes=None, complete=True) -> StepUse:
    return StepUse("stage", "review", runs=runs, seconds=0, tokens=(), changes=changes, complete=complete)


# --- what one ticket says -----------------------------------------------------


def test_every_stage_of_a_record_is_a_step_with_its_runs_time_and_tokens():
    stages = [{"stage": name, "minutes": 5, "tokens": TOKENS} for name in ("spec", "design", "plan", "dev", "fix-review", "fix-pr", "review", "review")]
    found = uses(AuditRecord(stages=stages, mode="heavy", design=RAN).record())
    assert [name for group, name in found if group == "stage"] == ["spec", "design", "plan", "dev", "fix-review", "fix-pr", "review"]
    review = found[("stage", "review")]
    assert (review.runs, review.seconds, review.tokens, review.complete) == (2, 600, (TOKENS, TOKENS), True)


def test_a_stage_that_did_not_run_is_no_step():
    found = uses(AuditRecord().record())
    assert [name for group, name in found if group == "stage"] == ["plan", "dev", "review"]


def test_spec_changes_are_its_decisions():
    record = AuditRecord(stages=["spec"], decisions={"count": 5, "byStage": {"spec": 2, "plan": 3}}).record()
    assert uses(record)[("stage", "spec")].changes == {"decisions": 2}
    assert uses(AuditRecord(stages=["spec"]).record())[("stage", "spec")].changes == {"decisions": 0}


@pytest.mark.parametrize(
    ("concept", "design", "other"),
    [
        ("B", DESIGN, 0),
        ("b", DESIGN, 0),
        ("A", DESIGN, 1),
        ("A", "## Recommendation\n\nThe second one.\n", None),
        ("A", None, None),
        (None, DESIGN, None),
    ],
)
def test_design_changes_compare_the_concept_with_the_recommendation(concept, design, other):
    record = AuditRecord(stages=["design"], design={**RAN, "concept": concept, "revisions": 2}).record()
    assert uses(record, design)[("stage", "design")].changes == {"other concept": other, "revisions": 2}


@pytest.mark.parametrize(
    ("text", "concept"),
    [
        (DESIGN, "B"),
        ("## Recommendation\n**Concept c** because\n", "C"),
        ("## Recommendation\n\n`Concept A`\n", "A"),
        ("## Recommendation\n\n**`Concept A`**: the list\n", "A"),
        ("## Recommendation\n\nI would take Concept A\n", None),
        ("## Recommendation\n\nConcept Alpha\n", None),
        ("## Recommendation\n\n## Open questions\n\nConcept A\n", None),
        ("## Concepts\n\nConcept A\n", None),
        ("", None),
    ],
)
def test_the_recommendation_is_the_letter_of_the_first_line_of_the_section(text, concept):
    assert DesignRecommendation(text).concept == concept


def test_review_changes_are_the_findings_by_severity_and_the_rounds():
    record = AuditRecord(reviewRounds=2, findings=[AuditRecord().finding(1, 2, 3, "CHANGES_REQUIRED"), AuditRecord().finding(0, 1, 1, number=2)]).record()
    assert uses(record)[("stage", "review")].changes == {"critical": 1, "important": 3, "minor": 4, "rounds": 2}


@pytest.mark.parametrize(
    ("findings", "expected"),
    [
        ([], (None, None, None)),
        ([AuditRecord().finding(verdict=None)], (None, None, None)),
        ([AuditRecord().finding(minor=2, verdict=None)], (None, None, 2)),
        ([AuditRecord().finding(), AuditRecord().finding(verdict=None, number=2)], (None, None, None)),
    ],
)
def test_a_zero_count_of_an_unparsed_review_is_unknown(findings, expected):
    record = AuditRecord(reviewRounds=len(findings), findings=findings).record()
    changes = uses(record)[("stage", "review")].changes
    assert (changes["critical"], changes["important"], changes["minor"]) == expected


@pytest.mark.parametrize("stage", ["plan", "dev", "fix-review", "fix-pr"])
def test_the_other_stages_are_not_measured(stage):
    assert uses(AuditRecord(stages=[stage]).record())[("stage", stage)].changes is None


def test_the_final_mode_has_one_run_with_the_time_and_tokens_of_the_ticket():
    stages = [{"stage": "plan", "minutes": 5, "tokens": TOKENS}, {"stage": "dev", "tier": "pawn", "minutes": 7}]
    mode = uses(AuditRecord(mode="light", stages=stages).record())[("mode", "light")]
    assert (mode.runs, mode.seconds, mode.tokens) == (1, 720, (TOKENS, None))
    assert mode.changes == {"raised from": 0, "raised to": 0}


def test_a_raised_ticket_counts_for_both_modes_and_its_time_for_the_final_one():
    history = [{"from": "light", "to": "medium", "by": "planner"}, {"from": "medium", "to": "heavy", "by": "developer"}]
    found = uses(AuditRecord(mode="heavy", modeHistory=history).record())
    modes = {name: (use.runs, use.seconds, use.changes) for (group, name), use in found.items() if group == "mode"}
    assert modes == {
        "light": (1, 0, {"raised from": 1, "raised to": 0}),
        "medium": (1, 0, {"raised from": 1, "raised to": 1}),
        "heavy": (1, 1800, {"raised from": 0, "raised to": 1}),
    }
    assert found[("mode", "light")].tokens == ()


def test_unknown_mode_names_are_ignored():
    found = uses(AuditRecord(modeHistory=[{"from": "tiny", "to": "medium"}]).record())
    assert [name for group, name in found if group == "mode"] == ["medium"]
    assert found[("mode", "medium")].changes == {"raised from": 0, "raised to": 1}


def test_a_tier_has_the_dev_stage_runs_with_that_tier():
    stages = [
        {"stage": "dev", "tier": "workhorse", "minutes": 5, "tokens": TOKENS},
        {"stage": "dev", "tier": "pawn", "minutes": 1},
        "review",
        {"stage": "fix-review", "tier": "workhorse", "minutes": 2},
        {"stage": "fix-pr", "minutes": 3},
    ]
    found = uses(AuditRecord(stages=stages).record())
    tiers = {name: (use.runs, use.seconds, use.tokens) for (group, name), use in found.items() if group == "tier"}
    assert tiers == {"workhorse": (2, 420, (TOKENS, None)), "pawn": (1, 60, (None,))}


def test_promotions_and_demotions_come_from_the_tier_history():
    history = [{"from": "pawn", "to": "workhorse"}, {"from": "workhorse", "to": "godzilla"}, {"from": "godzilla", "to": "pawn"}, {"from": "pawn", "to": "ogre"}]
    found = uses(AuditRecord(devTierHistory=history).record())
    tiers = {name: use.changes for (group, name), use in found.items() if group == "tier"}
    assert tiers == {
        "pawn": {"promoted from": 1, "promoted to": 0, "demoted from": 0, "demoted to": 1},
        "workhorse": {"promoted from": 1, "promoted to": 1, "demoted from": 0, "demoted to": 0},
        "godzilla": {"promoted from": 0, "promoted to": 1, "demoted from": 1, "demoted to": 0},
    }
    godzilla = found[("tier", "godzilla")]
    assert (godzilla.runs, godzilla.seconds, godzilla.tokens) == (0, 0, ())


def test_a_version_1_record_keeps_what_it_holds_and_marks_the_rest_unknown():
    record = AuditRecord(
        mode="heavy",
        design=RAN,
        tasks=[{"task": "T1", "tier": "pawn"}, {"task": "T2", "tier": "ogre"}],
        devTier="workhorse",
        devTierHistory=[{"from": "pawn", "to": "workhorse"}],
        modeHistory=[{"from": "medium", "to": "heavy"}],
        decisions={"count": 1, "byStage": {"spec": 1}},
        findings=[AuditRecord().finding(important=2)],
    ).v1_record()
    found = uses(record, DESIGN)
    assert list(found) == [
        ("stage", "spec"),
        ("stage", "design"),
        ("stage", "plan"),
        ("stage", "dev"),
        ("stage", "review"),
        ("mode", "heavy"),
        ("mode", "medium"),
        ("tier", "workhorse"),
        ("tier", "pawn"),
    ]
    for (group, _), step in found.items():
        assert step.complete is False
        assert (step.seconds, step.tokens) == (None, None)
        assert step.runs == (1 if group == "mode" else None)
    assert found[("stage", "spec")].changes == {"decisions": 1}
    assert found[("stage", "design")].changes == {"other concept": 0, "revisions": 0}
    assert found[("stage", "review")].changes["important"] == 2
    assert found[("mode", "medium")].changes == {"raised from": 1, "raised to": 0}
    assert found[("tier", "pawn")].changes["promoted from"] == 1


def test_a_version_1_medium_record_has_no_spec_design_or_review_it_did_not_run():
    found = uses(AuditRecord(reviewRounds=0, findings=[], devTier=None).v1_record())
    assert list(found) == [("stage", "plan"), ("stage", "dev"), ("mode", "medium")]


def test_a_version_2_record_without_stage_runs_is_read_like_version_1():
    found = uses(AuditRecord(stages=[]).record())
    assert list(found) == [("stage", "plan"), ("stage", "dev"), ("stage", "review"), ("mode", "medium"), ("tier", "workhorse")]
    assert all(step.complete is False and step.seconds is None for step in found.values())


# --- the uses of one step -----------------------------------------------------


@pytest.mark.parametrize(("runs", "result"), [(9, "too few runs"), (10, "no-effect"), (11, "no-effect")])
def test_no_effect_needs_the_window_in_runs(runs, result):
    assert StepAudit([use(changes={"critical": 0}) for _ in range(runs)], 10).result == result


def test_the_default_window_is_ten():
    assert StepAudit.WINDOW == 10


@pytest.mark.parametrize(
    ("step", "result"),
    [
        (use(changes=None, complete=False), "not measured"),
        (use(changes={"critical": 1, "important": None}, complete=False), "changed"),
        (use(changes={"critical": 0}, complete=False), "unknown"),
        (use(changes={"critical": 0, "important": None}), "unknown"),
        (use(changes={"critical": 0, "rounds": 3}), "too few runs"),
        (use(runs=10, changes={"critical": 0, "rounds": 3}), "no-effect"),
    ],
)
def test_the_first_matching_result_wins(step, result):
    assert StepAudit([step], 10).result == result


def test_rounds_are_printed_and_never_count_as_a_change():
    audit = StepAudit([use(runs=2, changes={"critical": 0, "rounds": 2})], 2)
    assert (audit.cells[3], audit.result) == ("critical 0, rounds 2", "no-effect")


def test_the_window_takes_the_newest_uses_until_their_known_runs_reach_it():
    quiet, loud = use(runs=2, changes={"critical": 0}), use(runs=1, changes={"critical": 4})
    unknown = use(runs=None, changes={"critical": 0}, complete=False)
    assert StepAudit([quiet, loud], 2).result == "no-effect"
    assert StepAudit([quiet, loud], 3).result == "changed"
    assert StepAudit([quiet, loud], 2).cells[0] == "2"
    assert StepAudit([quiet, unknown, quiet, loud], 4).result == "unknown"
    assert StepAudit([quiet, unknown, quiet, loud], 4).cells[0] == "4 + unknown"


def test_cells_say_which_parts_are_unknown():
    known = StepUse("stage", "review", runs=1, seconds=3900, tokens=(TOKENS, None), changes={"critical": 1}, complete=True)
    unknown = StepUse("stage", "review", runs=None, seconds=None, tokens=None, changes={"critical": None}, complete=False)
    assert StepAudit([known], 10).cells == ["1", "1h 05m", "100 / 10 + unknown", "critical 1"]
    assert StepAudit([known, unknown], 10).cells == ["1 + unknown", "1h 05m + unknown", "100 / 10 + unknown", "critical 1 + unknown"]
    assert StepAudit([unknown], 10).cells == ["unknown", "unknown", "unknown", "critical unknown"]


def test_cells_of_a_step_without_runs_or_without_a_measure():
    nothing = StepUse("tier", "godzilla", runs=0, seconds=59, tokens=(), changes=None, complete=True)
    assert StepAudit([nothing], 10).cells == ["0", "0h 00m", "0 / 0", "-"]


# --- the table ----------------------------------------------------------------


def test_no_tickets_give_the_header_only():
    assert ScaffoldingAudit([], 10).table() == HEADER


def test_the_rows_are_in_the_order_of_stages_modes_and_tiers():
    stages = ["review", {"stage": "dev", "tier": "pawn"}, "plan", {"stage": "dev", "tier": "godzilla"}, "spec"]
    tickets = [AuditTicket(AuditRecord(mode="light", stages=stages).record()), AuditTicket(AuditRecord("PROJ-2", mode="heavy").record())]
    assert list(rows(tickets)) == ["stage spec", "stage plan", "stage dev", "stage review", "mode heavy", "mode light", "tier godzilla", "tier workhorse", "tier pawn"]


def test_a_row_of_a_review_that_found_nothing():
    assert rows(reviewed(10))["stage review"] == ["10", "1h 40m", "unknown", "critical 0, important 0, minor 0, rounds 10", "no-effect"]


@pytest.mark.parametrize(("window", "count", "result"), [(10, 9, "too few runs"), (10, 10, "no-effect"), (3, 2, "too few runs"), (3, 3, "no-effect")])
def test_a_review_that_never_found_anything_is_no_effect_from_the_window_on(window, count, result):
    assert rows(reviewed(count), window)["stage review"][4] == result


def test_several_runs_of_a_step_in_one_ticket_count_as_runs():
    tickets = reviewed(1, stages=["review", "review", "review"])
    assert rows(tickets, 3)["stage review"][0] == "3"
    assert rows(tickets, 3)["stage review"][4] == "no-effect"


def test_an_old_finding_counts_only_inside_the_window():
    old = reviewed(1, start=1, findings=[AuditRecord().finding(important=1)])
    newer = reviewed(2, start=2)
    assert rows([*newer, *old], 2)["stage review"][4] == "no-effect"
    assert rows([*newer, *old], 3)["stage review"][4] == "changed"


def test_a_version_1_ticket_in_the_window_is_never_no_effect():
    v1 = AuditTicket(AuditRecord("PROJ-9").v1_record())
    assert rows([v1] * 12)["stage review"] == ["unknown", "unknown", "unknown", "critical 0, important 0, minor 0, rounds 12", "unknown"]
    mixed = [*reviewed(2), v1, *reviewed(9, start=20)]
    assert rows(mixed)["stage review"][0] == "10 + unknown"
    assert rows(mixed)["stage review"][4] == "unknown"
    assert rows([*reviewed(10), v1])["stage review"][4] == "no-effect"


def test_partial_tokens_are_summed_and_marked():
    tickets = reviewed(1, stages=[{"stage": "review", "tokens": TOKENS}, {"stage": "review", "tokens": TOKENS}]) + reviewed(1, start=2)
    assert rows(tickets)["stage review"][2] == "200 / 20 + unknown"


def test_a_promotion_marks_both_tiers_changed():
    tickets = reviewed(1, stages=[{"stage": "dev", "tier": "pawn"}, {"stage": "dev", "tier": "workhorse"}], devTierHistory=[{"from": "pawn", "to": "workhorse"}])
    table = rows(tickets)
    assert table["tier pawn"][3:] == ["promoted from 1, promoted to 0, demoted from 0, demoted to 0", "changed"]
    assert table["tier workhorse"][4] == "changed"


def test_a_mode_never_raised_is_no_effect():
    assert rows(reviewed(10))["mode medium"][3:] == ["raised from 0, raised to 0", "no-effect"]
