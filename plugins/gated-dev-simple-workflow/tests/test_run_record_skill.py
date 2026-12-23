"""The run record contract in the orchestrator skill and the reviewer agent (SKILL.md sections 3, 4, 9, 9a, 9b, 9e)."""

import json
import re

from gated_dev.run_record.run_record import RunRecord
from gd_testkit import GD, HISTORY
from gd_testkit.release_notes import ReleaseNotes

SKILL = GD / "skills" / "ticket" / "SKILL.md"
REVIEWER = GD / "agents" / "ticket-reviewer.md"
README = GD / "README.md"
CONFIG_MD = GD / "skills" / "ticket" / "references" / "config.md"
PIPELINE_SPEC = GD / "skills" / "ticket" / "references" / "pipeline-spec.md"
RUN_JSON_ROW = re.compile(r"^\| `run.json` \| orchestrator[^|]*\| in the complete stage and after each PR feedback round \|$", re.MULTILINE)
WRITE_COMMAND = 'scripts/run_record.py" write --state'


def _text(path) -> str:
    return path.read_text(encoding="utf-8")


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


def test_rules_everywhere_keep_the_new_state_keys_and_name_the_script():
    rules = _text(SKILL).split("Rules that hold everywhere:")[1].split("## 0. Configuration")[0]
    for needle in ("`startedAt`", "`guidanceCommit`", "`guidanceFiles`", "`stageRuns`", "`scripts/run_record.py`"):
        assert needle in rules, needle


def test_kickoff_writes_started_at_and_the_guidance_commit():
    step = _step(_section(_text(SKILL), "3. Kickoff"), 6)
    for needle in ("`startedAt`", "`guidanceCommit`", "`guidanceFiles: []`", "`stageRuns: []`", "log -1 --format=%H -- <workflowDir>/guidance/"):
        assert needle in step, needle


def test_prompt_guidance_appends_the_file_to_guidance_files():
    text = _subsection(_section(_text(SKILL), "4. Stage prompt and result handling"), "Prompt")
    guidance = text.split("**Project guidance**")[1].split("**Dev tier.**")[0]
    assert "state.guidanceFiles" in guidance
    assert "<role>.md" in guidance


def test_scope_check_makes_run_json_the_orchestrators_file():
    scope = _subsection(_section(_text(SKILL), "4. Stage prompt and result handling"), "Scope check")
    assert "run.json" in scope
    assert "section 9a" in scope


def _complete() -> str:
    return _section(_text(SKILL), "9a. Complete")


def test_run_record_step_sits_between_verification_and_the_clean_tree_check():
    text = _complete()
    verification = text.index("1. Run the `## Verification`")
    write = text.index(WRITE_COMMAND)
    commit = text.index("docs(<KEY>): add run record")
    clean = text.index("The tree must be clean")
    push = text.index("git -C <wt> push -u origin")
    assert verification < write < commit < clean < push


def test_run_record_step_is_step_two_and_the_later_steps_are_renumbered():
    text = _complete()
    assert _step(text, 2).startswith("2. **Run record.**")
    assert _step(text, 3).startswith("3. The tree must be clean")
    assert _step(text, 4).startswith("4. Write the PR body")
    assert _step(text, 5).startswith("5. Open the PR")
    assert _step(text, 6).startswith("6. Set `stage:")
    assert "\n7. " not in text


def test_run_record_step_rules():
    step = _step(_complete(), 2)
    for needle in (
        "`unchanged`",
        "git -C <wt> status --porcelain -- <file>",
        "docs(<KEY>): update run record",
        "Requires Python 3.14+",
        'stage: "run-record"',
        "`state.warnings`",
        "not a stop",
    ):
        assert needle in step, needle


def test_both_delivery_paths_carry_the_run_record_commit():
    step = _step(_complete(), 3)
    assert "go to section 9e now; steps 4 to 6 do not run" in step
    assert "push -u origin" in step


def test_spec_and_plan_bullet_links_run_json():
    body = _step(_complete(), 4)
    bullet = next(line for line in body.splitlines() if line.startswith("   - `## Spec & plan`"))
    assert "run.json" in bullet


def test_address_review_writes_the_record_before_the_push():
    text = _section(_text(SKILL), "9b. Address PR review (`--address-review`)")
    assert "docs(<KEY>): update run record" in text
    assert text.index("docs(<KEY>): update run record") < text.index("push with a plain")
    step5 = _step(text, 5)
    assert "run record" in step5


def test_resume_of_stage_complete_makes_no_empty_commit():
    text = _section(_text(SKILL), "9. Resume")
    assert "run record" in text
    assert "no empty commit" in text


def test_auto_merge_fallback_continues_at_the_run_record_step():
    text = _section(_text(SKILL), "9e. Auto-merge into the base branch")
    assert "continue at section 9a step 2 (run record, push and PR;" in text
    assert "entered from section 9a step 3" in text
    assert "the PR title of section 9a step 5" in text


