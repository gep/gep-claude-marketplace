"""ClaudeMdCheck on a real repository: a maintenance worktree compared with the commit it started from."""

from pathlib import Path

import pytest

from gated_dev.maint.claude_md_check import ClaudeMdCheck
from gated_dev.maint.claude_md_report import ClaudeMdReport
from gd_testkit.maint_repo import MaintRepo

CLAUDE_MD = """# Project

Intro line.

## Rules (binding)

- Rule one.
- Rule two.

### Detail

Detail text.

## Commands

<!-- gated-dev: keep -->
Keep this.
<!-- gated-dev: end -->

Other text.
"""
FILES = {
    "CLAUDE.md": CLAUDE_MD,
    "apps/web/CLAUDE.md": "# Web\n\nWeb notes.\n",
    "CLAUDE.local.md": "# Local\n",
    "docs/tickets/PROJ-1/ticket.md": "# PROJ-1\n",
}
TARGETS = ["CLAUDE.md", "apps/web/CLAUDE.md"]
LOG = "docs/workflow/maint/log.json"
REPORT = "docs/workflow/claude-md/2026-11-22.md"
REPORT_TEXT = """# CLAUDE.md review 2026-11-22

## Window

2026-11-15 to 2026-11-22.

## Findings

- stale: the build command moved (PROJ-1).

## Changes

- CLAUDE.md: updated the build command.

## Proposed, not applied

_None._

## Notes for the retrospective

_None._
"""


@pytest.fixture
def repo(tmp_path) -> MaintRepo:
    repo = MaintRepo(tmp_path)
    for path, text in FILES.items():
        file = repo.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    repo.git("add", "--", *FILES)
    repo.git("commit", "-q", "-m", "add files")
    repo.git("push", "-q", "origin", "main")
    return repo


@pytest.fixture
def wt(repo) -> Path:
    path = repo.tmp.resolve() / "maint-claude-md"
    repo.git("worktree", "add", "-q", "-b", "maint/claude-md-2026-11-22", str(path), "origin/main")
    return path


def check(repo: MaintRepo, wt: Path, *, report: str | None = None, budget: int | None = None, base_commit: str | None = None) -> dict:
    extra = {} if budget is None else {"budget": budget}
    commit = base_commit or repo.git("rev-parse", "origin/main")
    return ClaudeMdCheck(worktree=wt, run=repo.run, base_commit=commit, targets=TARGETS, log_path=LOG, report=report, **extra).run()


def write(wt: Path, path: str, text: str) -> None:
    file = wt / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


def edit(wt: Path, old: str, new: str, path: str = "CLAUDE.md") -> None:
    text = (wt / path).read_text()
    assert old in text
    (wt / path).write_text(text.replace(old, new, 1))


def reasons(result: dict) -> list[tuple[str, str]]:
    return [(problem["file"], problem["reason"]) for problem in result["problems"]]


# --- accepted -----------------------------------------------------------------------


def test_a_clean_change_of_a_target_with_its_report_is_accepted(repo, wt):
    edit(wt, "Other text.", "Other text, updated.")
    write(wt, REPORT, REPORT_TEXT)
    result = check(repo, wt, report=REPORT)
    assert result["outcome"] == "ok", result["problems"]
    assert result["changed"] == ["CLAUDE.md", REPORT]
    assert result["changedTargets"] == ["CLAUDE.md"]
    assert result["problems"] == []
    assert result["report"] == {"path": REPORT, "missingSections": []}
    assert result["prBody"] == ClaudeMdReport(REPORT_TEXT).pr_body()
    assert "the build command moved" in result["prBody"]


def test_an_unchanged_tree_is_accepted_without_a_report(repo, wt):
    result = check(repo, wt)
    assert result == {"outcome": "ok", "changed": [], "changedTargets": [], "problems": [], "report": None, "prBody": None}


def test_a_report_without_any_target_change_is_accepted(repo, wt):
    write(wt, REPORT, REPORT_TEXT)
    result = check(repo, wt, report=REPORT)
    assert (result["outcome"], result["changed"], result["changedTargets"]) == ("ok", [REPORT], [])


