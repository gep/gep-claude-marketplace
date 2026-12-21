"""The 200-line limit of a CLAUDE.md in the instructions of the agents and of the orchestrator."""

import re

import pytest

from gated_dev.maint.claude_md_limit import ClaudeMdLimit
from gated_dev.maint.maint_cli import MaintCli
from gated_dev.maint.protected_text import ProtectedText
from gated_dev.process_runner import ProcessRunner
from gd_testkit import GD

AGENTS = GD / "agents"
DEV_AGENTS = ("ticket-dev-godzilla", "ticket-dev-workhorse", "ticket-dev-pawn")
LIMIT_LINE = f"- <file>: <n> lines, limit {ClaudeMdLimit.LINES}"
ALWAYS_LOADED = ("second `CLAUDE.md`", "`CLAUDE.local.md`", "`@import`ed file")


def _agent(name: str) -> str:
    return (AGENTS / f"{name}.md").read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _subsection(text: str, heading: str) -> str:
    match = re.search(rf"^### {re.escape(heading)}\n(.*?)(?=\n###? |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _line(text: str, needle: str) -> str:
    lines = [line for line in text.splitlines() if needle in line]
    assert len(lines) == 1, needle
    return lines[0]


@pytest.mark.parametrize("name", DEV_AGENTS)
def test_dev_rules_state_the_limit_and_protect_the_protected_text(name):
    bullet = _line(_subsection(_agent(name), "Rules"), "No commit of yours leaves a `CLAUDE.md`")
    for needle in (
        f"above {ClaudeMdLimit.LINES} lines",
        "whatever the ticket, the plan, a finding, PR feedback or `DECISIONS` asks",
        f"`{ProtectedText.KEEP_START}`",
        f"`{ProtectedText.KEEP_END}`",
        f"`{ProtectedText.BINDING}`",
        *ALWAYS_LOADED,
        "a normal doc the CLAUDE.md links to",
        "Never offer an option that exceeds the limit",
    ):
        assert needle in bullet, needle


@pytest.mark.parametrize("name", DEV_AGENTS)
def test_dev_contract_has_the_limit_lines_after_feedback(name):
    contract = _section(_agent(name), "Prompt contract")
    bullet = _line(contract, "- `CLAUDE_MD_LIMIT:`")
    for needle in ("`MODE=fix-review` or `fix-pr`", f"`{LIMIT_LINE}`", "` in the merge with <BASE_BRANCH>`", "`REVIEW_ROUND` and `FEEDBACK` are not required"):
        assert needle in bullet, needle
    assert contract.index("- `FEEDBACK=<abs>`") < contract.index(bullet) < contract.index("- `MODE_PIPELINE=")
    assert "without `CLAUDE_MD_LIMIT:`" in _line(contract, "If `WORKTREE`")


@pytest.mark.parametrize("name", DEV_AGENTS)
def test_dev_agents_describe_the_limit_round(name):
    text = _agent(name)
    round_ = _subsection(text, "CLAUDE.md limit round")
    for needle in (
        "do only this",
        f"{ClaudeMdLimit.LINES} lines or fewer",
        "even when the plan does not list them",
        "diff HEAD...<BASE_BRANCH> -- <file>",
        "`fix(<KEY>): bring CLAUDE.md under the line limit`",
        "`Limit-Fix: claude-md`",
        "same 2-attempt limit",
        "`## CLAUDE.md limit fix`",
        "`## Guidance applied`",
        "`docs(<KEY>): update dev report for the CLAUDE.md limit`",
        "trim nothing in that file",
        "`RESULT: OK",
    ):
        assert needle in round_, needle
    assert text.index("### MODE=fix-pr") < text.index("### CLAUDE.md limit round") < text.index("### Rules")


def test_planner_keeps_a_claude_md_within_the_limit():
    steps = _section(_agent("ticket-planner"), "Your task")
    line = _line(steps, "A step that adds to a `CLAUDE.md`")
    for needle in (f"{ClaudeMdLimit.LINES} lines or fewer", "even when the ticket asks for more", f"`{ProtectedText.BINDING}`", "links to", *ALWAYS_LOADED):
        assert needle in line, needle
    assert steps.index("- `## Steps`") < steps.index(line) < steps.index("- `## Tasks`")


def test_reviewer_reports_an_over_limit_claude_md_as_critical():
    task = _section(_agent("ticket-reviewer"), "Your task")
    line = _line(task, "ls-files -- ':(glob)**/CLAUDE.md'")
    for needle in (
        "changed or not",
        f"more than {ClaudeMdLimit.LINES} lines",
        "`## Critical` finding",
        "also with `REVIEW_SINCE`",
        "no plan, decision or feedback item excuses it",
        "`## Important` finding",
        *ALWAYS_LOADED,
    ):
        assert needle in line, needle


def test_retrospective_notes_apply_only_within_the_limit():
    line = _line(_agent("ticket-retrospective"), "- `## Notes for the CLAUDE.md review`:")
    assert f"`The CLAUDE.md review applies these notes only within the {ClaudeMdLimit.LINES}-line limit of a CLAUDE.md.`" in line
    assert "You do not change CLAUDE.md." in line


SKILL = GD / "skills" / "ticket" / "SKILL.md"
LIMIT_SECTION = "8a. CLAUDE.md limit check"
LIMIT_COMMAND = 'maint.py" check-claude-md-limit --ref HEAD --cwd <wt>'
TICKET_PUSH = re.compile(r"git(?: -C <\w+>)? push\b")


def _skill() -> str:
    return SKILL.read_text(encoding="utf-8")


def _step(section: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", section, re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(0)


def _limit() -> str:
    return _section(_skill(), LIMIT_SECTION)


def _complete() -> str:
    return _section(_skill(), "9a. Complete")


def _address_review() -> str:
    return _section(_skill(), "9b. Address PR review (`--address-review`)")


def _auto_merge() -> str:
    return _section(_skill(), "9e. Auto-merge into the base branch")


def test_the_limit_section_sits_between_review_and_resume():
    text = _skill()
    assert text.index("## 8. Review stage and loop") < text.index(f"## {LIMIT_SECTION}") < text.index("## 9. Resume")


def test_the_limit_holds_in_every_mode_and_nothing_waives_it():
    section = _limit()
    for needle in (
        f"more than {ClaudeMdLimit.LINES} lines",
        "every mode (`light` included)",
        "`--auto-approve`",
        "`--auto-merge`",
        "**Accept as is** (H5)",
        "the developer says",
        "Nothing configures it",
        LIMIT_COMMAND,
    ):
        assert needle in section, needle
    assert "it never waives the limit of section 8a" in _section(_skill(), "8. Review stage and loop")


def test_the_limit_command_parses():
    span = next(line for line in _limit().splitlines() if LIMIT_COMMAND in line)
    argv = span.split('maint.py" ', 1)[1].rstrip("`").replace("<wt>", "x").split()
    cli = MaintCli(env={}, run=None, gh_run=None, now=None, is_alive=None, out=None, err=None)
    opts = cli.parse_args(argv)
    assert (opts["command"], opts["ref"], opts["cwd"]) == ("check-claude-md-limit", "HEAD", "x")


def test_the_limit_section_has_one_fix_round_then_stops():
    section = _limit()
    for needle in (
        "Any other exit, for whatever reason, blocks the push and the merge",
        f'`"outcome": "{ClaudeMdLimit.REASON}"`',
        "one fix round",
        "does not change `reviewRound`",
        "`MODE=fix-review`",
        "`MODE=fix-pr`",
        "`CLAUDE_MD_LIMIT:`",
        f"`{LIMIT_LINE}`",
        "without the `Plan-Step:` check",
        "a run without a commit is not a failure",
        'set `stage: "review"`',
        f"`<file>: <n> lines, limit {ClaudeMdLimit.LINES}`",
        "nothing was pushed or merged",
        "No option pushes or merges",
        "`Requires Python 3.14+`",
        "There is no Skip",
    ):
        assert needle in section, needle


def test_the_stop_offers_no_push_and_no_merge():
    stop = _line(_limit(), "Over the limit again after that round")
    options = re.findall(r"\*\*([^*]+)\*\*", stop)
    assert [option.split(" (")[0] for option in options] == ["Shorten it by hand, then check again", "Another fix round", "Abort"]
    assert not any("push" in option.lower() or "merge" in option.lower() for option in options)
    other = _line(_limit(), "Any other non-zero exit")
    assert re.findall(r"\*\*([^*]+)\*\*", other) == ["Retry", "Abort"]


def test_the_prompt_block_has_the_limit_lines_before_the_decisions():
    block = _section(_skill(), "4. Stage prompt and result handling").split("```")[1]
    assert block.index("CLAUDE_MD_LIMIT:") < block.index("DECISIONS:")
    assert f"limit {ClaudeMdLimit.LINES}" in block
    assert " in the merge with <BASE_BRANCH>" in block


def test_complete_checks_the_limit_before_the_push_and_before_auto_merge():
    step = _step(_complete(), 3)
    check = step.index("section 8a")
    assert step.index("The tree must be clean") < check < step.index("go to section 9e now")
    assert check < step.index("push -u origin")
    assert "except the fix round of section 8a" in _complete()


def test_address_review_checks_the_limit_before_the_push():
    step = _step(_address_review(), 8)
    assert step.index("section 8a") < step.index("push with a plain")
    assert "the limit fix round of section 8a" in _address_review().split("1. **Preconditions.**")[0]


def test_auto_merge_always_checks_the_merge_commit_before_its_push():
    section = _auto_merge()
    push = "git -C <wt> push origin HEAD:refs/heads/<baseBranch>"
    assert section.index("section 8a on the merge commit") < section.index(push)
    step = _step(section, 4)
    for needle in (
        "**always**",
        "`git -C <wt> switch <branch>` first (the merge commit is dropped",
        "` in the merge with <BASE_BRANCH>`",
        "continues at section 9a step 2, as in step 3, so the limit check runs before that push",
    ):
        assert needle in step, needle
    assert "only one that passed step 4" in _step(section, 5)
    assert "steps 2 to 4 again" in _step(section, 5)
    assert "except the fix round of section 8a" in section


def test_every_push_of_the_ticket_skill_is_in_a_section_that_checks_the_limit():
    sections = re.split(r"^(?=## )", _skill(), flags=re.MULTILINE)
    pushing = [section for section in sections if TICKET_PUSH.search(section)]
    assert [section.split(".")[0] for section in pushing] == ["## 9a", "## 9b", "## 9e"]
    assert all("section 8a" in section for section in pushing)


REPO = GD.parents[1]
ROOT_CLAUDE = REPO / "CLAUDE.md"
WORKFLOW = REPO / ".github" / "workflows" / "test.yml"
CI_COMMAND = (
    "bash plugins/gated-dev-simple-workflow/scripts/run.sh plugins/gated-dev-simple-workflow/scripts/maint.py "
    "check-claude-md-limit --ref HEAD"
)


def test_root_claude_md_has_the_binding_limit_rule():
    text = ROOT_CLAUDE.read_text(encoding="utf-8")
    assert ProtectedText.BINDING in _line(text, "## CLAUDE.md size")
    section = _section(text, "CLAUDE.md size")
    for needle in (
        f"at most {ClaudeMdLimit.LINES} lines",
        "no exception and no setting",
        "a normal doc it links to",
        *ALWAYS_LOADED,
        "check-claude-md-limit",
        "CI",
    ):
        assert needle in section, needle
    assert "`check-claude-md-limit`" in _line(text, "- Maintenance base (")
    assert "`maint.py check-claude-md-limit`" in _line(text, "- Plan approval is always a stop point")


def test_no_claude_md_of_this_repository_is_over_the_limit():
    assert ClaudeMdLimit(REPO, ProcessRunner.default_run).working_tree() == []


def test_ci_checks_the_limit_in_the_python_job():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert re.search(r"^on:\n  push:\n    branches: \[main\]\n  pull_request:\n", text, re.MULTILINE)
    job = re.split(r"^  [\w-]+:\n", text.split("\n  python:\n", 1)[1], maxsplit=1, flags=re.MULTILINE)[0]
    assert job.index("- run: uv sync") < job.index(CI_COMMAND)


GUIDE = GD / "README.md"
REFERENCES = GD / "skills" / "ticket" / "references"
SHOWN_COMMAND = "bash scripts/run.sh scripts/maint.py check-claude-md-limit --ref HEAD"


def _flat(text: str) -> str:
    return " ".join(text.split())


def _reference(name: str) -> str:
    return (REFERENCES / name).read_text(encoding="utf-8")


def _guide() -> str:
    return GUIDE.read_text(encoding="utf-8")


def test_maintenance_reference_documents_the_limit_command():
    text = _reference("maintenance.md")
    row = _line(text, "| `check-claude-md-limit [--ref REF]` |")
    for needle in (
        f"{ClaudeMdLimit.LINES}-line limit",
        "Reads no config",
        "Exit 0 within the limit",
        "1 over it",
        "2 for a usage error",
        '"outcome": "ok"',
        f"`{ClaudeMdLimit.REASON}`",
        "`file`, `lines`, `limit`",
    ):
        assert needle in row, needle
    assert "`check-claude-md-limit`" in _flat(text.split("`due`, `corpus`, `status`", 1)[1].split("\n\n", 1)[0])


def test_maintenance_reference_documents_the_review_with_the_limit():
    section = _section(_reference("maintenance.md"), "The CLAUDE.md review")
    row = _line(section, f"| `{ClaudeMdLimit.REASON}` |")
    for needle in (f"more than {ClaudeMdLimit.LINES} lines", "changed or not", "independent of `--budget`", "named `CLAUDE.md`"):
        assert needle in row, needle
    flow = _flat(section.split("**Flow.**", 1)[1].split("\n\n", 1)[0])
    for needle in (f"first condenses that target to {ClaudeMdLimit.LINES} lines or fewer", "before anything is added", f"only `{ClaudeMdLimit.REASON}` problems", "by hand"):
        assert needle in flow, needle


def test_pipeline_spec_documents_the_limit():
    spec = _reference("pipeline-spec.md")
    principle = _line(_section(spec, "2. Principles"), f"{ClaudeMdLimit.LINES} lines")
    assert "not a setting" in principle and "§8a" in principle
    stops = _flat(_section(spec, "3. Human interaction points"))
    for needle in ("**Shorten it by hand, then check again**", "**Another fix round**", "**Abort**", "No option pushes or merges", "nothing waives the limit"):
        assert needle in stops, needle
    stages = _section(spec, "5. Stages")
    assert "§8a" in _line(stages, "| complete | orchestrator |")
    assert "§8a" in _line(stages, "| addressing_review |")
    for needle in ("`CLAUDE_MD_LIMIT:`", f"`{LIMIT_LINE}`", "`Limit-Fix: claude-md`"):
        assert needle in stages, needle
    assert "§8a" in _subsection(spec, "5a. PR follow-up")


def test_readme_documents_the_limit():
    section = _flat(_subsection(_guide(), "CLAUDE.md line limit"))
    for needle in (
        f"more than {ClaudeMdLimit.LINES} lines",
        "not a setting",
        SHOWN_COMMAND,
        "Exit 0",
        "2 is a usage error",
        "one fix round",
        "another always-loaded file",
        "`(binding)`",
        "**Shorten it by hand, then check again**",
        "**Abort**",
    ):
        assert needle in section, needle


@pytest.mark.parametrize("heading", ["CLAUDE.md review", "Auto-merge (no PR)", "After the PR is open"])
def test_readme_sections_point_to_the_limit(heading):
    assert "(#claudemd-line-limit)" in _subsection(_guide(), heading)


def test_readme_history_records_the_limit_decisions():
    text = _guide()
    heading = "### CLAUDE.md line limit (December 2026)"
    assert text.index(heading) < text.index("\n## Requirements")
    entry = _flat(text.split(heading, 1)[1].split("\n## ", 1)[0])
    for needle in ("A constant, not a setting", "Checked on the commit that is pushed", "The whole branch", "Protected text is never trimmed", "Report only instead of a failure"):
        assert needle in entry, needle
