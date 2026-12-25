"""The /ticket-retro skill: its maint.py, guidance.py and launch.py commands parse, and the text keeps its contract.

`DOCS` lists every Markdown file whose `maint.py"`, `guidance.py"` and `launch.py" --maint` commands are parsed with
the real command line parsers; a skill that starts a retrospective adds itself here, and so does `/ticket-init`.
"""

import re
import shlex

import pytest

from gated_dev.guidance.guidance_cli import GuidanceCli
from gated_dev.launch.launch_cli import LaunchCli
from gated_dev.maint.maint_cli import MaintCli
from gated_dev.run_record.run_record_cli import RunRecordCli
from gd_testkit import GD

SKILL = GD / "skills" / "ticket-retro" / "SKILL.md"
AGENT = GD / "agents" / "ticket-retrospective.md"
DOCS = [SKILL, *(GD / "skills" / name / "SKILL.md" for name in ("ticket", "ticket-flow", "ticket-init"))]
# A full command (`.../scripts/maint.py" due ...`); a bare `maint.py due` in prose is a name, not a command.
SPAN = re.compile(r"(maint|guidance|launch)\.py\"\s+([^`\n]*)")
OUTCOME_SPAN = re.compile(r"run_record\.py\"\s+(outcome\s+[^`\n]*)")
PLACEHOLDER = re.compile(r"<[^<>]*>")
MARK = "__placeholder__"
SHELL_END = re.compile(r"\s(?:>|\||&&|\|\||;)\s.*$")
# Values for options whose placeholder would not pass the parser's value check.
SAMPLES = {
    "--n": "1",
    "--url": "https://github.com/acme/my-app/pull/7",
    "--base-commit": "abc1234",
    "--from": "abc1234",
    "--to": "abc1234",
    "--tickets": "PROJ-1,PROJ-2",
}


def invocations(script: str) -> list[tuple[str, list[str]]]:
    """Every command of `script` in `DOCS` as (skill name, argv), placeholders replaced."""
    found = []
    for doc in DOCS:
        for match in SPAN.finditer(doc.read_text(encoding="utf-8")):
            if match.group(1) != script:
                continue
            argv = shlex.split(SHELL_END.sub("", PLACEHOLDER.sub(MARK, match.group(2))))
            found.append((doc.parent.name, [_value(argv, i) for i in range(len(argv))]))
    return found


def _value(argv: list[str], i: int) -> str:
    token = argv[i]
    if MARK not in token:
        return token
    if i > 0 and argv[i - 1] in SAMPLES:
        return SAMPLES[argv[i - 1]]
    return token.replace(MARK, "x")


def _maint_cli() -> MaintCli:
    def unused(*_args, **_kwargs):
        raise AssertionError("parse_args runs nothing")

    return MaintCli(env={}, run=unused, gh_run=unused, now=unused, is_alive=unused, out=unused, err=unused)


def _text() -> str:
    return SKILL.read_text(encoding="utf-8")


def _section(prefix: str) -> str:
    match = re.search(rf"^##+ {re.escape(prefix)}.*?\n(.*?)(?=\n##+ |\Z)", _text(), re.DOTALL | re.MULTILINE)
    assert match, prefix
    return match.group(1)


def _code_spans(text: str) -> list[str]:
    return re.findall(r"`([^`\n]+)`", text)


@pytest.mark.parametrize(("doc", "argv"), invocations("maint"), ids=lambda v: v if isinstance(v, str) else " ".join(v))
def test_maint_commands_parse(doc, argv):
    assert _maint_cli().parse_args(argv)["command"] in MaintCli.COMMANDS


@pytest.mark.parametrize(("doc", "argv"), invocations("guidance"), ids=lambda v: v if isinstance(v, str) else " ".join(v))
def test_guidance_commands_parse(doc, argv):
    assert GuidanceCli.parse_args(argv)["command"] == "check"


@pytest.mark.parametrize(("doc", "argv"), [item for item in invocations("launch") if item[1][:2] == ["--maint", "retro"]], ids=lambda v: v if isinstance(v, str) else " ".join(v))
def test_launch_maint_commands_parse(doc, argv):
    assert LaunchCli.parse_args(argv)["maint"] == "retro"


def _outcome_argvs(text: str) -> list[list[str]]:
    return [shlex.split(PLACEHOLDER.sub("x", match.group(1))) for match in OUTCOME_SPAN.finditer(text)]


