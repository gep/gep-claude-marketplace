"""The outcome after a ticket's merge: TicketMerge, MergeOutcome and CiRuns on real repositories with a bare origin."""

import json
import os
import subprocess
from datetime import UTC, datetime

import pytest

from gated_dev.run_record.ci_runs import CiRuns
from gated_dev.run_record.merge_outcome import MergeOutcome
from gated_dev.run_record.run_record_cli import RunRecordCli
from gated_dev.run_record.run_record_error import RunRecordError
from gated_dev.run_record.ticket_merge import TicketMerge
from gd_testkit import GD
from gd_testkit.entrypoints import Entrypoints
from gd_testkit.fake_bin import FakeBin
from gd_testkit.git_repo import GitRepo
from gd_testkit.isolated_env import IsolatedEnv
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


# --- The outcome command --------------------------------------------------------

RUNS = [{"headSha": A, "status": "completed", "conclusion": "success"}]
OUTCOME_FIELDS = ["reverted", "followUpFixes", "ciFailedAfterMerge"]


def outcome_cli(repo: OutcomeRepo, *argv: str, gh_run=None) -> tuple[int, list[str], list[str]]:
    out: list[str] = []
    err: list[str] = []
    code = RunRecordCli.main(["outcome", *argv, "--cwd", str(repo.root)], run=repo.run, gh_run=gh_run or gh([]), out=out.append, err=err.append)
    return code, out, err


def failing_gh(cmd: str, args: list[str], *, cwd: str | None = None) -> str:
    raise RuntimeError(f"{cmd} {' '.join(args)} failed: exit status 1")


def test_outcome_prints_exactly_the_three_fields_on_one_line(repo):
    merged(repo)
    code, out, err = outcome_cli(repo, "--key", "PROJ-1")
    assert (code, err) == (0, [])
    assert len(out) == 1
    assert list(json.loads(out[0])) == OUTCOME_FIELDS
    assert json.loads(out[0]) == {"reverted": False, "followUpFixes": 0, "ciFailedAfterMerge": None}


def test_outcome_reports_a_revert_and_a_follow_up_fix(repo):
    merge = merged(repo)
    repo.revert(merge, at=at(2))
    repo.commit({APP: "fixed\n"}, "fix: one", at=at(3))
    code, out, _ = outcome_cli(repo, "--key", "PROJ-1")
    assert code == 0
    result = json.loads(out[0])
    assert result["reverted"] is True
    assert result["followUpFixes"] >= 1


def test_outcome_asks_gh_for_the_ci_runs_of_the_period(repo):
    merge = merged(repo)
    calls: list = []
    runs = [{"headSha": merge, "status": "completed", "conclusion": "failure"}]
    code, out, err = outcome_cli(repo, "--key", "PROJ-1", gh_run=gh(runs, calls))
    assert (code, err) == (0, [])
    assert json.loads(out[0])["ciFailedAfterMerge"] is True
    assert calls[0][2] == str(repo.root)
    code, out, _ = outcome_cli(repo, "--key", "PROJ-1", gh_run=gh([{"headSha": merge, "status": "completed", "conclusion": "success"}]))
    assert json.loads(out[0])["ciFailedAfterMerge"] is False


def test_days_overrides_the_config_and_the_config_overrides_the_default(repo):
    merged(repo)
    repo.commit({APP: "x\n"}, "fix: later", at=at(5))
    assert json.loads(outcome_cli(repo, "--key", "PROJ-1")[1][0])["followUpFixes"] == 1  # the default period is 14 days
    assert json.loads(outcome_cli(repo, "--key", "PROJ-1", "--days", "3")[1][0])["followUpFixes"] == 0
    config = repo.root / ".claude" / "gated-dev-simple-workflow" / "config.json"
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"retro": {"outcomeDays": 3}}))
    assert json.loads(outcome_cli(repo, "--key", "PROJ-1")[1][0])["followUpFixes"] == 0
    assert json.loads(outcome_cli(repo, "--key", "PROJ-1", "--days", "10")[1][0])["followUpFixes"] == 1