def test_the_log_may_change(repo, wt):
    write(wt, LOG, '{"version": 1}\n')
    result = check(repo, wt)
    assert (result["outcome"], result["changed"]) == ("ok", [LOG])


def test_a_change_committed_on_the_branch_counts(repo, wt):
    edit(wt, "Web notes.", "Web notes, corrected.", "apps/web/CLAUDE.md")
    repo.git("-C", str(wt), "commit", "-q", "-am", "docs: web notes")
    result = check(repo, wt)
    assert (result["outcome"], result["changedTargets"]) == ("ok", ["apps/web/CLAUDE.md"])


def test_text_after_the_binding_section_may_change(repo, wt):
    edit(wt, "## Commands\n", "## Commands\n\nRun `make test`.\n")
    assert check(repo, wt)["outcome"] == "ok"


def test_a_base_that_moved_after_the_worktree_was_created_is_not_reported(repo, wt):
    start = repo.git("rev-parse", "origin/main")
    (repo.root / "README.md").write_text("# demo, changed on the base\n")
    repo.git("commit", "-q", "-am", "docs: readme")
    repo.git("push", "-q", "origin", "main")
    moved = repo.git("rev-parse", "origin/main")
    assert moved != start
    merge_base = repo.git("-C", str(wt), "merge-base", "HEAD", "origin/main")
    assert merge_base == start
    assert check(repo, wt, base_commit=merge_base) == check(repo, wt, base_commit=start)
    assert check(repo, wt, base_commit=merge_base)["changed"] == []
    assert reasons(check(repo, wt, base_commit=moved)) == [("README.md", "not-a-target")]  # what the merge base avoids


def test_the_check_writes_nothing(repo, wt):
    edit(wt, "Other text.", "Other text, updated.")
    write(wt, "notes.txt", "x\n")
    before = (repo.git("-C", str(wt), "status", "--porcelain"), repo.git("status", "--porcelain"))
    check(repo, wt, report=REPORT)
    assert (repo.git("-C", str(wt), "status", "--porcelain"), repo.git("status", "--porcelain")) == before


# --- rejected -----------------------------------------------------------------------


def test_a_changed_file_that_is_not_a_target_is_rejected(repo, wt):
    (wt / "README.md").write_text("# demo, edited\n")
    result = check(repo, wt)
    assert result["outcome"] == "rejected"
    assert reasons(result) == [("README.md", "not-a-target")]


def test_a_changed_local_file_is_rejected(repo, wt):
    (wt / "CLAUDE.local.md").write_text("# Local, edited\n")
    assert reasons(check(repo, wt)) == [("CLAUDE.local.md", "not-a-target")]


def test_a_changed_ticket_file_is_rejected(repo, wt):
    (wt / "docs/tickets/PROJ-1/ticket.md").write_text("# PROJ-1, edited\n")
    assert reasons(check(repo, wt)) == [("docs/tickets/PROJ-1/ticket.md", "not-a-target")]


def test_a_new_claude_md_is_rejected_even_when_only_staged(repo, wt):
    write(wt, "apps/api/CLAUDE.md", "# Api\n")
    assert reasons(check(repo, wt)) == [("apps/api/CLAUDE.md", "not-a-target")]
    repo.git("-C", str(wt), "add", "apps/api/CLAUDE.md")
    assert reasons(check(repo, wt)) == [("apps/api/CLAUDE.md", "not-a-target")]


def test_text_changed_inside_keep_markers_is_rejected(repo, wt):
    edit(wt, "Keep this.", "Keep this, edited.")
    result = check(repo, wt)
    assert reasons(result) == [("CLAUDE.md", "keep-block-changed")]
    assert "line 16" in result["problems"][0]["detail"]
    assert "<!-- gated-dev: keep -->" in result["problems"][0]["detail"]


def test_a_changed_binding_section_is_rejected(repo, wt):
    edit(wt, "- Rule two.", "- Rule two, reworded.")
    result = check(repo, wt)
    assert reasons(result) == [("CLAUDE.md", "binding-section-changed")]
    assert "line 5" in result["problems"][0]["detail"]
    assert "## Rules (binding)" in result["problems"][0]["detail"]


