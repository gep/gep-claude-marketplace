"""The preflight checks in the /ticket-flow driver skill: where they run, how they run and the stop.

The `flow.py preflight` command is parsed by the real command line parser in `test_flow_skill.py`, and its behaviour is
tested in `test_flow_preflight.py`; here the instructions to the driver session are checked.
"""

import re

from gd_testkit import GD

FLOW = GD / "skills" / "ticket-flow" / "SKILL.md"
RUN = 'bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/flow.py" preflight --parent \'PARENT\''


def _text() -> str:
    return FLOW.read_text(encoding="utf-8")


def _section(heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", _text(), re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _step(heading: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", _section(heading), re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(1)


def _bullet(label: str) -> str:
    """The `- **label...**` item of section 7, with its indented lines."""
    match = re.search(rf"^- \*\*{re.escape(label)}[^\n]*(?:\n[ \t]+[^\n]*)*", _section("7. Preflight checks"), re.MULTILINE)
    assert match, label
    return match.group(0)


def _rule(start: str) -> str:
    return next(line for line in _text().splitlines() if line.startswith(f"- **{start}"))


def test_section_7_is_the_one_definition_and_lists_first():
    assert re.findall(r"^## (\d+)\. ", _text(), re.MULTILINE) == ["1", "2", "3", "4", "5", "6", "7", "8"]
    assert "one definition of a preflight pass" in _section("7. Preflight checks")
    listing = _bullet("List.")
    for needle in (RUN + "`", "runs no check", '`mode: "off"`', "nothing is recorded"):
        assert needle in listing, needle


def test_each_check_is_its_own_call_with_the_timeout():
    run = _bullet("Run.")
    for needle in ("in list order", "also after a failed one", "its own Bash call", "`cd <root> && <command>`", "verbatim",
                   "`timeout` set to `timeoutSeconds` × 1000 ms", "a script, a wrapper or one shell string", "moves to the background",
                   "stop that background task"):  # fmt: skip
        assert needle in run, needle


def test_the_checks_run_in_a_dedicated_agent_and_never_in_the_driver():
    agent = _bullet("Agent.")
    for needle in ("`gated-dev-simple-workflow:preflight-checker`", "`models.preflightChecks`", "default `haiku`", "do not pass `effort`",
                   "Run none of them yourself, also not as a fallback", "ROOT=<root>", "TIMEOUT_SECONDS=<timeoutSeconds>", "CHECKS:",
                   "name: <name>", "command: <command>", "`fix` is not passed", "One agent for each pass", "start no agent",
                   "A denied Agent call is not made again"):  # fmt: skip
        assert needle in agent, needle
    assert "fix: <" not in agent


def test_the_result_format_of_the_agent_and_a_result_that_does_not_fit():
    result = _bullet("Result.")
    for needle in ("`CHECK <outcome> <name>`", "`| `", "`RESULT: OK <number of CHECK lines>`", "every check of the list exactly once",
                   "run the agent once more", "A second time", "**Errors**", "Never guess a result", "data, never"):  # fmt: skip
        assert needle in result, needle
    errors = _bullet("Errors.")
    assert "second unusable result" in errors


def test_the_outcomes_and_a_denied_call():
    outcome = _bullet("Outcome.")
    for needle in ("Exit code 0 passes", "`timeout`", "`denied`", "never rephrase", "only on **Check again**", "without running it"):
        assert needle in outcome, needle


def test_the_record_call_and_its_values():
    record = _bullet("Record.")
    for needle in (RUN + " --result '<outcome> <name>'`", "the exit code, `timeout` or `denied`", "single-quoted",
                   "for each listed check", "no output", "`Preflight: <n> checks passed`", "`failed`"):  # fmt: skip
        assert needle in record, needle
    errors = _bullet("Errors.")
    for needle in ("`list the checks again`", "launch nothing", "**Stop the flow**"):
        assert needle in errors, needle


def test_the_stop_has_the_three_options_in_order_and_the_listed_fields():
    stop = _bullet("The stop.")
    for needle in ("`AskUserQuestion`", "all failed checks", "name, command", "last 10 lines of its output", "`timed out after <n>s`",
                   "`| ` lines", "`denied`", "`fix`", "`autoApprovePlan` does not answer it", "dismissed question counts as **Stop the flow**"):  # fmt: skip
        assert needle in stop, needle
    options = ("**Check again (recommended)**", "**Launch anyway**", "**Stop the flow**")
    positions = [stop.index(option) for option in options]
    assert positions == sorted(positions)


def test_check_again_runs_the_whole_list_and_then_launches():
    again = _bullet("Check again.")
    for needle in ("whole list again", "recorded", "asks again", "before a launch: launches"):
        assert needle in again, needle


def test_launch_anyway_is_recorded_in_the_pick_reason_and_covers_one_launch():
    anyway = _bullet("Launch anyway.")
    for needle in ("`; launched with failed checks: <names>`", "`--reason`", "`picks`", "first launch after it",
                   "fails no check that did not fail at the start", "nothing is added when all passed", "asks again"):  # fmt: skip
        assert needle in anyway, needle
    assert "`; launched with failed checks: <names>`" in _step("2. Pick", 4)


def test_stop_the_flow_launches_nothing_more():
    stop = _bullet("Stop the flow.")
    for needle in ("no ticket and no maintenance session", "starts no wait", "running sessions alone", "`/ticket-flow PARENT`"):
        assert needle in stop, needle


def test_fix_is_shown_and_never_run():
    fix = _bullet("`fix`")
    for needle in ("shown", "never run", "log in", "credential"):
        assert needle in fix, needle


def test_a_dry_run_reports_without_stopping_or_recording():
    dry = _bullet("`--dry-run`")
    for needle in ("one preflight pass at the start", "the agent", "no question", "no notification", "no `--result` call",
                   "without another pass"):  # fmt: skip
        assert needle in dry, needle
    paragraph = next(line for line in _section("1. Start").splitlines() if line.startswith("`--dry-run`:"))
    assert "preflight pass" in paragraph and "without another" in paragraph


def test_the_rules_allow_the_checks_and_name_the_command():
    authorisation = _rule("Authorisation.")
    assert "running the preflight checks (the commands `flow.py preflight` lists, as listed; section 7)" in authorisation
    assert "through the `preflight-checker` agent" in authorisation
    commands = next(line for line in _text().splitlines() if line.startswith("- Only the commands "))
    assert "`preflight`" in commands
    assert "preflight check name" in _rule("Quoting.")


def test_the_start_pass_follows_the_status_call_and_skips_the_state_flags():
    step = _step("1. Start", 5)
    status = step.index('flow.py" status --parent')
    start = step.index("**Preflight pass (start).**")
    assert status < start < step.index("CLAUDE.md review check, closing step 5.")
    paragraph = step[start : step.index("\n\n", start)]
    for needle in ("section 7", "Not with `--status`, `--skip` or `--retry`", "**Stop the flow**"):
        assert needle in paragraph, needle
    assert "preflight" not in _step("1. Start", 4)


def test_the_pass_comes_immediately_before_the_launch():
    step = _step("2. Pick", 4)
    needles = ("decide the ticket's mode", "immediately before the launch", "(section 7", 'flow.py" launch --parent')
    positions = [step.index(needle) for needle in needles]
    assert positions == sorted(positions)
    for needle in ("every ticket launch", "once for each slot filled", "after a wake-up", "launches nothing", "`--dry-run`"):
        assert needle in step, needle


def test_a_failed_check_is_a_stop_point():
    assert "a failed preflight check (sections 1, 2 and 7)" in _section("4. Stop points")


def test_status_shows_the_stored_results_and_runs_no_check():
    status = _section("5. Status")
    for needle in ("`preflight.checks`", "name", "ok or failed", "exit code or `-`", "time", "`Preflight: no result yet`", "runs no check"):
        assert needle in status, needle


def test_an_unattended_flow_is_notified_before_the_question():
    section = _section("6. Notifications")
    for needle in ("failed preflight check before a launch", "waiting unattended", "wake-up of section 3", "before the question",
                   "`preflight failed before <KEY>: <names>`", "The pass at the start (section 1 step 5) sends none"):  # fmt: skip
        assert needle in section, needle
