"""The rules of a guidance file (GuidanceFile.rules, GuidanceRule)."""

import pytest

from gated_dev.guidance.guidance_file import GuidanceFile


def rules(role, text):
    return GuidanceFile(f"docs/workflow/guidance/{role}.md", role, text).rules()


def test_a_one_line_rule():
    (rule,) = rules("plan", "# Guidance: plan\n\nFree text.\n\n- **G-plan-1** Name the migration. (manual)\n")
    assert (rule.id, rule.line, rule.section) == ("G-plan-1", 5, None)
    assert rule.text == "**G-plan-1** Name the migration. (manual)"


def test_a_rule_with_indented_continuation_lines():
    text = "# Guidance: dev\n\n- **G-dev-1** A new API handler gets\n  a contract test next to it,\n\t in the same commit. (manual)\n- **G-dev-2** Next. (manual)\n"
    first, second = rules("dev", text)
    assert first.text == "**G-dev-1** A new API handler gets a contract test next to it, in the same commit. (manual)"
    assert (first.line, second.line) == (3, 6)


def test_origin_manual_and_retro():
    text = "# Guidance: plan\n\n- **G-plan-1** One. (manual)\n- **G-plan-2** Two. (retro-3: PROJ-1, PROJ-2)\n- **G-plan-3** Three. (retro-3: PROJ-1, PROJ-1)\n"
    manual, retro, twice = rules("plan", text)
    assert (manual.origin, manual.manual, manual.retro, manual.keys) == ("manual", True, None, ())
    assert (retro.origin, retro.manual, retro.retro, retro.keys) == ("retro-3: PROJ-1, PROJ-2", False, 3, ("PROJ-1", "PROJ-2"))
    assert twice.keys == ("PROJ-1", "PROJ-1")


def test_a_rule_without_a_known_origin_has_no_retro_data():
    (rule,) = rules("plan", "# Guidance: plan\n\n- **G-plan-1** One. (whatever)\n")
    assert (rule.manual, rule.retro, rule.keys) == (False, None, ())
    (bare,) = rules("plan", "# Guidance: plan\n\n- **G-plan-1** One.\n")
    assert bare.origin is None


def test_body_has_neither_id_nor_origin():
    (rule,) = rules("plan", "# Guidance: plan\n\n- **G-plan-1** Split (big) tasks\n  in two. (retro-1: PROJ-1, PROJ-2)\n")
    assert rule.body == "Split (big) tasks in two."
    (bare,) = rules("plan", "# Guidance: plan\n\n- **G-plan-1** No origin here.\n")
    assert bare.body == "No origin here."


def test_section_of_dev_rules():
    text = "# Guidance: dev\n\n- **G-dev-1** All. (manual)\n\n## pawn\n\n- **G-dev-2** Pawn only. (manual)\n\n## godzilla\n- **G-dev-3** Godzilla. (manual)\n"
    assert [(r.id, r.section) for r in rules("dev", text)] == [("G-dev-1", None), ("G-dev-2", "pawn"), ("G-dev-3", "godzilla")]


def test_items_without_a_valid_id_are_left_out():
    text = "# Guidance: plan\n\n- A rule without an id. (manual)\n- **G-dev-1** Other role. (manual)\n- **G-plan-0** Zero. (manual)\n- **G-plan-2** Fine. (manual)\n- **G-plan-2** Duplicate. (manual)\n"
    assert [(r.id, r.line) for r in rules("plan", text)] == [("G-plan-2", 6)]


def test_an_empty_file_has_no_rules():
    assert rules("plan", "") == []
    assert rules("plan", "  \n\n") == []


def test_normalised_is_the_same_for_the_same_rule_wrapped_differently():
    one = rules("plan", "# Guidance: plan\n\n- **G-plan-1** Split big tasks in two. (manual)\n")[0]
    wrapped = rules("plan", "# Guidance: plan\n\n- **G-plan-1** Split big\n  tasks   in\n  two. (manual)\n")[0]
    assert one.text != wrapped.text
    assert one.normalised == wrapped.normalised == "**G-plan-1** Split big tasks in two. (manual)"
    other = rules("plan", "# Guidance: plan\n\n- **G-plan-1** Split big tasks in three. (manual)\n")[0]
    assert other.normalised != one.normalised


def test_origin_bootstrap_and_its_evidence():
    text = "# Guidance: plan\n\n- **G-plan-1** One. (bootstrap: Makefile, #12,\n  src/app)\n- **G-plan-2** Two. (bootstrap: #7)\n"
    mixed, single = rules("plan", text)
    assert (mixed.bootstrap, mixed.manual, mixed.retro, mixed.keys) == (True, False, None, ())
    assert mixed.evidence == ("Makefile", "#12", "src/app")
    assert (single.bootstrap, single.evidence) == (True, ("#7",))
    assert mixed.body == "One."


def test_other_and_malformed_origins_have_no_evidence():
    text = "# Guidance: plan\n\n" + "".join(
        f"- **G-plan-{n}** Rule. {origin}\n" for n, origin in enumerate(["(manual)", "(retro-1: PROJ-1)", "(bootstrap:)", "(bootstrap: a b)"], 1)
    )
    assert [(r.bootstrap, r.evidence) for r in rules("plan", text)] == [(False, ())] * 4


def test_free_text_is_every_line_between_the_title_and_the_first_rule_or_section():
    text = "# Guidance: dev\n\nFree text.  \n  indented\n<!-- a comment -->\n\n## pawn\n\n- **G-dev-1** One\n  rule. (manual)\n"
    assert GuidanceFile("dev.md", "dev", text).free_text() == [(3, "Free text."), (4, "  indented"), (5, "<!-- a comment -->")]


@pytest.mark.parametrize("text", ["", " \n\n", "# Guidance: dev\n", "# Guidance: dev\n\n- **G-dev-1** One\n  rule. (manual)\n"])
def test_a_file_without_free_text(text):
    assert GuidanceFile("dev.md", "dev", text).free_text() == []
