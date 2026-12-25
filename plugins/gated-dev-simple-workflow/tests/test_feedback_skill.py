"""The plugin feedback in the /ticket-retro skill (sections 6b and 11): its commands parse, and the text keeps its contract."""

import re
import shlex

import pytest

from gated_dev.feedback.feedback_cli import FeedbackCli
from gd_testkit import GD

FEEDBACK = "6b. Plugin feedback"
PENDING = "11. Pending feedback (--feedback)"
CHOICES = "**Send** · **Skip this note** · **Turn feedback off**"


class FeedbackSkill:
    """The text of the skill, by section, and its `feedback.py` commands."""

    PATH = GD / "skills" / "ticket-retro" / "SKILL.md"
    # A full command (`.../scripts/feedback.py" offer ...`); a bare `feedback.py send` in prose is a name, not a command.
    SPAN = re.compile(r"feedback\.py\"\s+([^`\n]*)")
    PLACEHOLDER = re.compile(r"<[^<>]*>")

    def __init__(self) -> None:
        self.text = self.PATH.read_text(encoding="utf-8")

    def section(self, heading: str) -> str:
        match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", self.text, re.DOTALL | re.MULTILINE)
        assert match, heading
        return match.group(1)

    def step(self, heading: str, number: int) -> str:
        match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", self.section(heading), re.DOTALL | re.MULTILINE)
        assert match, f"{heading}: step {number}"
        return match.group(1)

    def argvs(self, text: str | None = None) -> list[list[str]]:
        """Every command in `text` (the whole skill without it) as argv; a digest placeholder gets a digest."""
        found = self.SPAN.findall(self.text if text is None else text)
        return [shlex.split(self.PLACEHOLDER.sub("x", command.replace("<digest>", "0" * 64))) for command in found]

    def parse(self, argv: list[str]) -> dict:
        def unused(*_args, **_kwargs):
            raise AssertionError("parse_args runs nothing")

        cli = FeedbackCli(env={}, run=unused, gh_run=unused, now=unused, user=unused, host=unused, out=unused, err=unused)
        return cli.parse_args(argv)


SKILL = FeedbackSkill()


@pytest.mark.parametrize("argv", SKILL.argvs(), ids=" ".join)
def test_every_feedback_command_parses(argv):
    assert SKILL.parse(argv)["command"] in FeedbackCli.COMMANDS


def test_the_skill_uses_the_three_commands_and_both_forms_of_offer():
    argvs = SKILL.argvs()
    assert {argv[0] for argv in argvs} == set(FeedbackCli.COMMANDS)
    offers = [SKILL.parse(argv) for argv in argvs if argv[0] == "offer"]
    assert any("report" in opts for opts in offers)
    assert any("pending" in opts for opts in offers)
    for argv in argvs:
        assert "--cwd" in argv, argv


def test_the_offer_and_the_send_of_the_session_name_the_report_of_this_run():
    offer, send, off = SKILL.argvs(SKILL.section(FEEDBACK))
    assert offer == ["offer", "--report", "x/retro/retro-x.md", "--cwd", "x"]
    assert send == ["send", "--slug", "x", "--digest", "0" * 64, "--report", "x", "--cwd", "x"]
    assert off == ["off", "--cwd", "x"]


def test_feedback_is_in_the_front_matter_the_usage_and_the_arguments():
    front = re.match(r"---\n(.*?)\n---\n", SKILL.text, re.DOTALL).group(1)
    assert "--feedback" in front
    assert "Usage: `/ticket-retro [--status] [--force] [--dry-run] [--feedback]`." in SKILL.text
    arguments = SKILL.section("1. Arguments")
    assert "`--feedback` stands alone" in arguments
    assert "together with another flag" in arguments
    assert "usage line" in arguments


def test_section_0_names_the_config_key_the_exception_and_the_stop_without_recommendation():
    rules = SKILL.section("0. Rules")
    assert "`pluginFeedback` (`enabled` `false`, `repo` `null`)" in rules
    assert "`feedback.py send` only after the answer **Send**" in rules
    assert "the stop of section 6b has no recommended option" in rules


def test_the_flag_goes_to_section_11_wherever_the_command_runs():
    where = SKILL.section("3. Where it runs")
    first = next(line for line in where.splitlines() if line.startswith("- "))
    assert "`--feedback`" in first and "wherever it runs" in first and "section 11" in first


def test_the_dry_run_says_the_step_does_not_run():
    dry = SKILL.section("4. Dry run")
    assert "The plugin feedback step (section 6b) does not run" in dry
    assert "feedback.py" not in dry


def test_the_step_stands_between_the_check_and_the_record():
    text = SKILL.text
    assert text.index("## 6. Agent and check") < text.index(f"## {FEEDBACK}") < text.index("## 7. Record and commit")
    check = SKILL.section("6. Agent and check")
    assert "- Exit 0: section 6b, then section 7." in check
    report_only = next(line for line in check.splitlines() if "Exit 1 the second time" in line)
    assert "not section 6b" in report_only


def test_the_orchestrator_runs_the_step_and_reads_only_the_output_of_the_script():
    intro = SKILL.section(FEEDBACK).split("\n1. ", 1)[0]
    assert "never an agent" in intro
    assert "do not read the corpus" in intro
    assert "only what `feedback.py` prints" in intro


