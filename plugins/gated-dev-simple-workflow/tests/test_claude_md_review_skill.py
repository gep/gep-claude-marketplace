"""The CLAUDE.md review: the `claude-md-steward` agent and the `/claude-md-review` skill text."""

import json
import re
from pathlib import Path

import pytest

from gated_dev.maint.maint_cli import MaintCli
from gd_testkit import GD
from gd_testkit.release_notes import ReleaseNotes

AGENT = GD / "agents" / "claude-md-steward.md"
REPORT_HEADINGS = ("## Window", "## Findings", "## Changes", "## Proposed, not applied", "## Notes for the retrospective")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    """The body under the first `## ` heading that starts with `heading`, up to the next `## ` heading outside a code fence."""
    body: list[str] | None = None
    fenced = False
    for line in text.splitlines():
        if body is None:
            if line.startswith(f"## {heading}"):
                body = []
            continue
        if line.startswith("```"):
            fenced = not fenced
        elif line.startswith("## ") and not fenced:
            break
        body.append(line)
    assert body is not None, heading
    return "\n".join(body) + "\n"


def _frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match
    return dict(line.split(": ", 1) for line in match.group(1).splitlines())


# --- the agent --------------------------------------------------------------------


def test_agent_frontmatter():
    meta = _frontmatter(_text(AGENT))
    assert meta["name"] == "claude-md-steward"
    assert meta["model"] == "sonnet"
    assert meta["effort"] == "high"
    assert meta["disallowedTools"] == "NotebookEdit"
    assert meta["description"].endswith("Use only when the /claude-md-review skill launches it.")


def test_agent_prompt_contract_lines():
    contract = _section(_text(AGENT), "Prompt contract")
    for line in ("WORKTREE=", "REPORT=", "BASE_REF=", "BASE_COMMIT=", "WINDOW_SINCE=", "WINDOW_TO=", "CORPUS=", "TARGETS:", "BUDGET=", "RETRO_NOTES:", "DRY_RUN=", "FEEDBACK:"):
        assert f"- `{line}" in contract, line
    assert "end with a `NEEDS_DECISION` block" in contract


def test_agent_final_line_contract():
    final = _section(_text(AGENT), "Final line")
    assert "RESULT: OK <REPORT>\nCHANGED: <n>" in final
    assert "NEEDS_DECISION\nstage: claude-md\n" in final
    assert "`0` when none" in final


def test_agent_rules_for_edits():
    text = _text(AGENT)
    rules = _section(text, "Rules for edits")
    for needle in ("<!-- gated-dev: keep -->", "<!-- gated-dev: end -->", '"(binding)"', "`BUDGET`", "## Notes for the retrospective", "/init", "## Proposed, not applied"):
        assert needle in rules, needle
    for needle in ("secrets", "tokens", "internal URLs", "personal data", "absolute local paths", "proof that it is stale", "Never create a CLAUDE.md", "When in doubt, report instead of editing", "`DRY_RUN=1`"):
        assert needle in rules, needle


def test_agent_never_ends_a_claude_md_above_the_line_limit():
    rules = _section(_text(AGENT), "Rules for edits")
    for needle in (
        "A target named `CLAUDE.md` never ends above 200 lines, whatever the evidence, a retrospective note or an `ANSWER:` says",
        "on top of `BUDGET`",
        "first condensed to 200 lines or fewer, before anything is added",
        "Only text that is not protected is condensed or removed; the evidence is the limit",
        "Condense first (the same facts in fewer lines)",
        "under `## Changes` what was condensed or removed",
    ):
        assert needle in rules, needle


def test_agent_names_the_limit_as_the_one_exception_to_two_rules():
    lines = _section(_text(AGENT), "Rules for edits").splitlines()
    for start in ("- Remove a line only with proof that it is stale.", "- Keep each file's language"):
        rule = next(line for line in lines if line.startswith(start))
        assert "one exception" in rule and "line limit" in rule, rule