def test_outcome_commands_parse():
    argvs = _outcome_argvs(_text())
    assert argvs
    for argv in argvs:
        assert RunRecordCli.parse_args(argv)["command"] == "outcome", argv
        assert "--key" in argv


def test_the_session_runs_outcome_for_every_ticket_before_the_agent_and_never_stops_on_it():
    session = _section("5. Session input")
    assert len(_outcome_argvs(session)) == 1
    assert "for each ticket" in session
    assert "outcomes.json" in session
    assert "retro-<n>/outcomes.json" in session
    assert "outcome of <KEY> skipped (<message>)" in session
    assert "never a stop" in session
    assert _text().index("## 5. Session input") < _text().index("## 6. Agent and check")


def test_the_dry_run_collects_the_outcomes_too_and_stays_read_only():
    dry = _section("4. Dry run")
    assert "D/outcomes.json" in dry
    assert "OUTCOMES=D/outcomes.json" in dry
    assert "run_record.py" not in " ".join(_code_spans(dry))


def test_the_prompt_passes_the_outcomes_file():
    assert "OUTCOMES=<outcomes>" in _section("6. Agent and check")


def test_the_config_line_names_the_outcome_days():
    assert "`outcomeDays` `14`" in _section("0. Rules")


def test_the_skill_uses_every_command_it_needs():
    commands = {argv[0] for doc, argv in invocations("maint") if doc == SKILL.parent.name}
    # check-claude-md belongs to the CLAUDE.md review, merged-prs and config-proposal to the bootstrap.
    assert commands == set(MaintCli.COMMANDS) - {"check-claude-md", "merged-prs", "config-proposal"}
    assert any("--retro" in argv for _, argv in invocations("guidance"))
    assert any(argv[:2] == ["--maint", "retro"] for _, argv in invocations("launch"))
    assert ["due", "--kind", "retro", "--fetch", "--cwd", "x"] in [argv for _, argv in invocations("maint")]


def test_frontmatter_and_usage():
    text = _text()
    front = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL).group(1)
    assert "name: ticket-retro\n" in front + "\n"
    assert "/ticket-retro" in front
    for flag in ("--status", "--force", "--dry-run", "--feedback"):
        assert flag in front, flag
        assert flag in _section("1. Arguments"), flag


def test_started_by_hand_it_launches_and_force_skips_only_the_due_check():
    where = _section("3. Where it runs")
    assert 'launch.py" --maint retro --cwd <root>' in where
    assert "--force" in where and "never overrides" in where
    assert "retro.enabled: false" in where


def _headless() -> str:
    where = _section("3. Where it runs")
    assert "Host `plain`" in where
    return where.split("Host `plain`", 1)[1]


def test_section_0_has_the_base_branch_the_host_rule_and_the_abort_rule():
    rules = _section("0. Rules")
    assert "`<base>`" in rules
    assert "git symbolic-ref --short refs/remotes/origin/HEAD" in rules
    assert "`baseBranch`" in rules
    assert "`TERM_PROGRAM=Orca`" in rules
    assert "`ORCA_TERMINAL_HANDLE`" in rules
    assert "`iTerm.app`" in rules
    assert "`ITERM_SESSION_ID`" in rules
    assert "`plain`" in rules
    assert "When nobody can answer a question" in rules
    assert "take its Abort option (section 10)" in rules


def test_a_plain_host_runs_the_retrospective_in_this_session():
    where = _section("3. Where it runs")
    assert "Host `orca` or `iterm`" in where
    assert 'launch.py" --maint retro --cwd <root>' in where.split("Host `plain`", 1)[0]
    plain = _headless()
    assert 'maint.py" status --cwd <root>' in plain
    assert "`running` or `prOpen`" in plain
    assert "`--force` never overrides" in plain
    assert "git -C <root> fetch origin <base>" in plain
    assert "+ 1" in plain
    assert "`origin`" in plain
    assert "<root>/.claude/worktrees/maint-retro-<id>" in plain
    assert "`/.claude/worktrees/`" in plain
    assert "git -C <root> worktree add --no-track -b maint/retro-<id> <root>/.claude/worktrees/maint-retro-<id> origin/<base>" in plain
    assert "never switched" in plain
    assert "section 5" in plain and "in this session" in plain
    assert "No launch is recorded" in plain
    assert "the retrospective runs in the new tab" in _section("3. Where it runs")


