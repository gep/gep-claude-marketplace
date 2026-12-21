"""BaseBranch and TicketCorpus on a real repository with a bare origin."""

import json
from datetime import UTC, datetime

import pytest

from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.ticket_corpus import TicketCorpus
from gd_testkit.maint_repo import MaintRepo

DIR = "docs/tickets"
ALL = ("ticket.md", "spec.md", "design.md", "plan.md", "decisions.md", "dev-report.md", "review.md", "pr-feedback-1.md", "run.json")


def at(day: int, hour: int = 9) -> datetime:
    return datetime(2026, 11, day, hour, 0, 0, tzinfo=UTC)


def paths(key: str, *names: str) -> list[str]:
    return sorted(f"{DIR}/{key}/{name}" for name in names)


@pytest.fixture
def repo(tmp_path) -> MaintRepo:
    repo = MaintRepo(tmp_path)
    repo.commits = {
        "PROJ-1": repo.add_ticket("PROJ-1", ("ticket.md", "spec.md", "plan.md", "run.json", "notes.txt"), at=at(1)),
        "PROJ-2": repo.add_ticket("PROJ-2", ("ticket.md", "review.md", "pr-feedback-1.md", "pr-feedback-2.md", "run.json"), at=at(5)),
        "PROJ-3": repo.add_ticket("PROJ-3", ("run.json",), at=at(9)),
    }
    repo.add_ticket("PROJ-9", ("ticket.md", "plan.md"), at=at(10))  # no run.json: not completed
    return repo


def corpus(repo: MaintRepo) -> TicketCorpus:
    return TicketCorpus(BaseBranch(repo.root, repo.run, "main"), DIR)


def test_every_completed_ticket_is_listed_oldest_first_with_its_files(repo):
    found = corpus(repo).tickets()
    assert [t["key"] for t in found] == ["PROJ-1", "PROJ-2", "PROJ-3"]
    assert [t["commit"] for t in found] == [repo.commits[key] for key in ("PROJ-1", "PROJ-2", "PROJ-3")]
    assert [t["committedAt"] for t in found] == ["2026-11-01T09:00:00Z", "2026-11-05T09:00:00Z", "2026-11-09T09:00:00Z"]
    assert found[0]["files"] == paths("PROJ-1", "plan.md", "run.json", "spec.md", "ticket.md")  # notes.txt is not listed
    assert found[1]["files"] == paths("PROJ-2", "pr-feedback-1.md", "pr-feedback-2.md", "review.md", "run.json", "ticket.md")
    assert found[2]["files"] == paths("PROJ-3", "run.json")


def test_a_ticket_directory_without_run_json_is_never_listed(repo):
    assert "PROJ-9" not in [t["key"] for t in corpus(repo).tickets()]


def test_every_known_file_name_is_listed(tmp_path):
    repo = MaintRepo(tmp_path)
    repo.add_ticket("PROJ-1", (*ALL, "other.md", "pr-feedback.md", "pr-feedback-1.txt"), at=at(1))
    assert corpus(repo).tickets()[0]["files"] == paths("PROJ-1", *ALL)


def test_the_window_starts_after_from_commit(repo):
    found = corpus(repo).tickets(from_commit=repo.commits["PROJ-1"])
    assert [t["key"] for t in found] == ["PROJ-2", "PROJ-3"]
    assert corpus(repo).tickets(from_commit=repo.commits["PROJ-3"]) == []


def test_a_short_from_commit_works(repo):
    found = corpus(repo).tickets(from_commit=repo.commits["PROJ-2"][:8])
    assert [t["key"] for t in found] == ["PROJ-3"]


def test_to_caps_the_range(repo):
    found = corpus(repo).tickets(to=repo.commits["PROJ-2"])
    assert [t["key"] for t in found] == ["PROJ-1", "PROJ-2"]
    found = corpus(repo).tickets(from_commit=repo.commits["PROJ-1"], to=repo.commits["PROJ-2"])
    assert [t["key"] for t in found] == ["PROJ-2"]
    assert corpus(repo).tickets(from_commit=repo.commits["PROJ-2"], to=repo.commits["PROJ-2"]) == []


def test_files_are_those_of_the_end_of_the_range(repo):
    repo.change_file("PROJ-1", "review.md", "# late review\n", at=at(11))
    assert "docs/tickets/PROJ-1/review.md" in corpus(repo).tickets()[0]["files"]
    early = corpus(repo).tickets(to=repo.commits["PROJ-3"])[0]
    assert "docs/tickets/PROJ-1/review.md" not in early["files"]


