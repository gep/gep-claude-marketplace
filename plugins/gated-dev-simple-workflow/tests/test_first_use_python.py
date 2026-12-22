"""First use without Python 3.14: /ticket, /ticket-flow and /launch offer `.gep-sw-venv` (AD-7).

The skills ask, never create it silently, and run only `bootstrap.sh` with its two flags. `/ticket` section 2 reads the
interpreter through `launch.py --ensure-config --dry-run`, parsed here with the real command line parser.
"""

import json
import re

import pytest

from gated_dev.launch.launch_cli import LaunchCli
from gd_testkit import GD, HISTORY
from gd_testkit.release_notes import ReleaseNotes

SKILLS = {name: GD / "skills" / name / "SKILL.md" for name in ("ticket", "ticket-flow", "launch")}
BOOTSTRAP = re.compile(r"bootstrap\.sh\"([^`\n]*)")
STATUS_LINE = 'launch.py" --ensure-config --dry-run --cwd <root>'


def _text(name: str) -> str:
    return SKILLS[name].read_text(encoding="utf-8")


def _section(name: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}.*?\n(.*?)(?=\n## |\Z)", _text(name), re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


@pytest.mark.parametrize("name", list(SKILLS))
def test_the_first_use_question(name):
    text = _text(name)
    assert "**No Python 3.14 (first use).**" in text
    assert "**Create `.gep-sw-venv` now" in text
    assert "**Abort**" in text
    assert 'bootstrap.sh" --cwd <root>' in text
    assert "`--auto-approve` does not answer" in text
    assert "AskUserQuestion" in text
    assert "GATE_INFRA_PYTHON" in text


@pytest.mark.parametrize("name", list(SKILLS))
def test_bootstrap_spans_have_only_cwd_and_force(name):
    spans = BOOTSTRAP.findall(_text(name))
    assert spans
    for span in spans:
        flags = re.findall(r"--[a-z-]+", span)
        assert flags
        assert set(flags) <= {"--cwd", "--force"}, span


@pytest.mark.parametrize("name", list(SKILLS))
def test_the_failed_command_runs_again_and_failures_stop(name):
    text = _text(name)
    assert "run the failed command again" in text
    assert "second `Requires Python 3.14+`" in text
    assert "exit 3 (no `uv`)" in text


@pytest.mark.parametrize("name", ["ticket", "ticket-flow"])
def test_read_only_modes_never_ask(name):
    assert "never ask" in _text(name)


def test_ticket_section_0_asks_instead_of_going_on_with_the_file():
    text = _section("ticket", "0. Configuration and host")
    assert "show that line and go on with the file as it is" not in text
    assert "No Python 3.14 (first use)" in text


def test_ticket_keeps_the_exception_for_3a():
    rules = _text("ticket").split("## 0. Configuration and host")[0]
    assert "section 3a is the exception" in rules
    assert "No Python 3.14 (first use)" in rules


def test_ticket_section_2_reads_the_interpreter_read_only():
    status = _section("ticket", "2. Status (read-only)")
    assert STATUS_LINE in status
    assert "`python:` lines" in status
    assert "Requires Python 3.14+" in status
    opts = LaunchCli.parse_args(["--ensure-config", "--dry-run", "--cwd", "x"])
    assert opts["ensureConfig"] is True
    assert opts["dryRun"] is True


def test_launch_asks_at_the_dry_run_of_step_1():
    text = _text("launch")
    assert "dry run" in text
    assert text.index("No Python 3.14 (first use)") < text.index("1. Run a dry run first")


def test_the_readme_documents_the_project_local_python():
    readme = (GD / "README.md").read_text(encoding="utf-8")
    for needle in ("bootstrap.sh", ".gep-sw-venv", "GATE_INFRA_PYTHON"):
        assert needle in readme, needle
    assert ReleaseNotes(HISTORY.read_text(encoding="utf-8"), json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]).reached("Project-local Python and headless maintenance")
    requirements = readme[readme.index("## Requirements") : readme.index("## Install")]
    assert requirements.index(".gep-sw-venv") < requirements.index("python3.14")


def test_the_root_claude_md_names_bootstrap():
    claude_md = (GD.parents[1] / "CLAUDE.md").read_text(encoding="utf-8")
    assert "bootstrap.sh" in claude_md
    assert ".gep-sw-venv" in claude_md