def test_a_changed_subsection_of_a_binding_section_is_rejected(repo, wt):
    edit(wt, "Detail text.", "Detail text, reworded.")
    assert reasons(check(repo, wt)) == [("CLAUDE.md", "binding-section-changed")]


def test_a_deleted_binding_heading_is_rejected(repo, wt):
    edit(wt, "## Rules (binding)\n", "")
    assert reasons(check(repo, wt)) == [("CLAUDE.md", "binding-section-changed")]


def lines(count: int) -> str:
    return "".join(f"- added line {number}.\n" for number in range(1, count + 1))


@pytest.mark.parametrize(("added", "outcome"), [(40, "ok"), (41, "rejected")])
def test_the_default_budget_is_40_added_lines_per_file(repo, wt, added, outcome):
    assert ClaudeMdCheck.BUDGET == 40
    edit(wt, "Other text.\n", f"Other text.\n{lines(added)}")
    result = check(repo, wt)
    assert result["outcome"] == outcome
    if outcome == "rejected":
        assert reasons(result) == [("CLAUDE.md", "over-budget")]
        assert "budget 40" in result["problems"][0]["detail"]


@pytest.mark.parametrize(("added", "outcome"), [(5, "ok"), (6, "rejected")])
def test_a_smaller_budget(repo, wt, added, outcome):
    edit(wt, "Web notes.\n", f"Web notes.\n{lines(added)}", "apps/web/CLAUDE.md")
    result = check(repo, wt, budget=5)
    assert result["outcome"] == outcome
    if outcome == "rejected":
        assert reasons(result) == [("apps/web/CLAUDE.md", "over-budget")]


def test_the_budget_counts_net_added_lines(repo, wt):
    edit(wt, "Intro line.\n", "")
    edit(wt, "Other text.\n", f"Other text.\n{lines(41)}")
    assert check(repo, wt)["outcome"] == "ok"


def test_a_deleted_target_is_rejected(repo, wt):
    (wt / "apps/web/CLAUDE.md").unlink()
    result = check(repo, wt)
    assert result["changedTargets"] == ["apps/web/CLAUDE.md"]
    assert reasons(result) == [("apps/web/CLAUDE.md", "deleted-target")]


def test_a_report_missing_a_section_is_rejected(repo, wt):
    write(wt, REPORT, REPORT_TEXT.replace("## Notes for the retrospective\n", ""))
    result = check(repo, wt, report=REPORT)
    assert reasons(result) == [(REPORT, "report-sections")]
    assert result["report"] == {"path": REPORT, "missingSections": ["Notes for the retrospective"]}
    assert "Notes for the retrospective" in result["problems"][0]["detail"]
    assert result["prBody"] is None


def test_a_missing_report_is_rejected(repo, wt):
    result = check(repo, wt, report=REPORT)
    assert reasons(result) == [(REPORT, "report-missing")]
    assert result["report"] == {"path": REPORT, "missingSections": list(ClaudeMdReport.SECTIONS)}
    assert result["prBody"] is None


def test_every_problem_is_listed(repo, wt):
    edit(wt, "Keep this.", "Keep this, edited.")
    (wt / "README.md").write_text("# demo, edited\n")
    (wt / "apps/web/CLAUDE.md").unlink()
    result = check(repo, wt, report=REPORT)
    assert sorted(reasons(result)) == sorted(
        [("CLAUDE.md", "keep-block-changed"), ("README.md", "not-a-target"), ("apps/web/CLAUDE.md", "deleted-target"), (REPORT, "report-missing")]
    )


# --- the line limit --------------------------------------------------------------------

LONG = "apps/web/CLAUDE.md"