def test_section_references_point_at_the_renumbered_steps():
    text = _text(SKILL)
    holder = _step(_complete(), 4)
    assert "Spec & plan" in holder
    pr_body_row = next(line for line in text.splitlines() if line.startswith("| `pr-body` |"))
    assert "section 9a step 4" in pr_body_row
    assert "section 9a step 3" not in pr_body_row
    assert "section 9a, step 1" in text
    for match in re.finditer(r"section 9a,? step (\d+)", text):
        assert 1 <= int(match.group(1)) <= 6, match.group(0)


def test_reviewer_names_run_json_as_orchestrator_only():
    task = _text(REVIEWER).split("## Your task")[1]
    line = next(line for line in task.splitlines() if "run.json" in line)
    assert "orchestrator" in line
    assert "docs(<KEY>): add run record" in line
    assert "`## Critical` finding" in line


def test_config_md_lists_run_json_before_state_json():
    text = _text(CONFIG_MD)
    match = RUN_JSON_ROW.search(text)
    assert match
    assert match.start() < text.index("| `state.json` |")


def test_readme_lists_run_json_in_the_files_table_and_the_parts_table():
    text = _text(README)
    assert RUN_JSON_ROW.search(text)
    assert "| Run record (`scripts/run_record.py`) |" in text


def test_the_history_has_a_run_record_section():
    text = _text(HISTORY)
    heading = ReleaseNotes(text, json.loads(_text(GD / ".claude-plugin" / "plugin.json"))["version"]).heading("Run record")
    notes = text.split(heading)[1]
    assert "RunRecord" in notes
    for needle in ("scripts/run_record.py", "no absolute path"):
        assert needle in _text(README), needle


def test_pipeline_spec_names_the_run_record_and_the_new_state_keys():
    text = _text(PIPELINE_SPEC)
    for needle in ("`startedAt`", "`guidanceCommit`", "`guidanceFiles`", "`run.json`", "### Run record (`run.json`)"):
        assert needle in text, needle
    complete_row = next(line for line in text.splitlines() if line.startswith("| complete |"))
    assert "run.json" in complete_row
    review_row = next(line for line in text.splitlines() if line.startswith("| addressing_review |"))
    assert "run.json" in review_row


def test_pipeline_spec_shape_block_lists_exactly_the_record_keys_in_order():
    blocks = re.findall(r"```json\n(.*?)```", _text(PIPELINE_SPEC), re.DOTALL)
    block = next(block for block in blocks if '"pluginVersion"' in block)
    assert tuple(json.loads(block)) == RunRecord.KEYS


def test_no_new_config_key():
    template = json.loads(_text(GD / "templates" / "config.json"))
    assert not any("run" in key.lower() and "record" in key.lower() for key in template)


def _prompt() -> str:
    return _subsection(_section(_text(SKILL), "4. Stage prompt and result handling"), "Prompt")


def _stage_runs_paragraph() -> str:
    text = _prompt()
    assert "**Stage runs.**" in text
    return text.split("**Stage runs.**")[1].split("\n\n")[0]


def test_prompt_has_a_stage_runs_paragraph_after_the_spawn_sentence():
    text = _prompt()
    order = ["Spawn with the Agent tool", "**Wait for the agent.**", "**Stage runs.**", "**Project guidance**"]
    assert [text.index(marker) for marker in order] == sorted(text.index(marker) for marker in order)


def test_stage_runs_paragraph_names_the_entry_and_the_rules():
    paragraph = _stage_runs_paragraph()
    for needle in (
        "`state.stageRuns`",
        "`startedAt`",
        "`finishedAt`",
        "`model`",
        "`tier`",
        "`tokens`",
        "`fix-review`",
        "`fix-pr`",
        "section 9b",
        "never estimate",
        "`null`",
        "section 9a step 2",
    ):
        assert needle in paragraph, needle


def test_pipeline_spec_state_block_has_stage_runs():
    text = _text(PIPELINE_SPEC)
    state_block = next(block for block in re.findall(r"```json\n(.*?)```", text, re.DOTALL) if '"guidanceFiles"' in block)
    assert '"stageRuns"' in state_block
    assert "`stageRuns`" in text
    assert "counts as `[]`" in text


def _record_block() -> dict:
    blocks = re.findall(r"```json\n(.*?)```", _text(PIPELINE_SPEC), re.DOTALL)
    return json.loads(next(block for block in blocks if '"pluginVersion"' in block))


def test_pipeline_spec_record_block_is_version_2_with_stages_and_applied_guidance():
    record = _record_block()
    assert record["version"] == RunRecord.VERSION == 2
    assert len(record["stages"]) >= 1
    assert all(tuple(stage) == RunRecord.STAGE_KEYS for stage in record["stages"])
    assert tuple(record["guidance"]) == ("commit", "files", "applied")


def test_pipeline_spec_describes_the_version_2_sources_reader_and_outcome():
    text = _subsection(_text(PIPELINE_SPEC), "Run record (`run.json`)")
    for needle in (
        "`state.stageRuns`",
        "`## Guidance applied`",
        "`guidance.applied`",
        "`stages: []`",
        "`guidance.applied: {}`",
        "versions 1 and 2",
        "`run_record.py outcome`",
        "`retro.outcomeDays`",
        "`Ticket-Merge:`",
        "`ciFailedAfterMerge`",
        "`reverted`",
        "`followUpFixes`",
    ):
        assert needle in text, needle
    assert "never written to `run.json`" in text
