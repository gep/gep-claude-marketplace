"""The notes of a retrospective report that can be offered, and the notes already sent."""

import json
from pathlib import Path

import pytest

from gated_dev.feedback.feedback_error import FeedbackError
from gated_dev.feedback.feedback_notes import FeedbackNotes
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_cli import MaintCli
from gd_testkit.retro_repo import RetroRepo

RETRO_DIR = f"{RetroRepo.WORKFLOW_DIR}/retro"
ITEMS = (
    "- What happened: A plan step named a flag the tool does not have.\n"
    "- Numbers: 3 tickets of the window, plan stage.\n"
    "- Suggested change: The planner checks a flag against the tool help.\n"
    "- Why not guidance or config: The planner file says nothing about flags.\n"
)
ISSUES = "https://github.com/acme/web/issues"


def note(slug: str) -> str:
    return f"### {slug}\n\n{ITEMS}\nEvidence: PROJ-1, PROJ-2\n"


def log_text(*slugs: str, number: int = 1) -> str:
    entries = [{"slug": slug, "url": f"{ISSUES}/{number}", "at": "2026-12-01T09:00:00Z"} for slug in slugs]
    return json.dumps({"version": 1, "pluginFeedback": entries}) + "\n"


@pytest.fixture
def repo(tmp_path) -> RetroRepo:
    return RetroRepo(tmp_path)


def feedback(repo: RetroRepo, top: Path | None = None, base: str = "main") -> FeedbackNotes:
    branch = BaseBranch(repo.root, repo.maint.run, base)
    return FeedbackNotes(top or repo.root, branch, {"workflowDir": RetroRepo.WORKFLOW_DIR}, repo.maint.run)


def report(repo: RetroRepo, number: int, notes: str) -> str:
    return repo.report_text(notes).replace(f"# Retrospective {repo.n}", f"# Retrospective {number}")


def branch_with_log(repo: RetroRepo, branch: str, text: str | None) -> None:
    """A branch from `origin/main` with one commit that holds `text` as the log (None: a commit without a log)."""
    path = repo.tmp / branch.replace("/", "-")
    repo.maint.git("worktree", "add", "-q", "-b", branch, str(path), "origin/main")
    file = path / (RetroRepo.LOG if text is not None else "other.txt")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text if text is not None else "x\n", encoding="utf-8")
    repo.maint.git("-C", str(path), "add", "-A")
    repo.maint.git("-C", str(path), "commit", "-q", "-m", "docs(retro): record")
    repo.maint.git("worktree", "remove", "--force", str(path))


# --- the notes of one report --------------------------------------------------


def test_of_report_reads_the_notes_of_a_report_in_the_checkout(repo):
    repo.start()
    repo.write(repo.report, repo.report_text(f"{note('plan/known-flag')}\n### dev/half\n"))
    found = feedback(repo, repo.worktree).of_report(repo.report)
    assert [item.slug for item in found] == ["plan/known-flag", "dev/half"]
    assert found[0].values() is not None
    assert found[1].values() is None


@pytest.mark.parametrize("text", ["## Notes for the plugin\n\nNone\n", "# Retrospective 1\n\n## Scaffolding\n\nNone\n", ""])
def test_of_report_without_notes(repo, text):
    repo.start()
    repo.write(repo.report, text)
    assert feedback(repo, repo.worktree).of_report(repo.report) == []


@pytest.mark.parametrize("path", ["/abs/retro-1.md", "../retro-1.md", f"{RETRO_DIR}/../../retro-1.md", "docs\\..\\retro-1.md"])
def test_of_report_refuses_a_path_that_leaves_the_checkout(repo, path):
    (repo.tmp / "retro-1.md").write_text(repo.report_text(note("plan/known-flag")))
    with pytest.raises(FeedbackError, match="relative path"):
        feedback(repo).of_report(path)


@pytest.mark.parametrize("path", [f"{RETRO_DIR}/retro-9.md", "", "."])
def test_of_report_of_a_missing_file_raises(repo, path):
    with pytest.raises(FeedbackError, match="cannot read"):
        feedback(repo).of_report(path)


def test_of_report_of_a_file_that_is_not_utf_8_raises(repo):
    repo.start()
    repo.write(repo.report, "").write_bytes(b"## Notes for the plugin\n\n\xff\n")
    with pytest.raises(FeedbackError, match="cannot read"):
        feedback(repo, repo.worktree).of_report(repo.report)


# --- the committed reports ----------------------------------------------------


def test_committed_reads_the_reports_of_the_base_highest_number_first(repo):
    repo.commit_base(
        {
            f"{RETRO_DIR}/retro-1.md": report(repo, 1, "None"),
            f"{RETRO_DIR}/retro-2.md": report(repo, 2, f"{note('plan/known-flag')}\n{note('dev/test-first')}"),
            f"{RETRO_DIR}/retro-3.md": "# Retrospective 3\n\n## Scaffolding\n\nNone\n",
            f"{RETRO_DIR}/retro-10.md": report(repo, 10, note("review/late")),
            f"{RETRO_DIR}/retro-10.md.orig": report(repo, 10, note("spec/other-file")),
            f"{RETRO_DIR}/old/retro-4.md": report(repo, 4, note("spec/nested")),
        }
    )
    found = feedback(repo).committed()
    assert [(path, item.slug) for path, item in found] == [
        (f"{RETRO_DIR}/retro-10.md", "review/late"),
        (f"{RETRO_DIR}/retro-2.md", "plan/known-flag"),
        (f"{RETRO_DIR}/retro-2.md", "dev/test-first"),
    ]