def test_the_plain_host_steps_come_in_order():
    plain = _headless()
    marks = ["status", "fetch origin <base>", "+ 1", "maint-retro-<id>` exists", "`/.claude/worktrees/`", "worktree add --no-track", "section 5"]
    positions = [plain.index(mark) for mark in marks]
    assert positions == sorted(positions)


def test_section_5_takes_the_worktree_of_section_3_when_headless():
    intro = _section("5. Session input").split("\n1. ", 1)[0]
    assert "worktree of section 3" in intro
    assert "git rev-parse --show-toplevel" in intro
    assert "git -C <wt> rev-parse HEAD" in _section("5. Session input")


def test_dry_run_writes_and_delivers_nothing():
    dry = _section("4. Dry run")
    assert "scratchpad" in dry
    spans = " ".join(_code_spans(dry))
    for word in ("record", "finish", 'maint.py" pr', "launch.py", "commit", "push", "fetch"):
        assert word not in spans, word
    assert "DRY_RUN=1" in dry
    assert "diff -ruN D/base/<workflowDir> D/proposed/<workflowDir>`" in dry


def test_the_agent_gets_only_lines_of_its_contract():
    contract = re.search(r"^## Prompt contract\n(.*?)\n## ", AGENT.read_text(encoding="utf-8"), re.DOTALL | re.MULTILINE).group(1)
    names = set(re.findall(r"^- `([A-Z_]+)[=:]", contract, re.MULTILINE))
    block = re.search(r"```\n(WORKTREE=.*?)```", _section("6. Agent and check"), re.DOTALL).group(1)
    passed = {re.match(r"([A-Z_]+)[=:]", line).group(1) for line in block.splitlines() if re.match(r"[A-Z_]+[=:]", line)}
    assert passed <= names
    assert {"WORKTREE", "RETRO", "CORPUS", "GUIDANCE_DIR", "REPORT", "PROPOSALS", "CONFIG"} <= passed
    assert "gated-dev-simple-workflow:ticket-retrospective" in _text()


def test_the_check_is_retried_once_then_asks():
    check = _section("6. Agent and check")
    assert "CHECK_OUTPUT=" in check
    assert "**Deliver the report only** · **Abort**" in check


def test_commit_subject_and_explicit_paths():
    record = _section("7. Record and commit")
    assert "docs(retro): retrospective <n>" in record
    assert "add -A" not in _text()


def test_auto_apply_follows_the_auto_merge_limits():
    auto = _section("8a. Auto-apply")
    for needle in ("Maint-Merge: retro-<n>", "--no-ff", "--detach", "never force", "push origin HEAD:refs/heads/<base>"):
        assert needle in auto, needle
    conflict = next(line for line in auto.splitlines() if "Conflict" in line)
    assert "8b" in conflict and "PR" in conflict
    rejected = next(line for line in auto.splitlines() if "Rejected" in line)
    assert "8b" in rejected and "3 attempts" in rejected
    assert "**Open a PR instead (recommended)** · **Abort**" in auto


def test_pr_delivery_records_the_pr_and_does_not_watch():
    pr = _section("8b. PR")
    assert 'maint.py" pr --kind retro' in pr
    assert "No PR watch" in pr


def test_cleanup_never_forces():
    close = _section("9. Close")
    assert "status --porcelain" in close
    assert "never `--force`" in close


def test_telemetry_is_step_two_of_the_close_and_stands_before_the_removal():
    close = _section("9. Close")
    assert close.index("notify.py") < close.index("2. **Telemetry.**") < close.index("3. Remove the worktree, as the very last action")
    spans = [argv for match in SPAN.finditer(close) if match.group(1) == "maint" for argv in [shlex.split(PLACEHOLDER.sub("x", match.group(2)))]]
    closes = sorted((argv[argv.index("--outcome") + 1], argv[argv.index("--delivery") + 1] if "--delivery" in argv else "") for argv in spans)
    assert [argv[0] for argv in spans] == ["telemetry"] * 3
    assert closes == [("delivered", "merge"), ("delivered", "pr"), ("no-change", "")]
    assert close.count("--corpus <corpus> --base-commit <BASE_COMMIT> --cwd <wt>") == 3
    for needle in (
        "does nothing while telemetry is off",
        "once per close",
        "never in a dry run or with `--status`",
        "a non-zero exit",
        "`Requires Python 3.14+`",
        "a denied call",
        "one printed warning",
        "never a retry, a stop or a question",
        "never changes the outcome",
    ):
        assert needle in close, needle