def test_a_later_change_to_run_json_does_not_list_the_ticket_twice_or_move_it(repo):
    before = corpus(repo).tickets()
    repo.change_file("PROJ-1", "run.json", '{"version": 1, "changed": true}\n', at=at(12))
    after = corpus(repo).tickets()
    assert after == before
    assert [t["key"] for t in after].count("PROJ-1") == 1
    # a window that starts after the first commit does not recount PROJ-1 either
    assert "PROJ-1" not in [t["key"] for t in corpus(repo).tickets(from_commit=repo.commits["PROJ-1"])]


def test_a_window_with_version_1_and_version_2_run_records_lists_both(repo):
    version_2 = {"version": 2, "ticket": "PROJ-3", "stages": [], "guidance": {"commit": None, "files": [], "applied": {}}}
    repo.change_file("PROJ-3", "run.json", json.dumps(version_2) + "\n", at=at(12))
    base = BaseBranch(repo.root, repo.run, "main")
    versions = {key: json.loads(base.show(f"{DIR}/{key}/run.json"))["version"] for key in ("PROJ-1", "PROJ-3")}
    assert versions == {"PROJ-1": 1, "PROJ-3": 2}
    found = corpus(repo).tickets()
    assert [t["key"] for t in found] == ["PROJ-1", "PROJ-2", "PROJ-3"]
    assert all(f"{DIR}/{t['key']}/run.json" in t["files"] for t in found)


def test_a_run_json_added_again_counts_at_its_newest_addition(repo):
    repo.git("rm", "-q", f"{DIR}/PROJ-1/run.json")
    repo.git("commit", "-q", "-m", "docs: drop run.json", at=at(13))
    readded = repo.add_ticket("PROJ-1", ("run.json",), at=at(14))
    found = {t["key"]: t for t in corpus(repo).tickets()}
    assert found["PROJ-1"]["commit"] == readded
    assert [t["key"] for t in corpus(repo).tickets()][-1] == "PROJ-1"


def test_since_keeps_additions_at_or_after_that_time(repo):
    assert [t["key"] for t in corpus(repo).tickets(since=at(5))] == ["PROJ-2", "PROJ-3"]
    assert [t["key"] for t in corpus(repo).tickets(since=at(5, 10))] == ["PROJ-3"]
    assert [t["key"] for t in corpus(repo).tickets(since=at(1))] == ["PROJ-1", "PROJ-2", "PROJ-3"]
    assert corpus(repo).tickets(since=at(20)) == []
    assert [t["key"] for t in corpus(repo).tickets(since=datetime(2026, 11, 9, 9, 0, 0))] == ["PROJ-3"]  # naive means UTC


def test_since_and_from_commit_combine(repo):
    found = corpus(repo).tickets(from_commit=repo.commits["PROJ-1"], since=at(8))
    assert [t["key"] for t in found] == ["PROJ-3"]


def test_the_result_is_the_same_on_another_branch_without_the_ticket_files(repo):
    expected = corpus(repo).tickets()
    first = repo.git("rev-list", "--max-parents=0", "HEAD")
    repo.git("checkout", "-q", "-b", "other", first)
    assert not (repo.root / DIR).exists()
    assert corpus(repo).tickets() == expected


def test_the_result_is_the_same_when_the_local_main_lags_behind_origin(repo):
    expected = corpus(repo).tickets()
    first = repo.git("rev-list", "--max-parents=0", "HEAD")
    repo.git("checkout", "-q", "-b", "other", first)
    repo.git("branch", "-f", "main", first)
    assert repo.git("rev-parse", "main") == first
    assert corpus(repo).tickets() == expected


def test_uncommitted_files_do_not_count(repo):
    stray = repo.root / DIR / "PROJ-7"
    stray.mkdir()
    (stray / "run.json").write_text("{}")
    assert "PROJ-7" not in [t["key"] for t in corpus(repo).tickets()]


def test_a_tickets_dir_with_a_trailing_slash_or_nested_path_works(tmp_path):
    repo = MaintRepo(tmp_path)
    repo.add_ticket("PROJ-1", ("run.json",), at=at(1))
    assert [t["key"] for t in TicketCorpus(BaseBranch(repo.root, repo.run, "main"), f"{DIR}/").tickets()] == ["PROJ-1"]
    assert TicketCorpus(BaseBranch(repo.root, repo.run, "main"), "docs").tickets() == []  # run.json is two levels below `docs`


def test_files_deeper_than_the_ticket_directory_are_ignored(tmp_path):
    repo = MaintRepo(tmp_path)
    repo.add_ticket("PROJ-1", ("run.json",), at=at(1))
    nested = repo.root / DIR / "PROJ-1" / "sub"
    nested.mkdir()
    (nested / "run.json").write_text("{}")
    (nested / "spec.md").write_text("x")
    repo.git("add", "--", f"{DIR}/PROJ-1/sub")
    repo.git("commit", "-q", "-m", "docs: nested", at=at(2))
    repo.git("push", "-q", "origin", "main")
    found = corpus(repo).tickets()
    assert [t["key"] for t in found] == ["PROJ-1"]
    assert found[0]["files"] == paths("PROJ-1", "run.json")