def test_committed_keeps_only_the_newest_note_of_a_slug(repo):
    newest = note("plan/known-flag").replace("3 tickets", "5 tickets")
    repo.commit_base(
        {
            f"{RETRO_DIR}/retro-1.md": report(repo, 1, note("plan/known-flag")),
            f"{RETRO_DIR}/retro-2.md": report(repo, 2, newest),
        }
    )
    [(path, item)] = feedback(repo).committed()
    assert path == f"{RETRO_DIR}/retro-2.md"
    assert item.values()["Numbers"].startswith("5 tickets")


def test_committed_reads_the_base_and_not_the_checkout(repo):
    repo.commit_base({f"{RETRO_DIR}/retro-1.md": report(repo, 1, note("plan/known-flag"))})
    repo.start()
    repo.write(repo.report, repo.report_text(note("dev/not-committed")))
    (repo.root / RETRO_DIR / "retro-1.md").write_text(report(repo, 1, note("spec/edited")))
    assert [item.slug for _, item in feedback(repo, repo.worktree).committed()] == ["plan/known-flag"]


def test_committed_without_reports_is_empty(repo):
    assert feedback(repo).committed() == []


def test_committed_without_the_base_branch_raises(repo):
    with pytest.raises(FeedbackError, match="git fetch origin trunk"):
        feedback(repo, base="trunk").committed()


# --- the notes already sent ---------------------------------------------------


def test_sent_is_empty_without_a_log(repo):
    assert feedback(repo).sent() == {}


def test_sent_reads_the_log_of_the_checkout_and_of_the_base(repo):
    repo.commit_base({RetroRepo.LOG: log_text("plan/known-flag", number=1)})
    repo.start()
    repo.write(RetroRepo.LOG, log_text("dev/test-first", number=2))
    assert feedback(repo, repo.worktree).sent() == {"plan/known-flag": f"{ISSUES}/1", "dev/test-first": f"{ISSUES}/2"}


@pytest.mark.parametrize("branch", ["maint/retro-4", "maint/feedback-2026-12-25", "maint/feedback-2026-12-25-2"])
def test_a_slug_recorded_only_on_an_unmerged_maintenance_branch_counts_as_sent(repo, branch):
    branch_with_log(repo, branch, log_text("plan/known-flag", number=4))
    assert feedback(repo).sent() == {"plan/known-flag": f"{ISSUES}/4"}


def test_a_maintenance_branch_of_origin_counts_without_a_local_one(repo):
    branch_with_log(repo, "maint/feedback-2026-12-25", log_text("plan/known-flag"))
    repo.maint.git("push", "-q", "origin", "maint/feedback-2026-12-25")
    repo.maint.git("branch", "-q", "-D", "maint/feedback-2026-12-25")
    assert feedback(repo).sent() == {"plan/known-flag": f"{ISSUES}/1"}


@pytest.mark.parametrize("branch", ["maint/claude-md-2026-12-25", "maint/retrospective", "feature/retro-4"])
def test_other_branches_are_not_read(repo, branch):
    branch_with_log(repo, branch, log_text("plan/known-flag"))
    assert feedback(repo).sent() == {}


@pytest.mark.parametrize("text", [None, "{not json", '{"version": 1, "pluginFeedback": [{}]}'])
def test_a_branch_without_a_readable_log_is_skipped(repo, text):
    branch_with_log(repo, "maint/retro-4", text)
    branch_with_log(repo, "maint/retro-5", log_text("plan/known-flag"))
    assert feedback(repo).sent() == {"plan/known-flag": f"{ISSUES}/1"}


def test_an_invalid_log_in_the_checkout_raises(repo):
    repo.start()
    repo.write(RetroRepo.LOG, "{not json")
    with pytest.raises(FeedbackError, match="log.json: not valid JSON"):
        feedback(repo, repo.worktree).sent()


def test_an_invalid_log_on_the_base_raises(repo):
    repo.commit_base({RetroRepo.LOG: "[]\n"})
    repo.start()
    repo.delete(RetroRepo.LOG)
    with pytest.raises(FeedbackError, match="origin/main:.*must be a JSON object"):
        feedback(repo, repo.worktree).sent()


def test_sent_without_the_base_branch_raises(repo):
    with pytest.raises(FeedbackError, match="git fetch origin trunk"):
        feedback(repo, base="trunk").sent()


# --- maint.py record keeps the records ----------------------------------------


def test_a_later_record_keeps_the_sent_notes(repo):
    repo.commit_base({RetroRepo.LOG: log_text("plan/known-flag")})
    top = repo.start()
    errors: list[str] = []
    argv = ["record", "--kind", "retro", "--report", repo.report, "--tickets", "PROJ-1", "--cwd", str(top)]
    assert MaintCli.main(argv, env=repo.maint.env(), run=repo.maint.run, out=lambda _: None, err=errors.append) == 0, errors
    log = json.loads((top / RetroRepo.LOG).read_text(encoding="utf-8"))
    assert [entry["slug"] for entry in log["pluginFeedback"]] == ["plan/known-flag"]
    assert len(log["retro"]) == 1
