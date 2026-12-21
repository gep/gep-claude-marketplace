"""The CI cron example in `## Scheduling` of maintenance.md: what the repository controls is checked.

The example is the single ```yaml block of that section. Its `run:` steps are read line by line (no YAML library).
Claude Code's install command and flag syntax belong to Claude Code and are not checked here, except that the
`claude` calls use the flags this plugin relies on.
"""

import re
import shlex

import pytest

from gated_dev.maint.maint_cli import MaintCli
from gd_testkit import GD

MAINTENANCE = GD / "skills" / "ticket" / "references" / "maintenance.md"
WORKSPACE = "/work/my-app"
PLUGIN = "/work/plugin"
SCRIPT = re.compile(r'bash "\$PLUGIN/scripts/([\w.-]+)"')
MAINT = re.compile(r'run\.sh" "\$PLUGIN/scripts/maint\.py" ([^|]*?)\s*\|')


def _scheduling() -> str:
    text = MAINTENANCE.read_text(encoding="utf-8")
    match = re.search(r"^## Scheduling\n(.*?)(?=\n## |\Z)", text, re.DOTALL | re.MULTILINE)
    assert match
    return match.group(1)


def _example() -> str:
    blocks = re.findall(r"```yaml\n(.*?)```", _scheduling(), re.DOTALL)
    assert len(blocks) == 1
    return blocks[0]


def _run_lines() -> list[str]:
    """The lines of every `run:` step, a block scalar (`run: |`) or a one-line value, in file order."""
    lines = _example().splitlines()
    found = []
    i = 0
    while i < len(lines):
        match = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", lines[i])
        i += 1
        if not match:
            continue
        indent = len(match.group(1))
        if match.group(2) not in ("|", ">"):
            found.append(match.group(2))
            continue
        while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent + 1):
            if lines[i].strip():
                found.append(lines[i].strip())
            i += 1
    return found


def _maint_cli() -> MaintCli:
    def unused(*_args, **_kwargs):
        raise AssertionError("parse_args runs nothing")

    return MaintCli(env={}, run=unused, gh_run=unused, now=unused, is_alive=unused, out=unused, err=unused)


def _joined() -> list[str]:
    """`run:` lines with a trailing backslash joined to the next one, so a command is one string."""
    joined = []
    pending = ""
    for line in _run_lines():
        if line.endswith("\\"):
            pending += line[:-1].rstrip() + " "
            continue
        joined.append(pending + line)
        pending = ""
    assert not pending
    return joined


def test_the_section_has_one_example_and_it_has_run_steps():
    assert _run_lines()
    assert "schedule:" in _example()
    assert "workflow_dispatch:" in _example()


def test_the_example_grants_what_the_sessions_need():
    example = _example()
    assert re.search(r"^\s*contents: write$", example, re.MULTILINE)
    assert re.search(r"^\s*pull-requests: write$", example, re.MULTILINE)
    assert "ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}" in example
    assert "GH_TOKEN: ${{ github.token }}" in example
    assert "fetch-depth: 0" in example
    assert "astral-sh/setup-uv@" in example


def test_plugin_is_set_in_a_step_before_its_first_use():
    """GitHub Actions has no `runner` context in a workflow-level `env:`, so `PLUGIN` goes to `$GITHUB_ENV`."""
    example = _example()
    assert "${{ runner." not in example
    assert not re.search(r"^\s*PLUGIN:", example, re.MULTILINE)
    lines = _joined()
    setter = 'echo "PLUGIN=$RUNNER_TEMP/gep-claude-marketplace/plugins/gated-dev-simple-workflow" >> "$GITHUB_ENV"'
    assert setter in lines
    clone = next(i for i, line in enumerate(lines) if line.startswith("git clone"))
    assert '"$RUNNER_TEMP/gep-claude-marketplace"' in lines[clone]
    first_use = next(i for i, line in enumerate(lines) if "$PLUGIN" in line and line != setter)
    assert clone < lines.index(setter) < first_use


def test_every_script_the_example_runs_exists():
    names = {m for line in _joined() for m in SCRIPT.findall(line)}
    assert {"bootstrap.sh", "run.sh"} <= names
    for name in names:
        assert (GD / "scripts" / name).is_file(), name
    for line in _joined():
        for script in re.findall(r'"\$PLUGIN/scripts/([\w.-]+)"', line):
            assert (GD / "scripts" / script).is_file(), script


def _maint_argvs() -> list[list[str]]:
    argvs = []
    for line in _joined():
        for match in MAINT.finditer(line):
            text = match.group(1).replace('"$GITHUB_WORKSPACE"', WORKSPACE)
            argvs.append(shlex.split(text))
    return argvs


@pytest.mark.parametrize("argv", _maint_argvs(), ids=lambda argv: " ".join(argv))
def test_maint_commands_parse(argv):
    assert _maint_cli().parse_args(argv)["command"] in MaintCli.COMMANDS


def test_both_due_checks_are_there():
    argvs = _maint_argvs()
    kinds = {argv[argv.index("--kind") + 1] for argv in argvs if argv[0] == "due"}
    assert kinds == {"retro", "claude-md"}
    for argv in argvs:
        assert "--fetch" in argv


def test_bootstrap_has_only_its_flags_and_comes_before_the_first_run_sh():
    lines = _joined()
    flags = set()
    for line in lines:
        match = re.search(r'bootstrap\.sh"\s*([^|;&]*)', line)
        if match:
            flags.update(token for token in shlex.split(match.group(1)) if token.startswith("--"))
    assert flags
    assert flags <= {"--cwd", "--force"}
    first_bootstrap = next(i for i, line in enumerate(lines) if "bootstrap.sh" in line)
    first_run = next(i for i, line in enumerate(lines) if "run.sh" in line)
    assert first_bootstrap < first_run


def test_the_claude_calls_run_the_two_skills_headless_with_the_plugin():
    calls = [line for line in _joined() if re.search(r"\bclaude -p\b", line)]
    assert len(calls) == 2
    prompts = []
    for call in calls:
        argv = shlex.split(call[call.index("claude -p") :].split("; fi")[0])
        assert argv[0:2] == ["claude", "-p"]
        assert "--plugin-dir" in argv
        assert argv[argv.index("--plugin-dir") + 1] == "$PLUGIN"
        assert "--permission-mode" in argv
        assert "--allowedTools" in argv
        prompts.append(argv[2])
    assert {p.rsplit(":", 1)[-1] for p in prompts} == {"ticket-retro --force", "claude-md-review --force"}


def test_the_example_never_forces_a_push_and_names_no_mcp_server():
    example = _example()
    assert not re.search(r"git push[^\n]*(--force|-f\b)", example)
    assert not re.search(r"mcp__\w+", example)
    assert not re.search(r"atlassian", example, re.IGNORECASE)


def test_the_text_around_the_example_says_what_ci_changes():
    section = _scheduling()
    assert "no local config" in section
    assert "retro.enabled: false" in section
    assert "claudeMd.enabled: false" in section