def test_an_abort_sends_the_failed_event_after_finish():
    abort = _section("10. Abort")
    finish = abort.index('maint.py" finish --kind retro --outcome failed --cwd <wt>')
    send = abort.index('maint.py" telemetry --kind retro --outcome failed --corpus <corpus> --base-commit <BASE_COMMIT> --cwd <wt>')
    assert finish < send
    assert "section 9 step 2" in abort


@pytest.mark.parametrize("heading", ["2. Status", "4. Dry run"])
def test_the_read_only_sections_send_no_telemetry(heading):
    assert "telemetry" not in _section(heading)


def test_names_no_tracker_or_mcp_tool():
    text = _text()
    assert "mcp__" not in text
    assert not re.search(r"jira", text, re.IGNORECASE)


PROPOSALS_PATH = "<workflowDir>/config-proposals.json"


def test_the_prompt_passes_the_proposals_file_and_the_main_checkout_config():
    block = _section("6. Agent and check")
    assert f"\nPROPOSALS=<wt>/{PROPOSALS_PATH}\n" in block
    assert "\nCONFIG=<root>/.claude/gated-dev-simple-workflow/config.json\n" in block


def test_the_check_covers_the_proposals_and_report_only_leaves_them_out():
    check = _section("6. Agent and check")
    line = next(line for line in check.splitlines() if line.startswith("The check:"))
    assert "`config-proposals.json`" in line
    failed = next(line for line in check.splitlines() if "Exit 1 the second time" in line)
    assert "**Deliver the report only** · **Abort**" in failed
    assert "section 7 without the guidance files and without the proposals file" in failed


def test_the_check_covers_the_plugin_notes_of_the_report():
    check = _section("6. Agent and check")
    line = next(line for line in check.splitlines() if line.startswith("The check:"))
    assert "`## Notes for the plugin`" in line
    assert "`None` or complete notes with two corpus keys" in line


def test_the_proposals_file_is_committed_when_it_changed():
    record = _section("7. Record and commit")
    paths = next(line for line in record.splitlines() if line.startswith("2. "))
    assert f"git -C <wt> status --porcelain -- {PROPOSALS_PATH}" in paths
    assert "never after **Deliver the report only**" in paths
    assert "Guidance changes and config proposals not delivered: guidance.py check --retro failed twice." in record


def test_the_dry_run_shows_the_proposed_change():
    dry = _section("4. Dry run")
    assert f"PROPOSALS=D/proposed/{PROPOSALS_PATH}" in dry


def test_the_pr_body_has_the_config_proposals():
    assert "`## Config proposals`" in _section("8b. PR")


def test_the_pr_body_has_the_scaffolding_between_changes_and_config_proposals():
    pr = _section("8b. PR")
    assert pr.index("`## Changes`") < pr.index("`## Scaffolding`") < pr.index("`## Config proposals`")


def test_section_0_says_the_audit_prints_a_table():
    line = next(line for line in _section("0. Rules").splitlines() if "maint.py audit" in line)
    assert "Markdown table instead of JSON" in line


def test_the_session_runs_the_audit_before_the_agent_and_never_stops_on_it():
    session = _section("5. Session input")
    step = next(line for line in session.splitlines() if line.startswith("7. "))
    assert 'run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/maint.py" audit --cwd <wt>`' in step
    assert "<scratchpad>/retro-<n>/audit.md" in step
    assert "`<audit>`" in step
    assert "`Requires Python 3.14+`" in step
    assert "`audit skipped (<message>)`" in step
    assert "no `AUDIT` line" in step
    assert "never a stop" in step


def test_the_prompt_passes_the_audit_after_the_outcomes():
    block = _section("6. Agent and check")
    assert "\nOUTCOMES=<outcomes>\nAUDIT=<audit>" in block


def test_the_dry_run_passes_the_audit_of_the_main_checkout():
    dry = _section("4. Dry run")
    assert "section 5 step 7 with `--cwd <root>`" in dry
    assert "D/audit.md" in dry
    assert "AUDIT=D/audit.md" in dry