def test_an_unknown_from_commit_raises(repo):
    for bad in ("0" * 40, "nothex", "-x", ""):
        with pytest.raises(MaintError, match="unknown commit"):
            corpus(repo).tickets(from_commit=bad)


def test_a_from_commit_that_is_not_an_ancestor_of_to_raises(repo):
    with pytest.raises(MaintError, match="not an ancestor"):
        corpus(repo).tickets(from_commit=repo.commits["PROJ-3"], to=repo.commits["PROJ-1"])
    side = repo.git("commit-tree", "-p", repo.commits["PROJ-1"], "-m", "side", "HEAD^{tree}")  # a commit outside origin/main
    with pytest.raises(MaintError, match="not an ancestor"):
        corpus(repo).tickets(from_commit=side)


def test_an_unknown_to_raises(repo):
    with pytest.raises(MaintError, match="unknown commit"):
        corpus(repo).tickets(to="0" * 40)
    with pytest.raises(MaintError, match="unknown commit"):
        corpus(repo).tickets(to="main")


def test_a_missing_origin_branch_raises_and_names_the_fetch(tmp_path):
    repo = MaintRepo(tmp_path)
    missing = BaseBranch(repo.root, repo.run, "release")
    for call in (missing.head, lambda: missing.show("README.md"), lambda: TicketCorpus(missing, DIR).tickets()):
        with pytest.raises(MaintError, match=r"origin/release not found; run: git fetch origin release"):
            call()


def test_show_returns_the_text_at_origin_and_none_for_a_missing_path(repo):
    base = BaseBranch(repo.root, repo.run, "main")
    assert base.show(f"{DIR}/PROJ-1/ticket.md") == "# ticket.md of PROJ-1\n"
    assert base.show(f"{DIR}/PROJ-1/missing.md") is None
    assert base.show("nope/at/all.md") is None


def test_show_reads_the_pushed_text_not_the_working_tree(repo):
    base = BaseBranch(repo.root, repo.run, "main")
    (repo.root / DIR / "PROJ-1" / "ticket.md").write_text("edited locally\n")
    assert base.show(f"{DIR}/PROJ-1/ticket.md") == "# ticket.md of PROJ-1\n"
    repo.add_ticket("PROJ-5", ("run.json",), push=False)  # committed, not pushed
    assert base.show(f"{DIR}/PROJ-5/run.json") is None


def test_head_ref_and_commit_checks(repo):
    base = BaseBranch(repo.root, repo.run, "main")
    assert base.ref == "origin/main"
    assert base.head() == repo.head()
    assert base.resolve(None) == base.resolve("origin/main") == repo.head()
    assert base.commit_exists(repo.commits["PROJ-1"])
    assert not base.commit_exists("0" * 40)
    assert not base.commit_exists("--all")
    assert base.is_ancestor(repo.commits["PROJ-1"], repo.commits["PROJ-3"])
    assert not base.is_ancestor(repo.commits["PROJ-3"], repo.commits["PROJ-1"])
    assert base.is_ancestor(repo.commits["PROJ-1"], repo.commits["PROJ-1"])


def test_a_base_branch_name_with_a_slash_works(tmp_path):
    repo = MaintRepo(tmp_path)
    repo.git("checkout", "-q", "-b", "WF-2/demo-base")
    sha = repo.add_ticket("PROJ-1", ("run.json",), at=at(1), push=False)
    repo.git("push", "-q", "origin", "WF-2/demo-base")
    assert [t["key"] for t in TicketCorpus(BaseBranch(repo.root, repo.run, "WF-2/demo-base"), DIR).tickets()] == ["PROJ-1"]
    assert BaseBranch(repo.root, repo.run, "WF-2/demo-base").head() == sha


def test_branch_exists_checks_local_and_origin_branches_by_exact_name(tmp_path):
    repo = MaintRepo(tmp_path)
    base = BaseBranch(repo.root, repo.run, "main")
    assert base.branch_exists("main")
    assert not base.branch_exists("maint/retro-1")
    repo.git("branch", "maint/retro-1")
    assert base.branch_exists("maint/retro-1")
    assert not base.branch_exists("maint/retro")
    assert not base.branch_exists("maint/retro-10")
    repo.git("push", "-q", "origin", "main:refs/heads/maint/claude-md-2026-11-22")
    repo.git("fetch", "-q", "origin")
    assert base.branch_exists("maint/claude-md-2026-11-22")
