"""The outcome `idle` and the waiting on while idle (`wait --watch`, `flow.watchNew`): fake git, gh and clock."""

import json

import pytest

from gated_dev.flow.flow_cli import FlowCli
from gated_dev.flow.flow_observer import FlowObserver
from gated_dev.flow.source_watch import SourceWatch
from gated_dev.launch_error import LaunchError
from gd_testkit.file_flow_repo import FileFlowRepo
from gd_testkit.flow_clock import FlowClock
from gd_testkit.flow_wait_repo import FlowWaitRepo
from gd_testkit.flow_wait_stop import FlowWaitStop

PR = "https://github.com/o/r/pull/7"
WATCH = {"flow": {"watchNew": True}}


@pytest.fixture
def clock():
    return FlowClock()


@pytest.fixture
def repo(tmp_path):
    return FlowWaitRepo(tmp_path)


def state_file(repo, parent="all"):
    return repo.tmp / ".git" / "gated-dev" / "flow" / f"{parent}.json"


def nothing(count):
    return [lambda: None] * count


def in_review(repo):
    """A flow whose only run is in review, with a live watch."""
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(1))
    repo.launched(state, "PROJ-1")
    return state


def merge_and_clean_up(repo):
    repo.prs[PR] = "MERGED"
    repo.remove_run("PROJ-1")


# --- what counts as active --------------------------------------------------------


@pytest.mark.parametrize(
    ("ticket", "active"),
    [
        ({"status": "launched", "stage": None}, True),
        ({"status": "launched", "stage": "dev"}, True),
        ({"status": "launched", "stage": "done"}, True),
        ({"status": "merged"}, False),
        ({"status": "merged", "orphan": False}, False),
        ({"status": "merged", "orphan": True}, True),
        ({"status": "merged", "orphan": True, "relaunchCapReported": True}, False),
        ({"status": "aborted", "stage": "dev"}, False),
        ({"status": "skipped"}, False),
    ],
)
def test_active_per_status(repo, ticket, active):
    state = repo.state()
    assert FlowObserver.active(state) is False
    state.tickets = {"PROJ-1": {"status": "skipped"}, "PROJ-2": ticket}
    assert FlowObserver.active(state) is active


# --- watching off -----------------------------------------------------------------


def test_the_last_run_in_review_merges_and_the_wait_ends_with_idle(repo):
    state = in_review(repo)
    repo.clock.events = [lambda: None, lambda: merge_and_clean_up(repo)]
    result = repo.wait(state)
    assert result == {"outcome": "idle", "parent": "PROJ-100", "tickets": [], "at": "2026-11-22T09:02:00Z"}
    saved = repo.saved()
    assert (saved.tickets["PROJ-1"]["status"], saved.idle_reported, saved.lock_path.exists()) == ("merged", True, False)


def test_without_watching_idle_is_returned_by_every_wait_at_the_first_poll(repo):
    state = repo.state()
    state.skip("PROJ-1", "later")
    for _ in range(2):
        assert repo.wait(state)["outcome"] == "idle"
    assert repo.clock.sleeps == []


def test_without_watching_a_wait_needs_a_flow_state(tmp_path, clock):
    repo = FileFlowRepo(tmp_path, {"flow": {"watchNew": False}})
    code, result = repo.cli("wait", "--parent", "all", clock=clock)
    assert (code, result["outcome"]) == (1, "error")
    assert "no flow state" in result["message"]


def test_a_pending_orphan_comes_before_idle(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "addressing_review", pr=PR, heartbeat=repo.heartbeat(60))
    repo.prs[PR] = "MERGED"
    repo.launched(state, "PROJ-1")
    outcomes = [repo.wait(state)["outcome"]]
    outcomes += [repo.waiter().wait(state=repo.saved(), config=repo.CONFIG)["outcome"] for _ in range(2)]
    assert outcomes == ["slot-free", "merged-orphan", "idle"]


def test_an_orphan_inside_the_relaunch_window_is_waited_for(repo):
    """A session relaunched a moment ago delays `merged-orphan`; `idle` must not end the flow before it."""
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(60))
    repo.prs[PR] = "MERGED"
    repo.launched(state, "PROJ-1", relaunches=1, lastRelaunchAt=repo.heartbeat(5))
    repo.clock.events = nothing(10)
    assert repo.wait(state)["outcome"] == "merged-orphan"
    assert len(repo.clock.sleeps) == 6


# --- watching on ------------------------------------------------------------------


@pytest.mark.parametrize(("config", "flags"), [({}, ["--watch"]), (WATCH, []), (WATCH, ["--watch"])])
def test_a_flow_that_launched_nothing_waits_for_the_first_ticket(tmp_path, clock, config, flags):
    """No state file and an empty set: the polls write nothing until a ticket is found."""
    repo = FileFlowRepo(tmp_path, config)
    seen = []

    def push():
        seen.append(state_file(repo).exists())
        repo.origin_ticket("T-1")

    clock.events = [*nothing(6), push, *nothing(5)]
    code, result = repo.cli("wait", "--parent", "all", *flags, clock=clock)
    assert (code, result["outcome"], result["tickets"]) == (0, "new-ready", [{"key": "T-1"}])
    assert (len(clock.sleeps), seen) == (10, [False])
    assert json.loads(state_file(repo).read_text())["idleReported"] is True


