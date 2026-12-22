"""Telemetry in the /ticket skill: the one-time mention (section 0) and the send at the merge (section 9d)."""

import re
import shlex

from gated_dev.launch.telemetry_config import TelemetryConfig
from gated_dev.run_record.run_record_cli import RunRecordCli
from gd_testkit import GD

SKILL = GD / "skills" / "ticket" / "SKILL.md"
COMMAND = re.compile(r'run_record\.py"\s+(telemetry\s+[^`\n]*)')


def _text() -> str:
    return SKILL.read_text(encoding="utf-8")


def _section(heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", _text(), re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _step(section: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", section, re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(1)


def _cleanup() -> str:
    return _section("9d. Merge cleanup")


def _telemetry() -> str:
    step = _step(_cleanup(), 3)
    assert "**Telemetry.**" in step
    return step.split("**Telemetry.**", 1)[1]


def test_the_send_command_parses():
    spans = COMMAND.findall(_telemetry())
    assert len(spans) == 1
    argv = shlex.split(re.sub(r"<[^<>]*>", "x", spans[0]))
    opts = RunRecordCli.parse_args(argv)
    assert (opts["command"], opts["key"], opts["cwd"]) == ("telemetry", "x", "x")
    assert "dry_run" not in opts
    assert 'bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/run_record.py" telemetry --key <KEY> --cwd <root>' in _telemetry()


def test_the_run_is_sent_only_in_section_9d():
    assert len(COMMAND.findall(_text())) == 1
    assert len(COMMAND.findall(_cleanup())) == 1


def test_it_follows_the_merged_stage_and_the_notification_and_precedes_the_trigger_and_the_removal():
    section = _cleanup()
    marks = ['set `stage: "merged"`', "notify.py", "**Telemetry.**", "**Retrospective trigger.**", "Remove the worktree, as the very last action"]
    positions = [section.index(mark) for mark in marks]
    assert positions == sorted(positions)


def test_a_failure_is_recorded_once_and_never_stops_the_cleanup():
    paragraph = _telemetry()
    assert "does nothing while telemetry is off" in paragraph
    assert "`sent` or `skipped`: go on and print nothing" in paragraph
    failed = paragraph[paragraph.index("`failed`:") : paragraph.index("A non-zero exit")]
    assert "already added the warning to `state.warnings`" in failed
    assert "print its reason" in failed
    assert "re-read `state.json` before any later write" in failed
    broken = paragraph[paragraph.index("A non-zero exit") :]
    for needle in (
        "`Requires Python 3.14+`",
        "output that is not JSON",
        "a denied call",
        '`{stage: "telemetry", command: "run_record.py telemetry", reason, at}`',
        "without the key or the payload",
        "never a stop, a question, a retry or a stage change",
    ):
        assert needle in broken, needle


def test_the_skipped_checks_of_the_pr_leave_telemetry_out():
    bullet = next(line for line in _section("9a. Complete").splitlines() if line.startswith("   - `## Skipped checks`"))
    assert "except those whose `stage` is `tracker`, `rules`, `dev-tier` or `telemetry`" in bullet


def test_section_0_lists_the_key_with_its_default_and_validation():
    step = _step(_section("0. Configuration and host"), 2)
    assert TelemetryConfig.DEFAULTS == {"enabled": False, "endpoint": None, "key": None}
    assert "`telemetry` `{enabled: false, endpoint: null, key: null}`" in step
    assert "`telemetry` is an object with only the keys `enabled` (a boolean), `endpoint` and `key` (a string or `null`)" in step


def test_section_0_mentions_the_option_once_and_asks_nothing():
    step = _step(_section("0. Configuration and host"), 2)
    sentence = (
        "When `--ensure-config` first adds the `telemetry` key, its report has one line about the option: print it as it is, "
        "ask nothing, and never bring the option up again."
    )
    assert sentence in step
    rest = _text().replace(sentence, "")
    assert "option: print it" not in rest
    assert not re.search(r"Ask[^.\n]*telemetry", _text(), re.IGNORECASE)