@pytest.mark.parametrize("error", [RuntimeError("gh run list failed: not logged in\nrun gh auth login"), OSError("no gh")])
def test_a_gh_failure_gives_null_and_exactly_one_warning(repo, error):
    merged(repo)

    def run(cmd, args, *, cwd=None):
        raise error

    code, out, err = outcome_cli(repo, "--key", "PROJ-1", gh_run=run)
    assert code == 0
    assert json.loads(out[0])["ciFailedAfterMerge"] is None
    assert len(err) == 1
    assert err[0].startswith("warning: ciFailedAfterMerge unknown: ")
    assert "\n" not in err[0]


def test_output_of_gh_that_is_not_json_gives_null_and_one_warning(repo):
    merged(repo)
    code, out, err = outcome_cli(repo, "--key", "PROJ-1", gh_run=gh("not json"))
    assert (code, json.loads(out[0])["ciFailedAfterMerge"], len(err)) == (0, None, 1)
    assert err[0].startswith("warning:")


@pytest.mark.parametrize(
    "argv",
    [
        ["outcome"],
        ["outcome", "--key"],
        ["outcome", "--key", "PROJ-1", "--days", "0"],
        ["outcome", "--key", "PROJ-1", "--days", "x"],
        ["outcome", "--key", "PROJ-1", "--days", "-2"],
        ["outcome", "--key", "PROJ-1", "--days", "1.5"],
        ["outcome", "--key", "PROJ-1", "--state", "state.json"],
        ["write", "--state", "state.json", "--key", "PROJ-1"],
        ["write", "--state", "state.json", "--days", "3"],
        ["outcome", "--key", "PROJ-1", "--other"],
        ["outcome", "--key", "PROJ-1", "extra"],
    ],
)
def test_outcome_usage_errors_exit_2(argv):
    out: list[str] = []
    err: list[str] = []
    assert RunRecordCli.main(argv, out=out.append, err=err.append) == 2
    assert json.loads(out[0])["outcome"] == "usage"
    assert err and err[0].startswith("Usage: run_record.py ")


def test_a_key_without_a_merge_is_an_error_line(repo):
    merged(repo)
    code, out, _ = outcome_cli(repo, "--key", "PROJ-2")
    assert code == 2
    document = json.loads(out[0])
    assert document["outcome"] == "error"
    assert "PROJ-2" in document["message"]
    assert "origin/main" in document["message"]


def test_a_key_that_is_not_a_ticket_key_is_an_error_line(repo):
    code, out, _ = outcome_cli(repo, "--key", "not a key")
    assert (code, json.loads(out[0])["outcome"]) == (2, "error")


def test_the_outcome_of_the_run_sh_entry_has_a_null_ci_and_one_warning_without_a_working_gh(repo, tmp_path):
    merged(repo)
    fake = FakeBin(tmp_path / "fake")
    fake.add("gh", stderr="gh: not logged in\n", status=1)
    env = IsolatedEnv.clean(Entrypoints.env(), GitRepo.git_env(repo.repo.tmp), {"PATH": f"{fake.path}{os.pathsep}{os.environ['PATH']}"})
    command = ["bash", str(GD / "scripts" / "run.sh"), str(GD / "scripts" / "run_record.py"), "outcome", "--key", "PROJ-1", "--cwd", str(repo.root)]
    proc = subprocess.run(command, capture_output=True, text=True, env=env, cwd=repo.root, check=False)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == {"reverted": False, "followUpFixes": 0, "ciFailedAfterMerge": None}
    warnings = [line for line in proc.stderr.splitlines() if line]
    assert len(warnings) == 1
    assert warnings[0].startswith("warning:")
    assert [call["argv"][:2] for call in fake.calls("gh")] == [["run", "list"]]