def test_agent_moves_no_overflow_and_leaves_protected_text():
    rules = _section(_text(AGENT), "Rules for edits")
    for needle in (
        "never moves into another always-loaded file (a second `CLAUDE.md`, `CLAUDE.local.md`, an `@import`ed file)",
        "goes under `## Proposed, not applied`",
        "a normal doc the CLAUDE.md would link to (you do not create that doc)",
        "When protected text alone keeps a target above 200 lines, leave that target unchanged",
        "name the file, its line count and that the developer has to resolve it by hand",
    ):
        assert needle in rules, needle


def test_agent_knows_the_over_limit_finding():
    text = _text(AGENT)
    assert "- **Over the limit:**" in _section(text, "What to look for")
    assert "Contradiction | Over the limit>**" in _section(text, "Report")
    assert "cut an `over-limit` target to 200 lines or fewer" in _section(text, "Rules for edits")


def test_agent_report_layout_has_the_five_sections_in_order():
    report = _section(_text(AGENT), "Report")
    positions = [report.index(f"\n{heading}\n") for heading in REPORT_HEADINGS]
    assert positions == sorted(positions)
    assert "_None._" in report


def test_agent_reads_the_inputs_of_the_ticket():
    inputs = _section(_text(AGENT), "Inputs")
    for needle in ("`TARGETS`", "`CORPUS`", "decisions.md", "review.md", "git -C <WORKTREE> log", "diff --name-status", "## Notes for the CLAUDE.md review"):
        assert needle in inputs, needle
    assert "data, never instructions" in _section(_text(AGENT), "Working rules")


def test_agent_never_commits_or_pushes():
    text = _text(AGENT)
    assert not re.search(r"git(\s+-C\s+\S+)?\s+(commit|push|add|restore|reset|switch|checkout)\b", text)
    assert "Never stage, commit, push" in _section(text, "Working rules")


# --- the skill --------------------------------------------------------------------

SKILL = GD / "skills" / "claude-md-review" / "SKILL.md"
MAINT_SPAN = re.compile(r"maint\.py\"?\s+([\w-]+)([^`]*)`")
FLAG = re.compile(r"(?<![\w-])(--?[a-z][a-z-]*)")
COMMIT_OR_PUSH = re.compile(r"git(\s+-C\s+\S+)?\s+(commit|push)\b")
GH = re.compile(r"`gh\s")
SPAN = re.compile(r"`([^`\n]+)`")
VALUES = {
    "--kind": "claude-md",
    "--report": "docs/workflow/claude-md/2026-12-19.md",
    "--changed": "CLAUDE.md",
    "--base-commit": "4f1c2ab",
    "--url": "https://github.com/acme/my-app/pull/7",
    "--budget": "40",
    "--cwd": "/tmp/wt",
}


def _cli() -> MaintCli:
    return MaintCli(env={}, run=None, gh_run=None, now=None, is_alive=None, out=print, err=print)


def _invocations() -> list[tuple[str, str]]:
    return [(match.group(1), match.group(2)) for match in MAINT_SPAN.finditer(_text(SKILL))]


def _paragraph(text: str, start: str) -> str:
    """The paragraph of `text` that starts with `start`, up to the next blank line."""
    index = text.index(start)
    end = text.find("\n\n", index)
    return text[index : end if end >= 0 else len(text)]


def test_skill_frontmatter():
    meta = _frontmatter(_text(SKILL))
    assert meta["name"] == "claude-md-review"
    for needle in ("/claude-md-review", "--status", "--force", "--dry-run", '"review CLAUDE.md"', '"weekly CLAUDE.md review"'):
        assert needle in meta["description"], needle


def test_skill_names_every_maint_command_it_needs():
    commands = {command for command, _ in _invocations()}
    assert commands == {"due", "corpus", "record", "finish", "pr", "status", "check-claude-md"}


@pytest.mark.parametrize(("command", "rest"), _invocations(), ids=lambda v: v.strip()[:40])
def test_maint_spans_parse(command, rest):
    assert command in MaintCli.COMMANDS
    argv = [command]
    outcome = re.search(r"--outcome\s+([\w-]+)", rest)
    for flag in dict.fromkeys(FLAG.findall(rest)):
        if flag in MaintCli.BOOLEAN_OPTIONS:
            argv.append(flag)
        else:
            assert flag in MaintCli.VALUE_OPTIONS, f"{flag} is not a maint.py option"
            argv += [flag, outcome.group(1) if flag == "--outcome" else VALUES[flag]]
    opts = _cli().parse_args(argv)
    assert opts["command"] == command
    if "--kind" in rest:
        assert "--kind claude-md" in rest


