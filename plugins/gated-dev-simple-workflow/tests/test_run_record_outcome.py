"""The outcome after a ticket's merge: TicketMerge, MergeOutcome and CiRuns on real repositories with a bare origin."""

import json
from datetime import UTC, datetime

import pytest

from gated_dev.run_record.ci_runs import CiRuns
from gated_dev.run_record.merge_outcome import MergeOutcome
from gated_dev.run_record.run_record_error import RunRecordError
from gated_dev.run_record.ticket_merge import TicketMerge
from gd_testkit.outcome_repo import OutcomeRepo

DIR = "docs/tickets"
APP = "src/app.py"
UTIL = "src/util.py"
OTHER = "src/other.py"


def at(day: int, hour: int = 9) -> datetime:
    return datetime(2026, 11, day, hour, 0, 0, tzinfo=UTC)


@pytest.fixture
def repo(tmp_path) -> OutcomeRepo:
    return OutcomeRepo(tmp_path)


def merged(repo: OutcomeRepo, *, key: str = "PROJ-1", trailer: bool = True) -> str:
    """Merges `key` on day 1 with `src/app.py` and `src/util.py`; returns the merge commit."""
    return repo.merge_ticket(key, {APP: "app\n", UTIL: "util\n"}, at=at(1), trailer=trailer)


def outcome(repo: OutcomeRepo, *, key: str = "PROJ-1", days: int = 14) -> MergeOutcome:
    ticket = TicketMerge(repo.base(), DIR, key)
    merge = ticket.find()
    return MergeOutcome(repo.base(), key, merge, ticket.files(merge["commit"]), days)


def gh(payload: object, calls: list | None = None):
    """A `gh_run` that prints `payload` (JSON unless it is a string) and records its calls."""

    def run(cmd: str, args: list[str], *, cwd: str | None = None) -> str:
        if calls is not None:
            calls.append((cmd, args, cwd))
        return payload if isinstance(payload, str) else json.dumps(payload)

    return run


# --- TicketMerge ----------------------------------------------------------------


def test_the_merge_is_found_by_its_ticket_merge_trailer(repo):
    merge = merged(repo)
    repo.commit({OTHER: "x\n"}, "chore: later", at=at(2))
    assert TicketMerge(repo.base(), DIR, "PROJ-1").find() == {"commit": merge, "committedAt": at(1)}


@pytest.mark.parametrize("style", ["pr-merge", "squash"])
def test_without_a_trailer_the_merge_is_the_first_parent_commit_that_adds_run_json(repo, style):
    if style == "pr-merge":
        merge = merged(repo, trailer=False)
    else:
        merge = repo.squash_ticket("PROJ-1", {APP: "app\n"}, at=at(1))
    repo.commit({OTHER: "x\n"}, "chore: later", at=at(2))
    repo.commit({repo.record("PROJ-1"): '{"version": 2}\n'}, "docs: change the record", at=at(3))  # a change, not an addition
    assert TicketMerge(repo.base(), DIR, "PROJ-1").find() == {"commit": merge, "committedAt": at(1)}


def test_the_newest_trailer_wins(repo):
    merged(repo)
    again = repo.merge_branch("PROJ-1/again", {OTHER: "x\n"}, message="feat: again", merge_message=["Merge again", "Ticket-Merge: PROJ-1"], at=at(4))
    assert TicketMerge(repo.base(), DIR, "PROJ-1").find()["commit"] == again


def test_a_trailer_of_another_key_does_not_match(repo):
    merged(repo, key="PROJ-12")
    with pytest.raises(RunRecordError, match=r"no merge of PROJ-1 on origin/main"):
        TicketMerge(repo.base(), DIR, "PROJ-1").find()
    squash = repo.squash_ticket("PROJ-1", {OTHER: "x\n"}, at=at(2))
    repo.merge_branch("PROJ-12/again", {UTIL: "later\n"}, message="feat: again", merge_message=["Merge again", "Ticket-Merge: PROJ-12"], at=at(3))
    assert TicketMerge(repo.base(), DIR, "PROJ-1").find()["commit"] == squash