def test_a_jira_flow_that_launched_nothing_gets_idle_check(tmp_path, clock):
    repo = FileFlowRepo(tmp_path, {"tracker": {"type": "jira"}})
    clock.events = nothing(5)
    code, result = repo.cli("wait", "--parent", "PROJ-100", "--watch", clock=clock)
    assert (code, result["outcome"], len(clock.sleeps)) == (0, "idle-check", 5)
    assert not state_file(repo, "PROJ-100").exists()


def test_idle_is_returned_once_per_change_and_not_after_a_restart(repo):
    state = in_review(repo)
    repo.clock.events = [lambda: merge_and_clean_up(repo)]
    assert repo.wait(state, watch_new=True)["outcome"] == "idle"
    repo.clock.events = nothing(3)
    with pytest.raises(FlowWaitStop):
        repo.waiter().wait(state=repo.saved(), config=repo.CONFIG, watch_new=True)

    state = repo.saved()
    repo.set_run("PROJ-2", "done", pr=PR + "2", heartbeat=repo.heartbeat(1))
    repo.launched(state, "PROJ-2")
    repo.clock.events = [lambda: (repo.prs.update({PR + "2": "MERGED"}), repo.remove_run("PROJ-2"))]
    assert repo.wait(state, watch_new=True)["outcome"] == "idle"


def test_a_change_hidden_by_slot_free_is_returned_by_the_next_wait(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "dev")
    repo.launched(state, "PROJ-1")
    repo.clock.events = [lambda: repo.set_run("PROJ-1", "merged")]
    assert repo.wait(state, watch_new=True)["outcome"] == "slot-free"
    assert repo.waiter().wait(state=repo.saved(), config=repo.CONFIG, watch_new=True)["outcome"] == "idle"
    with pytest.raises(FlowWaitStop):
        repo.waiter().wait(state=repo.saved(), config=repo.CONFIG, watch_new=True)


@pytest.mark.parametrize("watch_new", [True, False])
def test_new_ready_comes_before_idle(repo, watch_new):
    state = in_review(repo)
    waiter = repo.waiter()
    waiter.source = SourceWatch(lambda s: ["PROJ-2"], seconds=60, started=repo.clock.t, log=lambda line: None)
    repo.clock.events = [lambda: merge_and_clean_up(repo)]
    state.save()
    assert waiter.wait(state=state, config=repo.CONFIG, watch_new=watch_new)["outcome"] == "new-ready"
    assert repo.saved().idle_reported is False
    assert waiter.wait(state=repo.saved(), config=repo.CONFIG, watch_new=watch_new)["outcome"] == "idle"


def test_a_lock_held_while_idle_is_recorded_is_tried_again(repo):
    state = in_review(repo)
    merge_and_clean_up(repo)
    state.save()
    state.is_alive = lambda pid: True
    waiter, log = repo.waiter(), []
    waiter.log = log.append
    waiter.source = SourceWatch(lambda s: s.lock_path.write_text("999\n") and [], seconds=0, started=repo.clock.t, log=log.append)

    def release():
        state.lock_path.unlink()
        waiter.source = None

    repo.clock.events = [release]
    assert waiter.wait(state=state, config=repo.CONFIG)["outcome"] == "idle"
    assert len(repo.clock.sleeps) == 1
    assert "cannot record that the flow is idle" in log[0]


def test_a_launch_from_another_session_during_the_check_is_not_idle(repo):
    state = repo.state()
    state.save()

    def launch(current):
        other = repo.saved()
        repo.set_run("PROJ-1", "dev")
        repo.launched(other, "PROJ-1")
        other.save()
        return []

    waiter = repo.waiter()
    waiter.source = SourceWatch(launch, seconds=0, started=repo.clock.t, log=lambda line: None)
    with pytest.raises(FlowWaitStop):
        waiter.wait(state=state, config=repo.CONFIG)
    assert repo.saved().idle_reported is False


# --- the flag ---------------------------------------------------------------------


def test_watch_belongs_to_wait_only():
    assert FlowCli.parse_args(["wait", "--parent", "all", "--watch"])["watch"] is True
    assert FlowCli.parse_args(["wait", "--parent", "all"])["watch"] is False
    with pytest.raises(LaunchError, match="option for watch does not apply"):
        FlowCli.parse_args(["status", "--parent", "all", "--watch"])


def test_every_outcome_is_in_the_usage():
    for outcome in FlowCli.EXIT:
        assert outcome in FlowCli.USAGE
