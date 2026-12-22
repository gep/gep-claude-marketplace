"""The /ticket-init skill: its commands parse, and the text keeps its contract (refusals, dry run, PR only, config question).

The `maint.py`, `guidance.py` and `launch.py --maint retro` commands are also parsed by `test_retro_skill.py`, whose `DOCS`
lists this skill.
"""

import re

import pytest

from gated_dev.guidance.guidance_cli import GuidanceCli
from gated_dev.launch.launch_cli import LaunchCli
from gated_dev.maint.config_proposal import ConfigProposal
from gd_testkit import GD
from test_retro_skill import invocations

NAME = "ticket-init"
SKILL = GD / "skills" / NAME / "SKILL.md"
AGENT = GD / "agents" / "ticket-bootstrap.md"
SUBJECT = "docs(bootstrap): seed the project guidance"


def _text() -> str:
    return SKILL.read_text(encoding="utf-8")


def _section(prefix: str) -> str:
    match = re.search(rf"^## {re.escape(prefix)}.*?\n(.*?)(?=\n## |\Z)", _text(), re.DOTALL | re.MULTILINE)
    assert match, prefix
    return match.group(1)


def _code_spans(text: str) -> list[str]:
    return re.findall(r"`([^`\n]+)`", text)


def _commands(script: str) -> list[list[str]]:
    return [argv for doc, argv in invocations(script) if doc == NAME]


def _prompt_block() -> str:
    return re.search(r"```\n(WORKTREE=.*?)```", _section("5. Agent and check"), re.DOTALL).group(1)


def _in_order(text: str, *marks: str) -> None:
    positions = [text.index(mark) for mark in marks]
    assert positions == sorted(positions), marks


def test_the_skill_uses_the_bootstrap_commands():
    maint = _commands("maint")
    assert {argv[0] for argv in maint} == {"due", "status", "merged-prs", "config-proposal", "record", "pr", "finish"}
    assert all(argv[argv.index("--kind") + 1] == "bootstrap" for argv in maint if "--kind" in argv)
    assert ["due", "--kind", "bootstrap", "--fetch", "--cwd", "x"] in maint


def test_the_launch_commands_parse():
    parsed = [LaunchCli.parse_args(argv) for argv in _commands("launch")]
    assert [opts["maint"] for opts in parsed if opts.get("maint")] == ["bootstrap"]
    assert any(opts.get("ensureConfig") for opts in parsed)


def test_both_checks_are_bootstrap_checks():
    checks = [GuidanceCli.parse_args(argv) for argv in _commands("guidance")]
    assert checks and all(opts["bootstrap"] and opts["prs"] and opts["report"].endswith("/bootstrap/report.md") for opts in checks)
    assert sorted(opts["files"] is not None for opts in checks) == [False, True]


def test_frontmatter_and_usage():
    front = re.match(r"---\n(.*?)\n---\n", _text(), re.DOTALL).group(1)
    assert f"name: {NAME}\n" in front
    assert "/ticket-init" in front
    for flag in ("--dry-run", "--force"):
        assert flag in front, flag
        assert flag in _section("1. Arguments"), flag
    assert "Usage: `/ticket-init [--dry-run] [--force]`." in _text()
    assert "print the usage" in _section("1. Arguments")


def test_sections_in_order():
    headings = re.findall(r"^## (\d+)\. ", _text(), re.MULTILINE)
    assert headings == [str(n) for n in range(11)]


def test_section_0_names_the_config_the_host_and_the_abort_rule():
    rules = _section("0. Rules")
    for needle in ("`workflowDir`", "`bootstrap.prs`", "default `30`", "`models.bootstrap`", "default `opus`", "`baseBranch`", "`plain`"):
        assert needle in rules, needle
    assert "take its Abort option (section 10)" in rules
    assert "Never merge" in rules


def test_the_first_use_question_and_the_silent_dry_run():
    rules = _section("0. Rules")
    assert "**No Python 3.14 (first use).**" in rules
    assert "**Create `.gep-sw-venv` now (recommended)** · **Abort**" in rules
    assert 'bootstrap.sh" --cwd <root>' in rules
    assert "GATE_INFRA_PYTHON" in rules
    assert "run the failed command again" in rules
    assert "`--dry-run` never asks" in rules


def test_the_config_is_filled_before_anything_else_runs():
    where = _section("2. Where it runs")
    _in_order(where, '--ensure-config --cwd <root>', 'due --kind bootstrap --fetch', 'launch.py" --maint bootstrap')


def test_an_earlier_run_is_refused_with_its_date_and_report():
    where = _section("2. Where it runs")
    assert "/ticket-init already ran on <lastAt> (<report>); --force runs it again" in where


def test_force_never_overrides_a_running_session_or_an_open_pr():
    where = _section("2. Where it runs")
    line = next(line for line in where.splitlines() if "`running` or `prOpen`" in line)
    assert "stop" in line and "also with `--force`" in line
    assert "never overrides" in line
    _in_order(where, "`running` or `prOpen`", "already ran on")


def test_the_plain_host_steps_come_in_order():
    where = _section("2. Where it runs")
    plain = where.split("Host `plain`", 1)[1]
    assert "never switched" in plain
    _in_order(
        plain,
        "git -C <root> fetch origin <base>",
        "date -u +%F",
        "`<date>-2`",
        "maint-bootstrap-<id>` exists",
        "`/.claude/worktrees/`",
        "git -C <root> worktree add --no-track -b maint/bootstrap-<id> <root>/.claude/worktrees/maint-bootstrap-<id> origin/<base>",
        "section 4",
    )
    assert "in this session" in plain