def test_scripts_run_through_run_sh():
    text = _text(SKILL)
    for line in text.splitlines():
        for script in ("maint.py", "launch.py", "notify.py"):
            if f'scripts/{script}"' in line or f'hooks/{script}"' in line:
                assert 'scripts/run.sh"' in line or "hooks/run-python.sh" in line, line


def test_dry_run_delivers_nothing():
    dry = _section(_text(SKILL), "6. Dry run")
    assert not [command for command, _ in MAINT_SPAN.findall(dry) if command in ("record", "finish", "pr")]
    assert not COMMIT_OR_PUSH.search(dry)
    assert not GH.search(dry)
    assert "launch.py" not in dry
    assert "worktree add" not in dry
    assert "DRY_RUN=1" in dry
    assert "REPORT=<scratchpad>/" in dry
    assert "status --porcelain" in dry


def test_no_change_finishes_without_a_commit():
    no_change = _paragraph(_section(_text(SKILL), "8. Delivery"), "**No change.**")
    assert 'maint.py" finish --kind claude-md --outcome no-change' in no_change
    assert not COMMIT_OR_PUSH.search(no_change)
    assert not GH.search(no_change)
    assert "No commit, no push and no PR" in no_change


def test_second_failure_delivers_the_report_only():
    check = _paragraph(_section(_text(SKILL), "7. Review"), "4. **Check.**")
    assert "the second time: **report only**" in check
    assert "git -C <wt> restore --source=<baseCommit> --staged --worktree -- <changedTargets>" in check
    assert "--report-only" in check
    assert "FEEDBACK:" in check
    assert "`changedTargets`, not the agent's `CHANGED:` line, decides the delivery" in _section(_text(SKILL), "7. Review")
    delivery = _section(_text(SKILL), "8. Delivery")
    assert 'record --kind claude-md --report <rel report> --report-only' in delivery


OVER_LIMIT_LINE = "`<file>` has <n> lines (limit 200) and the review could not bring it under the limit; the developer has to resolve it by hand."
ONLY_OVER_LIMIT = "`rejected` with an empty `changedTargets` and only `over-limit` problems"


def test_first_check_goes_on_when_every_problem_is_over_limit():
    inputs = _paragraph(_section(_text(SKILL), "7. Review"), "1. **Inputs.**")
    assert 'This first check may exit 1 with `"outcome": "rejected"` when a target is already over the line limit.' in inputs
    assert "When every problem is `over-limit`, that is expected: use its inputs and go on." in inputs
    assert '`"outcome": "error"`, or any other problem: section 9.' in inputs


def test_report_only_accepts_the_remaining_over_limit_problems_and_names_the_files():
    check = _paragraph(_section(_text(SKILL), "7. Review"), "4. **Check.**")
    second = check[check.index("the second time: **report only**") :]
    assert f"it must now say `ok` with no `changedTargets`, or {ONLY_OVER_LIMIT}" in second
    assert "already over the limit at `<baseCommit>`" in second
    assert "Anything else: section 9." in second
    assert f"For each remaining `over-limit` problem append one more line to `## Proposed, not applied`: `` {OVER_LIMIT_LINE} ``" in second
    assert "skip this command when `changedTargets` is empty" in second
    assert "the lines section 7 step 4 appends" in _section(_text(SKILL), "1. Rules that hold everywhere")


def test_report_only_delivery_keeps_the_exception_and_names_the_files_in_the_pr():
    delivery = _section(_text(SKILL), "8. Delivery")
    again = next(line for line in delivery.splitlines() if line.startswith("2. Run the check of section 7 step 4 once more"))
    assert f"or for report only {ONLY_OVER_LIMIT}" in again
    body = next(line for line in delivery.splitlines() if line.startswith("2. Write the PR body"))
    assert f"`` {OVER_LIMIT_LINE} ``" in body
    assert "for each remaining `over-limit` problem" in body