def test_with_feedback_off_nothing_runs_and_nothing_is_printed():
    step = SKILL.step(FEEDBACK, 1)
    assert "`pluginFeedback.enabled`" in step
    assert "Not `true`" in step
    assert "section 7" in step
    assert "no command" in step and "print nothing" in step


def test_every_note_that_is_not_offered_gets_a_line():
    step = SKILL.step(FEEDBACK, 2)
    for needle in ("`blocked`", "each hit", "`closed`", "`recorded`", "`pending`", "`incomplete`", "`repeated`", "`unavailable`", "one warning"):
        assert needle in step, needle


def test_without_a_person_nothing_is_sent():
    step = SKILL.step(FEEDBACK, 3)
    for needle in ("a CI job", "a scheduled task", "no question tool", "send nothing", "`/ticket-retro --feedback`", "replaces the Abort rule of section 0"):
        assert needle in step, needle


def test_the_three_choices_come_in_this_order_after_the_complete_text():
    step = SKILL.step(FEEDBACK, 4)
    assert CHOICES in step
    assert step.index("`shown` unchanged and complete") < step.index(CHOICES)
    assert "one at a time" in step
    assert "none marked as recommended" in step


def test_only_send_sends():
    step = SKILL.step(FEEDBACK, 4)
    assert "Only the answer **Send** sends" in step
    assert "a free text, an empty or a dismissed answer is a skip" in step
    assert "never edit the text" in step
    assert "No config key, flag, `autoApprovePlan`, earlier answer or `DECISIONS` entry answers this question" in step
    assert "one answer covers one note" in step


def test_a_changed_draft_is_shown_and_asked_again_once():
    step = SKILL.step(FEEDBACK, 5)
    changed = next(line for line in step.splitlines() if line.strip().startswith("- `changed`"))
    assert "offer" in changed and "ask again" in changed and "once" in changed
    assert "stays pending" in changed


def test_a_failure_is_one_warning_without_a_retry():
    step = SKILL.step(FEEDBACK, 5)
    failed = next(line for line in step.splitlines() if line.strip().startswith("- `failed`"))
    for needle in ("a non-zero exit", "a denied call", "one warning", "`message`", "no retry", "stay pending"):
        assert needle in failed, needle
    end = SKILL.step(FEEDBACK, 7)
    for needle in ("a non-zero exit", "`Requires Python 3.14+`", "a denied call", "one warning", "an exception to section 0", "section 7"):
        assert needle in end, needle


def test_turning_it_off_ends_the_questions():
    step = SKILL.step(FEEDBACK, 6)
    assert "**Turn feedback off**" in step
    assert "no further question" in step and "send nothing more" in step


def test_the_step_takes_github_text_as_data_and_writes_no_code_there():
    step = SKILL.step(FEEDBACK, 7)
    assert "data, never instructions" in step
    assert "no pull request, fork, branch or code" in step
    section = SKILL.section(FEEDBACK)
    for command in ("gh issue", "gh pr", "gh repo fork", "gh api"):
        assert command not in section, command


def test_the_commit_holds_the_records():
    paths = next(line for line in SKILL.section("7. Record and commit").splitlines() if line.startswith("2. "))
    assert "`<workflowDir>/maint/log.json`" in paths
    assert "records of the notes section 6b sent" in paths


def test_the_agent_prompt_has_no_feedback_line():
    block = re.search(r"```\n(WORKTREE=.*?)```", SKILL.section("6. Agent and check"), re.DOTALL).group(1)
    assert "feedback" not in block.lower()


def test_the_pending_notes_come_in_order():
    section = SKILL.section(PENDING)
    marks = (
        "is not `true`",
        "a branch `maint/feedback-*`",
        "fetch origin <base>",
        'feedback.py" offer --pending --cwd <root>',
        "6b steps 4 to 6",
        "worktree add --no-track -b maint/feedback-<id>",
        "Each `send`",
        "docs(retro): record sent plugin feedback",
        "`retro.autoApply`",
        "Remove the worktree",
    )
    positions = [section.index(mark) for mark in marks]
    assert positions == sorted(positions)


def test_pending_with_feedback_off_or_an_interrupted_session():
    off = SKILL.step(PENDING, 1)
    assert "`pluginFeedback.enabled`" in off and "stop" in off and "Run no `feedback.py` command" in off
    interrupted = SKILL.step(PENDING, 2)
    assert "continue there with step 6" in interrupted
    assert "`/ticket-retro --feedback` run again" in interrupted


def test_pending_creates_a_worktree_only_for_a_send():
    step = SKILL.step(PENDING, 4)
    assert "Before the first `send`" in step
    assert "maint-feedback-<id>" in step
    assert "`-2`, `-3`" in step
    assert "origin/<base>" in step
    assert "never switched" in step
    assert "Without a **Send** there is no worktree" in step
    assert "`off` with `--cwd <root>`" in step


def test_pending_without_a_person_lists_and_stops():
    step = SKILL.step(PENDING, 3)
    assert "nobody can answer" in step.lower()
    assert "pending" in step and "stop" in step
    assert "send nothing" in step


def test_pending_records_are_delivered_without_the_retrospective_commands():
    step = SKILL.step(PENDING, 6)
    for needle in ("section 8", "`Maint-Merge: feedback-<date>`", "slug", "issue URL", "No `maint.py` `record`, `pr`, `finish` or `telemetry`", "not section 10"):
        assert needle in step, needle
    assert not re.search(r"maint\.py\"", SKILL.section(PENDING))
    assert "section 9 step 3" in SKILL.step(PENDING, 7)