def test_a_trailer_naming_several_keys_matches_each(repo):
    merge = repo.merge_branch("both", {APP: "a\n"}, message="feat: both", merge_message=["Merge both", "Ticket-Merge: PROJ-2, PROJ-1"], at=at(1))
    assert TicketMerge(repo.base(), DIR, "PROJ-1").find()["commit"] == merge
    assert TicketMerge(repo.base(), DIR, "PROJ-2").find()["commit"] == merge


def test_no_merge_raises_naming_the_key_and_the_base(repo):
    repo.commit({OTHER: "x\n"}, "chore: unrelated", at=at(1))
    with pytest.raises(RunRecordError, match=r"PROJ-1.*origin/main"):
        TicketMerge(repo.base(), DIR, "PROJ-1").find()


def test_the_files_are_the_diff_of_the_merge_against_its_first_parent(repo):
    repo.commit({OTHER: "before\n"}, "chore: before", at=at(1, 8))
    merge = merged(repo)
    assert TicketMerge(repo.base(), DIR, "PROJ-1").files(merge) == sorted([APP, UTIL, repo.record("PROJ-1")])
    squash = repo.squash_ticket("PROJ-2", {OTHER: "changed\n"}, at=at(2))
    assert TicketMerge(repo.base(), DIR, "PROJ-2").files(squash) == sorted([OTHER, repo.record("PROJ-2")])


# --- reverted -------------------------------------------------------------------


def test_a_revert_of_the_merge_inside_the_period_is_reverted(repo):
    merge = merged(repo)
    repo.revert(merge, at=at(4))
    assert outcome(repo).reverted() is True


def test_a_revert_after_the_period_is_not_counted(repo):
    merge = merged(repo)
    repo.revert(merge, at=at(16))
    assert outcome(repo).reverted() is False
    assert outcome(repo, days=20).reverted() is True


def test_a_revert_of_another_commit_is_not_a_revert_of_the_merge(repo):
    merged(repo)
    other = repo.commit({OTHER: "x\n"}, "feat: other", at=at(2))
    repo.revert(other, at=at(3), merge=False)
    assert outcome(repo).reverted() is False


# --- follow-up fixes ------------------------------------------------------------


def test_a_fix_commit_touching_a_merged_file_inside_the_period_counts(repo):
    merged(repo)
    repo.commit({APP: "fixed\n"}, "fix: handle the empty case", at=at(3))
    assert outcome(repo).follow_up_fixes() == 1


def test_a_commit_naming_the_key_and_touching_a_merged_file_counts(repo):
    merged(repo)
    repo.commit({UTIL: "more\n"}, "refactor: tidy up after PROJ-1", at=at(3))
    repo.commit({APP: "more\n"}, "Fix PROJ-1 edge case", at=at(4))
    assert outcome(repo).follow_up_fixes() == 2


def test_a_longer_key_does_not_name_the_ticket(repo):
    merged(repo)
    repo.commit({APP: "more\n"}, "refactor: tidy up after PROJ-12", at=at(3))
    repo.commit({APP: "more2\n"}, "chore: XPROJ-1 and PROJ-1a", at=at(4))
    assert outcome(repo).follow_up_fixes() == 0


def test_commits_that_do_not_count_as_follow_up_fixes(repo):
    merge = merged(repo)
    repo.revert(merge, at=at(2))  # the revert names PROJ-1 and touches the merged files
    repo.commit({OTHER: "x\n"}, "fix: only another file", at=at(2, 10))
    repo.commit({APP: "feature\n"}, "feat: unrelated work on a merged file", at=at(3))
    side_merge = repo.merge_branch(
        "side", {APP: "side\n"}, message="chore: side work", merge_message=["fix: a merge commit names PROJ-1"], at=at(4)
    )  # the merge commit itself is skipped; its side commit is neither a fix nor names the key
    repo.merge_branch(
        "early", {UTIL: "early\n"}, message="fix: written before the merge", merge_message=["Merge early"], at=at(5), branch_at=at(1, 7)
    )  # its fix commit was committed before the merge
    repo.commit({APP: "late\n"}, "fix: after the period", at=at(16))
    assert outcome(repo).follow_up_fixes() == 0
    assert side_merge not in [entry["commit"] for entry in outcome(repo).later()]