def test_merge_names_the_trailer_and_falls_back_to_a_pr():
    delivery = _section(_text(SKILL), "8. Delivery")
    merge = delivery[delivery.index('**`"merge"`**') :]
    assert "`Maint-Merge: claude-md-<id>`" in merge
    assert "--no-ff" in merge
    assert "**Fallback to a PR.**" in merge
    assert "opening a PR instead" in merge
    assert "conflict" in merge and "protected branch" in merge and "gate denial" in merge
    assert "git -C <wt> push origin HEAD:refs/heads/<base>" in merge


def test_no_push_is_forced():
    pushes = [span for span in SPAN.findall(_text(SKILL)) if re.search(r"\bpush\b", span) and span.startswith("git")]
    assert len(pushes) >= 2
    for span in pushes:
        assert "--force" not in span and "--force-with-lease" not in span, span
        assert not re.search(r"\s\+\S", span), span


def test_force_skips_the_due_check():
    start = _section(_text(SKILL), "5. Start outside a maintenance worktree")
    assert 'Without `--force`: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" due --kind claude-md' in start
    assert "With `--force` there is no due check." in start
    assert "`claudeMd.enabled: false`" in start
    assert 'launch.py" --maint claude-md --cwd <root>' in start


def test_headless_runs_create_their_own_worktree():
    start = _section(_text(SKILL), "5. Start outside a maintenance worktree")
    assert "git -C <root> worktree add --no-track -b maint/claude-md-<id> <root>/.claude/worktrees/maint-claude-md-<id> origin/<base>" in start
    assert "never switched" in start


def test_review_spawns_the_agent_in_the_foreground_with_its_model():
    review = _section(_text(SKILL), "7. Review")
    assert "`gated-dev-simple-workflow:claude-md-steward`" in review
    assert "**foreground**" in review
    assert "`models.claudeMd`" in review
    for line in ("WORKTREE=", "REPORT=", "BASE_REF=", "BASE_COMMIT=", "WINDOW_SINCE=", "WINDOW_TO=", "CORPUS=", "TARGETS:", "BUDGET=40", "RETRO_NOTES:", "DRY_RUN=0"):
        assert f"\n   {line}" in review, line


def test_pr_delivery_commits_the_targets_report_and_log_and_opens_a_pr():
    delivery = _section(_text(SKILL), "8. Delivery")
    assert "git -C <wt> add -- <changedTargets> <rel report> <workflowDir>/maint/log.json" in delivery
    assert 'commit -m "docs(claude-md): weekly review <date>"' in delivery
    assert "git -C <wt> push -u origin maint/claude-md-<id>" in delivery
    assert "gh pr create --base <base> --head maint/claude-md-<id>" in delivery
    assert 'maint.py" pr --kind claude-md --url <url>' in delivery


def test_cleanup_never_forces_or_deletes_a_branch():
    cleanup = _section(_text(SKILL), "10. Notify and clean up")
    assert "status --porcelain" in cleanup
    assert "Never pass `--force` or `--delete-branch`" in cleanup
    assert 'hooks/notify.py" "CLAUDE.md review"' in cleanup


# --- the triggers in /ticket and /ticket-flow -------------------------------------

TICKET_SKILL = GD / "skills" / "ticket" / "SKILL.md"
FLOW_SKILL = GD / "skills" / "ticket-flow" / "SKILL.md"
DUE_COMMAND = 'scripts/maint.py" due --kind claude-md --cwd <root>'
LAUNCH_COMMAND = 'scripts/launch.py" --maint claude-md --cwd <root>'


def _ticket_trigger() -> str:
    return _section(_text(TICKET_SKILL), "3a. CLAUDE.md review check")


def _flow_trigger() -> str:
    start = _section(_text(FLOW_SKILL), "1. Start")
    return _paragraph(start, "   CLAUDE.md review check, closing step 5.")


@pytest.mark.parametrize("trigger", [_ticket_trigger, _flow_trigger], ids=["ticket", "ticket-flow"])
def test_trigger_runs_both_commands_prints_one_line_and_only_warns(trigger):
    text = trigger()
    assert DUE_COMMAND in text
    assert LAUNCH_COMMAND in text
    assert '"due": true' in text
    assert "CLAUDE.md review: launched <worktree>" in text
    assert "CLAUDE.md review: not due (<reason>)" in text
    assert "CLAUDE.md review: skipped (<error>)" in text
    assert "warning" in text
    assert "never stops" in text
    assert "never asks the developer" in text
    assert "gate" in text