@pytest.fixture
def long_wt(repo) -> Path:
    """A worktree from a base commit on which `apps/web/CLAUDE.md` already has 230 lines."""
    (repo.root / LONG).write_text(lines(230))
    repo.git("commit", "-q", "-am", "docs: long web notes")
    repo.git("push", "-q", "origin", "main")
    path = repo.tmp.resolve() / "maint-claude-md-long"
    repo.git("worktree", "add", "-q", "-b", "maint/claude-md-long", str(path), "origin/main")
    return path


@pytest.mark.parametrize(("count", "outcome"), [(200, "ok"), (201, "rejected")])
def test_a_target_over_200_lines_is_rejected_within_the_budget(repo, wt, count, outcome):
    text = (wt / "CLAUDE.md").read_text()
    edit(wt, "Other text.\n", f"Other text.\n{lines(count - len(text.splitlines()))}")
    result = check(repo, wt, budget=200)
    assert result["outcome"] == outcome, result["problems"]
    expected = [{"file": "CLAUDE.md", "reason": "over-limit", "detail": "201 lines, limit 200"}]
    assert result["problems"] == (expected if outcome == "rejected" else [])


def test_the_budget_does_not_remove_the_line_limit(repo, wt):
    edit(wt, "Web notes.\n", f"Web notes.\n{lines(198)}", LONG)
    assert reasons(check(repo, wt, budget=1000)) == [(LONG, "over-limit")]
    assert reasons(check(repo, wt)) == [(LONG, "over-budget"), (LONG, "over-limit")]


def test_an_unchanged_target_over_the_limit_is_rejected(repo, long_wt):
    result = check(repo, long_wt)
    assert (result["outcome"], result["changed"], result["changedTargets"]) == ("rejected", [], [])
    assert result["problems"] == [{"file": LONG, "reason": "over-limit", "detail": "230 lines, limit 200"}]


def test_a_target_over_the_limit_that_grows_is_rejected_once(repo, long_wt):
    (long_wt / LONG).write_text(lines(235))
    result = check(repo, long_wt)
    assert result["changedTargets"] == [LONG]
    assert result["problems"] == [{"file": LONG, "reason": "over-limit", "detail": "235 lines, limit 200"}]


@pytest.mark.parametrize("count", [200, 150])
def test_a_target_trimmed_to_the_limit_is_accepted(repo, long_wt, count):
    (long_wt / LONG).write_text(lines(count))
    result = check(repo, long_wt)
    assert (result["outcome"], result["changedTargets"], result["problems"]) == ("ok", [LONG], [])


def test_a_restored_target_over_the_limit_leaves_only_over_limit_problems(repo, long_wt):
    (long_wt / LONG).write_text(lines(150))
    repo.git("-C", str(long_wt), "restore", "--source", repo.git("rev-parse", "origin/main"), "--staged", "--worktree", "--", LONG)
    write(long_wt, REPORT, REPORT_TEXT)
    result = check(repo, long_wt, report=REPORT)
    assert (result["outcome"], result["changedTargets"]) == ("rejected", [])
    assert reasons(result) == [(LONG, "over-limit")]


def test_a_deleted_target_over_the_limit_is_only_reported_as_deleted(repo, long_wt):
    (long_wt / LONG).unlink()
    assert reasons(check(repo, long_wt)) == [(LONG, "deleted-target")]


def test_a_listed_target_with_another_name_is_not_limited(repo, wt):
    write(wt, "AGENTS.md", lines(230))
    repo.git("-C", str(wt), "add", "AGENTS.md")
    repo.git("-C", str(wt), "commit", "-q", "-m", "docs: agents")
    commit = repo.git("-C", str(wt), "rev-parse", "HEAD")
    result = ClaudeMdCheck(worktree=wt, run=repo.run, base_commit=commit, targets=["AGENTS.md"], log_path=LOG).run()
    assert (result["outcome"], result["problems"]) == ("ok", [])


def test_an_over_limit_file_that_is_not_a_target_is_not_reported(repo, long_wt):
    commit = repo.git("rev-parse", "origin/main")
    result = ClaudeMdCheck(worktree=long_wt, run=repo.run, base_commit=commit, targets=["CLAUDE.md"], log_path=LOG).run()
    assert (result["outcome"], result["problems"]) == ("ok", [])