def test_a_fix_brought_in_by_a_later_merge_counts_by_its_own_commit(repo):
    merged(repo)
    repo.merge_branch("fix-branch", {APP: "fixed\n"}, message="fix: the app", merge_message=["Merge pull request #9"], at=at(5))
    assert outcome(repo).follow_up_fixes() == 1


def test_the_period_includes_its_last_moment(repo):
    merged(repo)
    repo.commit({APP: "edge\n"}, "fix: at the end", at=at(15))
    assert outcome(repo, days=14).follow_up_fixes() == 1
    assert outcome(repo, days=13).follow_up_fixes() == 0


# --- CI commits and result ------------------------------------------------------


def test_ci_commits_are_the_merge_and_the_first_parent_commits_of_the_period(repo):
    merge = merged(repo)
    inside = repo.commit({OTHER: "x\n"}, "chore: inside", at=at(3))
    later_merge = repo.merge_branch("side", {OTHER: "y\n"}, message="chore: side", merge_message=["Merge side"], at=at(5))
    side = repo.repo.git("rev-parse", f"{later_merge}^2")
    repo.commit({OTHER: "z\n"}, "chore: after", at=at(20))
    assert outcome(repo).ci_commits() == {merge, inside, later_merge}
    assert side not in outcome(repo).ci_commits()


def test_result_lists_the_three_fields_in_order(repo):
    merge = merged(repo)
    repo.revert(merge, at=at(2))
    repo.commit({APP: "fixed\n"}, "fix: one", at=at(3))
    result = outcome(repo).result(None)
    assert list(result) == ["reverted", "followUpFixes", "ciFailedAfterMerge"]
    assert result == {"reverted": True, "followUpFixes": 1, "ciFailedAfterMerge": None}
    assert outcome(repo).result(True)["ciFailedAfterMerge"] is True


# --- CiRuns ---------------------------------------------------------------------

A = "a" * 40
B = "b" * 40
C = "c" * 40


@pytest.mark.parametrize("conclusion", ["failure", "timed_out", "startup_failure"])
def test_a_failed_run_on_one_of_the_commits_is_a_failure(conclusion):
    runs = [{"headSha": A, "status": "completed", "conclusion": "success"}, {"headSha": B, "status": "completed", "conclusion": conclusion}]
    assert CiRuns(gh(runs), "/repo", "main").failed({A, B}) is True


def test_only_successful_runs_are_no_failure():
    runs = [{"headSha": A, "status": "completed", "conclusion": "success"}, {"headSha": C, "status": "completed", "conclusion": "failure"}]
    assert CiRuns(gh(runs), "/repo", "main").failed({A, B}) is False  # the failed run is on another commit


def test_no_runs_for_the_commits_is_unknown():
    runs = [{"headSha": C, "status": "completed", "conclusion": "failure"}]
    assert CiRuns(gh(runs), "/repo", "main").failed({A, B}) is None
    assert CiRuns(gh([]), "/repo", "main").failed({A}) is None
    assert CiRuns(gh([{"headSha": A, "status": "in_progress", "conclusion": ""}]), "/repo", "main").failed({A}) is None


def test_gh_is_asked_for_the_runs_of_the_branch_in_the_repository():
    calls: list = []
    CiRuns(gh([], calls), "/repo", "main").failed({A})
    assert calls == [("gh", ["run", "list", "--branch", "main", "--limit", "200", "--json", "headSha,status,conclusion"], "/repo")]


@pytest.mark.parametrize("error", [RuntimeError("gh run list failed: exit status 1"), OSError("no gh")])
def test_a_gh_failure_is_raised_to_the_caller(error):
    def run(cmd, args, *, cwd=None):
        raise error

    with pytest.raises(type(error)):
        CiRuns(run, "/repo", "main").failed({A})


@pytest.mark.parametrize("out", ["not json", '{"runs": []}', "[1, 2]"])
def test_output_that_is_not_a_list_of_runs_raises_value_error(out):
    with pytest.raises(ValueError):
        CiRuns(gh(out), "/repo", "main").failed({A})
