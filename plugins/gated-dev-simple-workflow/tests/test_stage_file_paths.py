"""Committed stage files hold no machine-local absolute path: the planner's rule and the reviewer's check."""

import re

import pytest

from gd_testkit import GD


def _task(name: str) -> str:
    return (GD / "agents" / f"{name}.md").read_text(encoding="utf-8").split("## Your task")[1]


def _reviewer_check() -> str:
    lines = [line for line in _task("ticket-reviewer").splitlines() if line.startswith("- no machine-local absolute path")]
    assert len(lines) == 1
    return lines[0]


def _pattern() -> re.Pattern:
    match = re.search(r"git -C <WORKTREE> grep -nE '([^']+)' -- <TICKET_DIR>", _reviewer_check())
    assert match
    return re.compile(match.group(1))


def test_planner_writes_the_placeholder_instead_of_a_machine_path():
    task = _task("ticket-planner")
    for needle in (
        "Never write an absolute path of this machine in it",
        "the literal placeholder `<WORKTREE>`",
        "repo-relative paths",
    ):
        assert needle in task, needle


def test_reviewer_reports_machine_paths_in_stage_files():
    check = _reviewer_check()
    for needle in ("`## Important` finding", "`ticket.md`", "`## Minor` finding", "never copy the path itself"):
        assert needle in check, needle


@pytest.mark.parametrize("root", ["/Users", "/home"])
def test_reviewer_pattern_finds_machine_paths(root):
    assert _pattern().search(f"cd {root}/someone/my-app && make test")


@pytest.mark.parametrize("line", ["cd <WORKTREE> && make test", "`/Users/` and `/home/` paths", "docs/tickets/PROJ-1/plan.md"])
def test_reviewer_pattern_ignores_placeholders_and_relative_paths(line):
    assert not _pattern().search(line)
