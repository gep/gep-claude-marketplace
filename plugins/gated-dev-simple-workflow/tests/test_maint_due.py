"""DueCheck: the due rules of the kinds, the blocking rules and the windows."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.due_check import DueCheck
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.maint.maint_log import MaintLog
from gated_dev.maint.maint_state import MaintState
from gated_dev.maint.ticket_corpus import TicketCorpus
from gd_testkit.flow_clock import FlowClock
from gd_testkit.maint_repo import MaintRepo

DIR = "docs/tickets"
DEMO = {
    "configKey": "demo",
    "logKey": "demo",
    "modelKey": "demo",
    "command": "/demo",
    "id": "number",
    "defaults": {"enabled": True, "every": 2},
}


def day(number: int) -> datetime:
    return datetime(2026, 11, number, 9, 0, 0, tzinfo=UTC)


class Setup:
    """A repository, a clock, a state and the fakes of one DueCheck."""

    def __init__(self, tmp_path, *, config=None, kinds=None):
        self.repo = MaintRepo(tmp_path)
        self.clock = FlowClock()
        self.git_calls: list[list[str]] = []
        self.asked: list[str] = []
        self.pr_states: dict[str, str | None] = {}
        self.warnings: list[str] = []
        self.config = {
            "workflowDir": "docs/workflow",
            "retro": {"enabled": True, "every": 10, "autoApply": True},
            "claudeMd": {"enabled": True, "everyDays": 7},
            **(config or {}),
        }
        self.kinds = kinds or MaintKinds()
        self.state = MaintState(directory=tmp_path / "state", now=self.clock.now, is_alive=lambda pid: False)
        self.log_data: dict = {"version": 1}
        self.commits: list[str] = []

    def run(self, file, argv):
        self.git_calls.append(argv)
        return self.repo.run(file, argv)

    def pr_state(self, url):
        self.asked.append(url)
        return self.pr_states.get(url)

    def tickets(self, count: int, start: int = 1) -> None:
        for number in range(start, start + count):
            self.commits.append(self.repo.add_ticket(f"PROJ-{number}", at=day(1) + timedelta(hours=number)))

    def due(self) -> DueCheck:
        base = BaseBranch(self.repo.root, self.run, "main")
        return DueCheck(
            kinds=self.kinds,
            config=self.config,
            log=MaintLog(json.dumps(self.log_data), source="log", kinds=self.kinds),
            state=self.state,
            corpus=TicketCorpus(base, DIR),
            now=self.clock.now,
            pr_state=self.pr_state,
            err=self.warnings.append,
        )

    def retro_entry(self, commit: str, n: int = 1) -> None:
        entry = {"n": n, "at": "2026-11-20T09:00:00Z", "baseCommit": commit, "tickets": ["PROJ-1"], "report": "retro/retro-1.md"}
        self.log_data.setdefault("retro", []).append(entry)

    def claude_md_entry(self, at: datetime) -> None:
        entry = {"at": at.isoformat(), "baseCommit": self.repo.head(), "changed": ["CLAUDE.md"], "report": "claude-md/r.md"}
        self.log_data.setdefault("claudeMd", []).append(entry)

    def bootstrap_entry(self, at: str = "2026-11-20T09:00:00Z", report: str = "docs/workflow/bootstrap/report.md") -> None:
        self.log_data.setdefault("bootstrap", []).append({"at": at, "baseCommit": "abc1234", "report": report})

    def publish(self, path: str, *, push: bool = True) -> None:
        """Commits one file at `path` on `main` and, unless told not to, pushes it."""
        target = self.repo.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# Guidance\n")
        self.repo.git("add", "--", path)
        self.repo.git("commit", "-q", "-m", f"docs: add {path}")
        if push:
            self.repo.git("push", "-q", "origin", "main")

    def launch(self, kind: str) -> None:
        self.state.record_launch(kind, branch=f"maint/{kind}-1", worktree="/wt", base_commit="abc1234")


@pytest.fixture
def setup(tmp_path) -> Setup:
    return Setup(tmp_path)


# --- retro --------------------------------------------------------------------


def test_nine_tickets_since_the_last_base_commit_are_not_due_ten_are(setup):
    setup.tickets(11)
    setup.retro_entry(setup.commits[1])  # 9 records after PROJ-2
    report = setup.due().check("retro")
    assert (report["kind"], report["due"], report["tickets"], report["every"]) == ("retro", False, 9, 10)
    assert report["since"] == setup.commits[1]
    setup.retro_entry(setup.commits[0], n=2)  # the last entry counts: 10 records after PROJ-1
    report = setup.due().check("retro")
    assert (report["due"], report["tickets"], report["since"]) == (True, 10, setup.commits[0])
    assert "reason" in report
    assert report["reason"]


def test_a_ticket_directory_without_run_json_does_not_count(setup):
    setup.tickets(2)
    setup.repo.add_ticket("PROJ-50", ("ticket.md", "plan.md"))
    assert setup.due().check("retro")["tickets"] == 2
    assert setup.due().check("retro")["due"] is False


def test_without_log_and_state_every_record_counts(setup):
    setup.tickets(10)
    report = setup.due().check("retro")
    assert (report["due"], report["tickets"], report["since"]) == (True, 10, None)


def test_the_later_of_the_log_and_the_state_starts_the_window(setup):
    setup.tickets(12)
    setup.retro_entry(setup.commits[1])
    setup.state.record_launch("retro", branch="maint/retro-2", worktree="/wt", base_commit=setup.commits[5])
    setup.state.record_finish("retro", outcome="no-change", base_commit=setup.commits[5])
    report = setup.due().check("retro")
    assert (report["since"], report["tickets"], report["due"]) == (setup.commits[5], 6, False)
    assert setup.due().window("retro") == {"from": setup.commits[5]}
    setup.retro_entry(setup.commits[8], n=2)  # the log is now later than the state
    assert setup.due().window("retro") == {"from": setup.commits[8]}
    assert setup.due().check("retro")["tickets"] == 3


def test_a_failed_run_does_not_move_the_window(setup):
    setup.tickets(10)
    setup.state.record_launch("retro", branch="maint/retro-1", worktree="/wt", base_commit=setup.commits[8])
    setup.state.record_finish("retro", outcome="failed", base_commit=setup.commits[8])
    assert setup.due().window("retro") == {"from": None}
    assert setup.due().check("retro")["due"] is True


def test_window_with_neither_log_nor_state_starts_at_the_beginning(setup):
    assert setup.due().window("retro") == {"from": None}


def test_a_base_commit_unknown_to_git_is_an_error(setup):
    setup.tickets(2)
    setup.retro_entry("deadbeef")
    with pytest.raises(MaintError, match="unknown commit"):
        setup.due().check("retro")


def test_commits_on_different_lines_of_history_are_an_error(setup):
    setup.tickets(2)
    setup.repo.git("checkout", "-q", "-b", "side", setup.commits[0])
    side = setup.repo.add_ticket("PROJ-70", push=False)
    setup.repo.git("checkout", "-q", "main")
    setup.retro_entry(setup.commits[1])
    setup.state.record_launch("retro", branch="b", worktree="/wt", base_commit=side)
    setup.state.record_finish("retro", outcome="delivered", base_commit=side)
    with pytest.raises(MaintError, match="different lines of history"):
        setup.due().check("retro")


# --- retro.firstAfter ---------------------------------------------------------


def test_the_first_retrospective_is_due_after_first_after_tickets(setup):
    setup.tickets(2)
    report = setup.due().check("retro")
    assert (report["due"], report["tickets"], report["needed"], report["every"]) == (False, 2, 3, 10)
    assert report["reason"] == "2 completed tickets in the whole history, fewer than 3 (retro.firstAfter: no retrospective yet)"
    setup.tickets(1, start=3)
    report = setup.due().check("retro")
    assert (report["due"], report["tickets"], report["needed"]) == (True, 3, 3)
    assert report["reason"] == "3 completed tickets in the whole history, at least 3 (retro.firstAfter: no retrospective yet)"


def test_after_a_log_entry_every_is_the_threshold_from_its_base_commit(setup):
    setup.tickets(10)
    setup.retro_entry(setup.commits[0])
    report = setup.due().check("retro")
    assert (report["due"], report["tickets"], report["needed"], report["since"]) == (False, 9, 10, setup.commits[0])
    assert report["reason"] == f"9 completed tickets since {setup.commits[0][:7]}, fewer than 10"
    setup.tickets(1, start=11)
    report = setup.due().check("retro")
    assert (report["due"], report["tickets"], report["needed"], report["since"]) == (True, 10, 10, setup.commits[0])


@pytest.mark.parametrize(("first_after", "every"), [(5, 10), (5, 2)])
def test_a_configured_first_after_is_applied_as_written(tmp_path, first_after, every):
    setup = Setup(tmp_path, config={"retro": {"enabled": True, "every": every, "firstAfter": first_after}})
    setup.tickets(4)
    assert setup.due().check("retro")["due"] is False
    setup.tickets(1, start=5)
    report = setup.due().check("retro")
    assert (report["due"], report["needed"], report["every"]) == (True, 5, every)


def test_a_no_change_run_of_the_state_moves_the_window_but_not_the_threshold(setup):
    setup.tickets(6)
    setup.state.record_launch("retro", branch="maint/retro-1", worktree="/wt", base_commit=setup.commits[2])
    setup.state.record_finish("retro", outcome="no-change", base_commit=setup.commits[2])
    report = setup.due().check("retro")
    assert (report["due"], report["tickets"], report["needed"], report["since"]) == (True, 3, 3, setup.commits[2])


# --- claude-md ----------------------------------------------------------------


def test_claude_md_is_due_without_an_entry(setup):
    report = setup.due().check("claude-md")
    assert (report["due"], report["lastAt"], report["ageDays"], report["everyDays"]) == (True, None, None, 7)
    assert report["reason"]


def test_claude_md_is_not_due_six_days_after_the_last_entry_and_due_after_seven(setup):
    setup.tickets(1)
    setup.claude_md_entry(FlowClock.T0)
    setup.clock.t = FlowClock.T0 + timedelta(days=6)
    report = setup.due().check("claude-md")
    assert (report["due"], report["ageDays"], report["lastAt"]) == (False, 6.0, "2026-11-22T09:00:00Z")
    setup.clock.t = FlowClock.T0 + timedelta(days=7)
    assert setup.due().check("claude-md")["due"] is True


def test_a_later_no_change_run_of_the_state_is_the_last_run(setup):
    setup.claude_md_entry(FlowClock.T0)
    setup.clock.t = FlowClock.T0 + timedelta(days=5)
    setup.state.record_launch("claude-md", branch="maint/claude-md-x", worktree="/wt", base_commit="abc1234")
    setup.state.record_finish("claude-md", outcome="no-change", base_commit="abc1234")
    setup.clock.t = FlowClock.T0 + timedelta(days=10)  # 10 days after the log, 5 after the state's run
    report = setup.due().check("claude-md")
    assert (report["due"], report["ageDays"], report["lastAt"]) == (False, 5.0, "2026-11-27T09:00:00Z")


def test_the_claude_md_window_is_the_longer_of_every_days_and_the_gap_since_the_last_run(setup):
    assert setup.due().window("claude-md") == {"since": "2026-11-15T09:00:00Z"}  # no run: now - 7 days
    setup.claude_md_entry(day(10))
    setup.clock.t = day(30)
    assert setup.due().window("claude-md") == {"since": "2026-11-10T09:00:00Z"}  # the last run is older than 7 days
    setup.claude_md_entry(day(28))
    assert setup.due().window("claude-md") == {"since": "2026-11-23T09:00:00Z"}  # 7 days is longer than the 2-day gap


def test_the_claude_md_window_accepts_a_log_time_without_a_zone(setup):
    setup.log_data["claudeMd"] = [{"at": "2026-11-20T09:00:00", "baseCommit": "abc1234", "changed": [], "report": "r.md"}]
    assert setup.due().check("claude-md")["lastAt"] == "2026-11-20T09:00:00Z"


# --- bootstrap ----------------------------------------------------------------


def test_bootstrap_is_due_while_the_log_has_no_entry(setup):
    report = setup.due().check("bootstrap")
    assert report == {
        "kind": "bootstrap",
        "due": True,
        "reason": "no run yet",
        "enabled": True,
        "running": False,
        "prOpen": False,
        "lastAt": None,
        "report": None,
        "guidanceDir": False,
    }


def test_bootstrap_is_not_due_after_a_recorded_run_however_old(setup):
    setup.bootstrap_entry(at="2026-01-02T03:04:05+00:00", report="docs/workflow/bootstrap/report.md")
    setup.clock.t += timedelta(days=900)
    report = setup.due().check("bootstrap")
    assert (report["due"], report["lastAt"], report["report"]) == (False, "2026-01-02T03:04:05Z", "docs/workflow/bootstrap/report.md")
    assert report["reason"] == "already ran on 2026-01-02T03:04:05Z (docs/workflow/bootstrap/report.md)"


def test_bootstrap_names_the_last_of_several_runs(setup):
    setup.bootstrap_entry(at="2026-11-01T09:00:00Z", report="docs/workflow/bootstrap/first.md")
    setup.bootstrap_entry(at="2026-11-20T09:00:00Z", report="docs/workflow/bootstrap/report.md")
    report = setup.due().check("bootstrap")
    assert (report["lastAt"], report["report"]) == ("2026-11-20T09:00:00Z", "docs/workflow/bootstrap/report.md")


@pytest.mark.parametrize("outcome", ["delivered", "no-change", "failed"])
def test_a_run_of_the_state_that_is_not_in_the_log_does_not_count_for_bootstrap(setup, outcome):
    # A PR closed without a merge: the run is in the local state, the log on the base branch has no entry.
    setup.launch("bootstrap")
    setup.state.record_finish("bootstrap", outcome=outcome, base_commit="abc1234")
    report = setup.due().check("bootstrap")
    assert (report["due"], report["reason"], report["lastAt"]) == (True, "no run yet", None)


@pytest.mark.parametrize("recorded", [False, True])
def test_a_blocked_bootstrap_still_reports_the_last_run_and_the_guidance(setup, recorded):
    setup.publish("docs/workflow/guidance/dev.md")
    if recorded:
        setup.bootstrap_entry()
    last = ("2026-11-20T09:00:00Z", "docs/workflow/bootstrap/report.md") if recorded else (None, None)
    setup.launch("bootstrap")
    report = setup.due().check("bootstrap")
    assert (report["due"], report["reason"], report["running"]) == (False, "running", True)
    assert (report["lastAt"], report["report"], report["guidanceDir"]) == (*last, True)
    setup.state.record_finish("bootstrap", outcome="delivered", base_commit="abc1234")
    url = "https://example.com/acme/my-app/pull/7"
    setup.state.set_pr("bootstrap", url)
    setup.pr_states[url] = "OPEN"
    report = setup.due().check("bootstrap")
    assert (report["due"], report["reason"], report["prOpen"]) == (False, "pr-open", True)
    assert (report["lastAt"], report["report"], report["guidanceDir"]) == (*last, True)


def test_a_stale_bootstrap_launch_does_not_block(setup):
    setup.launch("bootstrap")
    setup.clock.t += timedelta(hours=49)
    report = setup.due().check("bootstrap")
    assert (report["due"], report["running"], report["staleLaunch"]) == (True, False, "2026-11-22T09:00:00Z")


def test_guidance_dir_is_what_the_base_branch_has_in_the_workflow_dir(setup):
    setup.publish("docs/workflow/other/note.md")
    setup.publish("elsewhere/guidance/dev.md")
    assert setup.due().check("bootstrap")["guidanceDir"] is False
    setup.publish("docs/workflow/guidance/plan.md", push=False)  # not on origin/main yet
    assert setup.due().check("bootstrap")["guidanceDir"] is False
    setup.repo.git("push", "-q", "origin", "main")
    assert setup.due().check("bootstrap")["guidanceDir"] is True
    setup.config["workflowDir"] = "process"
    assert setup.due().check("bootstrap")["guidanceDir"] is False


# --- blocking -----------------------------------------------------------------


@pytest.mark.parametrize("kind", ["retro", "claude-md"])
def test_a_running_launch_blocks_for_48_hours_only(setup, kind):
    setup.tickets(10)
    setup.launch(kind)
    setup.clock.t += timedelta(hours=47)
    report = setup.due().check(kind)
    assert (report["due"], report["reason"], report["running"], report["prOpen"]) == (False, "running", True, False)
    setup.clock.t += timedelta(hours=2)  # 49 hours old
    report = setup.due().check(kind)
    assert (report["due"], report["running"], report["staleLaunch"]) == (True, False, "2026-11-22T09:00:00Z")


@pytest.mark.parametrize("kind", ["retro", "claude-md"])
def test_a_finished_launch_does_not_block(setup, kind):
    setup.tickets(10)
    setup.launch(kind)
    setup.clock.t += timedelta(hours=1)
    setup.state.record_finish(kind, outcome="failed", base_commit="abc1234")
    assert setup.due().check(kind)["due"] is True


@pytest.mark.parametrize("kind", ["retro", "claude-md"])
def test_an_open_pr_blocks_and_a_merged_or_closed_one_does_not(setup, kind):
    setup.tickets(10)
    url = "https://example.com/acme/my-app/pull/7"
    setup.state.set_pr(kind, url)
    setup.pr_states[url] = "OPEN"
    report = setup.due().check(kind)
    assert (report["due"], report["reason"], report["prOpen"], report["running"]) == (False, "pr-open", True, False)
    for answer in ("MERGED", "CLOSED"):
        setup.pr_states[url] = answer
        assert setup.due().check(kind)["due"] is True
    assert setup.asked == [url] * 3


def test_no_answer_from_gh_does_not_block_and_warns_once(setup):
    setup.tickets(10)
    url = "https://example.com/acme/my-app/pull/7"
    setup.state.set_pr("retro", url)
    report = setup.due().check("retro")
    assert report["due"] is True
    assert len(setup.warnings) == 1
    assert url in setup.warnings[0]


def test_gh_is_not_asked_without_a_recorded_pr(setup):
    setup.tickets(10)
    setup.due().check("retro")
    assert setup.asked == []


@pytest.mark.parametrize("kind", ["retro", "claude-md"])
def test_a_disabled_kind_is_never_due_and_asks_neither_git_nor_gh(setup, kind):
    setup.config["retro"]["enabled"] = False
    setup.config["claudeMd"]["enabled"] = False
    setup.state.set_pr(kind, "https://example.com/acme/my-app/pull/7")
    setup.launch(kind)
    report = setup.due().check(kind)
    assert (report["due"], report["enabled"]) == (False, False)
    assert "disabled" in report["reason"]
    assert setup.git_calls == []
    assert setup.asked == []


# --- a test kind ----------------------------------------------------------------


def test_a_kind_of_the_table_in_the_constructor_is_checked_like_the_shipped_ones(tmp_path):
    kinds = MaintKinds({**MaintKinds.TABLE, "demo": DEMO})
    setup = Setup(tmp_path, kinds=kinds, config={"demo": {"enabled": True, "every": 2}})
    setup.tickets(3)
    setup.log_data["demo"] = [{"n": 1, "at": "2026-11-20T09:00:00Z", "baseCommit": setup.commits[0], "tickets": [], "report": "r.md"}]
    report = setup.due().check("demo")
    assert (report["due"], report["tickets"], report["every"], report["needed"]) == (True, 2, 2, 2)
    del setup.log_data["demo"]
    assert setup.due().check("demo")["needed"] == 2  # a kind without firstAfter keeps every
    setup.log_data["demo"] = [{"n": 1, "at": "2026-11-20T09:00:00Z", "baseCommit": setup.commits[0], "tickets": [], "report": "r.md"}]
    setup.log_data["demo"][0]["baseCommit"] = setup.commits[1]
    assert setup.due().check("demo")["due"] is False
    assert setup.due().window("demo") == {"from": setup.commits[1]}