def test_the_dry_run_writes_and_delivers_nothing():
    dry = _section("3. Dry run")
    spans = " ".join(_code_spans(dry))
    for word in ("record", "finish", 'maint.py" pr ', "launch.py", "commit", "push", "fetch", "--apply", "AskUserQuestion"):
        assert word not in spans, word
    assert "scratchpad" in dry
    assert "DRY_RUN=1" in dry
    assert "diff -ruN" in dry  # the role files of a first run are new; without -N diff prints only their names
    assert "asks no config question" in dry
    assert "REPORT=D/proposed/<workflowDir>/bootstrap/report.md" in dry
    assert "not a refusal" in dry


def test_the_agent_gets_only_lines_of_its_contract():
    contract = re.search(r"^## Prompt contract\n(.*?)\n## ", AGENT.read_text(encoding="utf-8"), re.DOTALL | re.MULTILINE).group(1)
    names = set(re.findall(r"^- `([A-Z_]+)[=:]", contract, re.MULTILINE))
    required = set(re.findall(r"`([A-Z_]+)`", contract.strip().splitlines()[-1])) - {"NEEDS_DECISION"}
    passed = set(re.findall(r"^([A-Z_]+)[=:]", _prompt_block(), re.MULTILINE))
    assert passed <= names
    assert required <= passed
    dry = set(re.findall(r"`([A-Z_]{2,})=", _section("3. Dry run")))
    assert "DRY_RUN" in dry and dry <= names
    assert "gated-dev-simple-workflow:ticket-bootstrap" in _section("5. Agent and check")
    assert "`models.bootstrap`" in _section("5. Agent and check")


def test_the_check_is_retried_once_then_asks():
    check = _section("5. Agent and check")
    assert "CHECK_OUTPUT=" in check
    assert "**Deliver the report only** · **Abort**" in check
    assert "**Retry** · **Abort**" in check


def test_an_invalid_proposal_is_part_of_the_first_retry():
    check = _section("5. Agent and check")
    _in_order(check, "check --bootstrap", "config-proposal --proposal", "the first time")
    assert "--apply" not in check


def test_resume_needs_a_commit_of_this_branch():
    session = _section("4. Session input")
    assert SUBJECT in session
    assert "rev-list --count origin/<base>..HEAD" in session
    assert "section 7" in session


def test_one_commit_with_explicit_paths():
    record = _section("6. Record and commit")
    assert "rev-list --count origin/<base>..HEAD` must print `0`" in record
    _in_order(record, "record --kind bootstrap --report <workflowDir>/bootstrap/report.md --base-commit <BASE_COMMIT>", f'commit -m "{SUBJECT}"')
    assert "-- <paths>" in record
    assert "add -A" not in _text() and "add ." not in _text()


def test_there_is_no_merge_path_and_no_push_to_the_base():
    git_spans = [span for span in _code_spans(_text()) if re.match(r"(git|gh) ", span)]
    assert git_spans
    assert not [span for span in git_spans if re.search(r"\bmerge\b", span)]
    pushes = [span for span in git_spans if re.search(r"\bpush\b", span)]
    assert set(pushes) == {"git -C <wt> push -u origin <branch>"}
    assert "refs/heads/<base>" not in _text()
    assert "Maint-Merge" not in _text()
    assert not re.search(r"--force-with-lease|push --force|push -f\b", _text())


def test_delivery_is_one_pr_without_a_watch():
    pr = _section("7. PR")
    _in_order(pr, "git -C <wt> push -u origin <branch>", "gh pr list --head <branch>", "gh pr create --base <base> --head <branch>", 'maint.py" pr --kind bootstrap')
    assert f'--title "{SUBJECT}"' in pr
    assert "No PR watch" in pr
    assert "**Retry** · **Abort**" in pr


def test_the_config_question_comes_after_the_pr():
    _in_order(_text(), "## 7. PR", "## 8. Config")
    assert "--apply" not in "".join(_section(name) for name in ("2. ", "3. ", "4. ", "5. ", "6. ", "7. "))
    config = _section("8. Config")
    assert "AskUserQuestion" in config
    assert "multi-select" in config
    for key in ConfigProposal.KEYS:
        assert f"`{key}`" in config, key
    assert "at most three keys" in config


def test_apply_runs_only_with_the_chosen_keys():
    config = _section("8. Config")
    spans = [span for span in _code_spans(config) if "--apply" in span and "maint.py" in span]
    assert len(spans) == 1 and "--apply <chosen keys, comma-separated>" in spans[0]
    assert "**None (leave the config as it is)**" in config
    assert "wins over" in config
    assert "nobody can answer" in config
    assert "do not run it" in config
    _in_order(config, "AskUserQuestion", "--apply <chosen keys")


def test_a_resumed_session_points_to_the_report():
    assert "`## Config proposed`" in _section("8. Config")


def test_cleanup_never_forces_and_keeps_the_branch():
    close = _section("9. Close")
    assert "status --porcelain" in close
    assert "never `--force`" in close
    assert "never delete a branch" in close


def test_abort_marks_the_run_failed_and_keeps_the_worktree():
    abort = _section("10. Abort")
    assert "finish --kind bootstrap --outcome failed" in abort
    assert "Keep the worktree and the branch" in abort


@pytest.mark.parametrize("pattern", [r"mcp__", r"(?i)jira"])
def test_names_no_tracker_or_mcp_tool(pattern):
    assert not re.search(pattern, _text())
