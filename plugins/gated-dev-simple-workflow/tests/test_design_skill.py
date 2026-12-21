"""The design stage in the orchestrator skill: stage table, rules, H8, state, prompts, scope, fallback, resume, status and PR body (SKILL.md)."""

import re

from gd_testkit import GD

SKILL = GD / "skills" / "ticket" / "SKILL.md"
DESIGN_SECTION = "5a. Design stage and the design choice (H8)"
DESIGN_ROW = "| design | `gated-dev-simple-workflow:ticket-designer` | `design.md`, `design/` |"


def _text() -> str:
    return SKILL.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _subsection(text: str, heading: str) -> str:
    match = re.search(rf"^### {re.escape(heading)}\n(.*?)(?=\n##|\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _step(section: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", section, re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(0)


def _design() -> str:
    return _section(_text(), DESIGN_SECTION)


def _plan() -> str:
    return _section(_text(), "6. Plan stage and the plan gate (H2)")


def _prompt() -> str:
    return _subsection(_section(_text(), "4. Stage prompt and result handling"), "Prompt")


def test_stage_table_has_the_design_row_between_spec_and_plan():
    lines = _text().splitlines()
    spec = next(i for i, line in enumerate(lines) if line.startswith("| spec | `gated-dev-simple-workflow:ticket-spec`"))
    assert lines[spec + 1] == DESIGN_ROW
    assert lines[spec + 2].startswith("| plan | `gated-dev-simple-workflow:ticket-planner`")


def test_intro_names_the_design_stage_and_h8():
    intro = _text().split("Rules that hold everywhere:")[0]
    for needle in ("spec → design → plan", "design → plan", "H8", "H1 to H8", "section 5a"):
        assert needle in intro, needle


def test_rules_everywhere_keep_the_design_key():
    rules = _text().split("Rules that hold everywhere:")[1].split("## 0. Configuration")[0]
    assert "`design`" in rules


def test_design_section_sits_between_the_spec_and_the_plan_sections():
    text = _text()
    spec = text.index("\n## 5. Spec stage")
    design = text.index(f"\n## {DESIGN_SECTION}")
    plan = text.index("\n## 6. Plan stage")
    assert spec < design < plan


def test_design_rules_are_in_order_front_matter_config_spec_kickoff_fallback():
    text = _step(_design(), 1)
    order = [
        text.index("Front matter `design: true`"),
        text.index("`design.when`"),
        text.index("`## Design`"),
        text.index("judgement at kickoff"),
        text.index("post-plan fallback"),
    ]
    assert order == sorted(order)
    for needle in ('`by: "frontMatter"`', '`by: "config"`', '`by: "spec"`', '`by: "kickoff"`', '`by: "fallback"`', "`design.rules`"):
        assert needle in text, needle


def test_design_rules_say_when_the_state_is_written():
    text = _step(_design(), 1)
    for needle in ("`state.design`", "rule a or b says no", "`needed: yes - <reason>`", "`needed: no - <reason>`", "When unsure: no", "no design stage"):
        assert needle in text, needle
    for key in ("`needed`", "`reason`", "`by`", "`concept`", "`revisions`", "`autoApproved`"):
        assert key in text, key


def test_design_section_raises_a_light_run_to_medium():
    text = _step(_design(), 2)
    for needle in ("R6", "`by: design`", "stage `design`", "medium"):
        assert needle in text, needle


def test_design_stage_checks_the_designer_result():
    text = _step(_design(), 3)
    for needle in (
        "Stage `design`",
        "ticket-designer",
        "`### Concept <A|B|C>: <name>`",
        "`## Recommendation`",
        "`design/concept-<letter>.html`",
        "`design.mockups`",
        "failed run",
        "scope check",
        "H3",
    ):
        assert needle in text, needle


def test_design_choice_asks_h8_with_the_concepts_revise_and_abort():
    text = _step(_design(), 4)
    for needle in ('`stage: "awaiting_design_choice"`', "**H8**", "recommended", "**Abort**", "**Revise**", "at most four options", "`design.md`", "mockup"):
        assert needle in text, needle


def test_concept_chosen_records_the_choice_and_runs_the_events():
    text = _step(_design(), 5)
    for needle in ('question: "design choice"', "`decisions.md`", "`state.design.concept`", "`Chosen: <L>`", "format `design.md`", '`stage: "plan"`', "section 6"):
        assert needle in text, needle
    assert text.index("**Tracker `design-done`**") < text.index("**Event `design-done`**")


def test_revise_reruns_the_designer_with_feedback_and_counts_the_rounds():
    text = _step(_design(), 6)
    for needle in ("`FEEDBACK:`", "`state.design.revisions`", "overwrites `design.md`", "H8 again", '`stage: "design"`', "No round limit"):
        assert needle in text, needle


def test_abort_goes_to_section_10():
    assert "section 10" in _step(_design(), 7)


def test_auto_choice_takes_the_recommendation_and_answers_nothing_else():
    text = _step(_design(), 8)
    for needle in (
        "`design.autoApprove`",
        "Auto-choice skipped: <reason>",
        "Design auto-chosen: Concept <L> (design.autoApprove)",
        "auto-approved (design.autoApprove): Concept <L>",
        "`state.design.autoApproved: true`",
        "never answers H1 to H7",
        "`autoApprovePlan`",
    ):
        assert needle in text, needle


def test_section_0a_lists_design_done_after_spec_done():
    rows = [line for line in _section(_text(), "0a. Project rules (`orchestratorRules`)").splitlines() if line.startswith("| `")]
    events = [row.split("`")[1] for row in rows]
    assert events.index("design-done") == events.index("spec-done") + 1
    row = rows[events.index("design-done")]
    assert "H8" in row
    assert "`Chosen:`" in row


def test_config_defaults_list_the_design_model_and_object():
    text = _section(_text(), "0. Configuration and host")
    assert "design: opus" in text
    for needle in ("`design` `{when: auto, paths: [], rules: [], systemDocs: [], mockups: true, autoApprove: false}`", "`always`, `never` or `auto`", "config error"):
        assert needle in text, needle


def test_status_prints_the_design_and_its_files():
    text = _section(_text(), "2. Status (read-only)")
    for needle in ("`design`", "`concept`", "`revisions`", "`autoApproved`", "`design.md`", "`design/*`", "`awaiting_design_choice`", "no design stage"):
        assert needle in text, needle


def test_kickoff_reads_the_design_front_matter_and_decides_the_design():
    step = _step(_section(_text(), "3. Kickoff"), 1)
    for needle in ("`design:`", "**Design.**", "Design: <yes|no> (<reason>)", "section 5a"):
        assert needle in step, needle


def test_kickoff_state_names_the_design_stage_and_the_raise():
    step = _step(_section(_text(), "3. Kickoff"), 6)
    for needle in ('`"design"`', "`design`", 'by: "design"', 'stage: "design"', "R6", "`startedAt`", "`guidanceCommit`"):
        assert needle in step, needle


def test_kickoff_continues_with_the_design_stage():
    assert "section 5a" in _step(_section(_text(), "3. Kickoff"), 11)


def test_prompt_has_the_design_lines():
    text = _prompt()
    for needle in ("DESIGN_CONCEPT=<letter>", "DESIGN_MOCKUPS=true|false", "DESIGN_SYSTEM_DOCS:", "ticket-designer", "Revise (H8)", "`design`"):
        assert needle in text, needle
    block = text.split("```")[1]
    assert block.index("DESIGN_CONCEPT=") < block.index("DECISIONS:")
    assert "state.design.concept" in block


def test_prompt_names_the_design_model_and_guidance_role():
    text = _prompt()
    assert "`design`, `plan`" in text
    guidance = text.split("**Project guidance**")[1].split("**Dev tier.**")[0]
    assert "the designer `design`" in guidance


def test_scope_check_limits_the_designer_to_design_md_and_design_dir():
    text = _subsection(_section(_text(), "4. Stage prompt and result handling"), "Scope check")
    for needle in ("design stage", "`design.md`", "`design/`", "git hash-object", "--untracked-files=all", "H7", "every designer run"):
        assert needle in text, needle


def test_raising_the_mode_lists_r6_by_design():
    text = _subsection(_section(_text(), "4. Stage prompt and result handling"), "Raising the mode")
    for needle in ("R1 to R6", "`design` for R6", "`design`", "`autoMerge`"):
        assert needle in text, needle


def test_spec_stage_applies_rule_c():
    text = _section(_text(), "5. Spec stage")
    for needle in ("`## Design`", "`needed: yes - <reason>`", 'by: "spec"', '`stage: "design"`', "Design: not needed (<reason>)", "section 5a"):
        assert needle in text, needle
    assert text.index("**Event `spec-done`**") < text.index("then section 5a")


def test_plan_stage_passes_the_concept_and_has_the_guarded_fallback():
    text = _plan()
    assert "`DESIGN_CONCEPT=`" in text
    fallback = text.split("**Design fallback**")[1].split("Then set `stage: \"awaiting_plan_approval\"`")[0]
    for needle in (
        "`state.design` is absent",
        "`design needed: <reason>`",
        "`design.paths`",
        'by: "fallback"',
        "R6",
        "at most once per run",
        "the planner runs again",
        "section 5a",
    ):
        assert needle in fallback, needle


def test_h2_shows_the_chosen_design():
    assert "Design: Concept <L> (<name>)" in _plan()


def test_approve_commits_design_md_and_the_design_dir():
    approve = _plan().split("- **Approve:**")[1]
    step = next(line for line in approve.splitlines() if line.strip().startswith("2. Format"))
    assert "`design.md`" in step
    assert "`design/`" in step


def test_review_stage_checks_the_chosen_concept():
    text = _section(_text(), "8. Review stage and loop")
    assert "matches the chosen concept" in text
    assert "`## Important`" in text


def test_resume_handles_both_design_stages():
    text = _section(_text(), "9. Resume")
    step2 = _step(text, 2)
    assert "`design`" in step2 and "`awaiting_design_choice`" in step2
    step3 = _step(text, 3)
    assert "Stage `awaiting_design_choice`: H8 again" in step3
    assert "Stage `design`: section 5a" in step3
    assert "`FEEDBACK:`" in step3


def test_pr_body_names_and_links_the_design():
    body = _step(_section(_text(), "9a. Complete"), 4)
    summary = next(line for line in body.splitlines() if line.startswith("   - `## Summary`"))
    assert "chosen by the developer" in summary
    assert "not chosen by a person" in summary
    links = next(line for line in body.splitlines() if line.startswith("   - `## Spec & plan`"))
    assert "design.md" in links
    assert "design/" in links