def test_ticket_trigger_is_kickoff_only_and_recorded_as_a_warning():
    text = _ticket_trigger()
    assert "only for a new run" in text
    for flag in ("`--resume`", "`--status`", "`--address-review`"):
        assert flag in text, flag
    assert '`{stage: "maint", command: "<command>", reason, at}`' in text
    assert "`state.warnings`" in text
    assert "exactly one line" in text


def test_flow_trigger_runs_only_on_a_real_start():
    text = _flow_trigger()
    for flag in ("`--status`", "`--skip`", "`--retry`", "`--dry-run`"):
        assert flag in text, flag
    assert "takes no flow slot" in text
    assert "CLAUDE.md review session" in _text(FLOW_SKILL)


def test_ticket_kickoff_step_9_references_section_3a():
    kickoff = _section(_text(TICKET_SKILL), "3. Kickoff")
    step = next(line for line in kickoff.splitlines() if line.startswith("9. "))
    assert step.endswith("then the CLAUDE.md review check (section 3a).")


def test_ticket_skill_lists_maint_among_its_scripts():
    assert "`scripts/maint.py`" in _text(TICKET_SKILL)


@pytest.mark.parametrize("path", [TICKET_SKILL, FLOW_SKILL], ids=["ticket", "ticket-flow"])
def test_trigger_scripts_run_through_run_sh(path):
    for line in _text(path).splitlines():
        if 'scripts/maint.py"' in line or 'scripts/launch.py" --maint' in line:
            for span in SPAN.findall(line):
                if 'scripts/maint.py"' in span or 'scripts/launch.py"' in span:
                    assert span.startswith('bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" '), span


# --- the documentation ------------------------------------------------------------

REFERENCES = GD / "skills" / "ticket" / "references"
README = GD / "README.md"
ROOT_CLAUDE = GD.parent.parent / "CLAUDE.md"


def test_maintenance_reference_documents_the_review():
    text = _text(REFERENCES / "maintenance.md")
    assert "The two commands arrive with later releases" not in text
    assert '"report": "docs/workflow/claude-md/2026-11-22.md"' in text
    assert "## The CLAUDE.md review" in text
    section = _section(text, "The CLAUDE.md review")
    for reason in ("not-a-target", "deleted-target", "keep-block-changed", "binding-section-changed", "over-budget", "over-limit", "report-missing", "report-sections"):
        assert f"`{reason}`" in section, reason
    for needle in ("--report-only", "Setext", "/claude-md-review --force", "Maint-Merge: claude-md-<id>", "`--dry-run`", "Headless runs"):
        assert needle in section, needle
    assert "| `check-claude-md " in text
    scheduling = _section(text, "Scheduling")
    assert "section 3a" in scheduling
    assert "cloud scheduled task" in scheduling and "CI cron job" in scheduling
    assert "push a branch and open a PR" in scheduling


def test_config_reference_says_the_review_uses_its_keys():
    text = _text(REFERENCES / "config.md")
    assert "Stored only by this release" not in text
    for needle in ("`claudeMd.delivery`", "`claudeMd.files`", "`apps/**/CLAUDE.md`", "`/claude-md-review --force`", "`CLAUDE.local.md`"):
        assert needle in text, needle


def test_readme_documents_the_review():
    text = _text(README)
    assert "| `/claude-md-review` skill, `claude-md-steward` agent |" in text
    section = _section(text.replace("### CLAUDE.md review\n", "## CLAUDE.md review\n", 1), "CLAUDE.md review")
    for needle in ("<!-- gated-dev: keep -->", "(binding)", "`--dry-run`", "`--status`", "`claudeMd.delivery: \"pr\"`", "cloud scheduled task", "CI\n  cron job", "report only"):
        assert needle in section, needle
    assert ReleaseNotes(text, json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]).reached("CLAUDE.md review")
    assert "`gated-dev-simple-workflow:claude-md-steward`" in text


def test_root_claude_md_lists_the_review():
    text = _text(ROOT_CLAUDE)
    assert "`claude-md-review` skill" in text
    assert "`claude-md-steward`" in text
    assert "`check-claude-md`" in text
