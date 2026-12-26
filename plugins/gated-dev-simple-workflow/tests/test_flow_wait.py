"""Units of the flow waiter and CLI (gated_dev.flow.flow_waiter, gated_dev.flow.flow_cli): fake git, gh, launcher and clock."""

import json
import os
import re
from datetime import timedelta

import pytest

from gated_dev.flow.flow_cli import FlowCli
from gated_dev.flow.flow_state import FlowState
from gated_dev.flow.flow_waiter import FlowWaiter
from gated_dev.launch_error import LaunchError
from gd_testkit.flow_cli_runner import FlowCliRunner
from gd_testkit.flow_clock import FlowClock
from gd_testkit.flow_wait_repo import FlowWaitRepo
from gd_testkit.flow_wait_stop import FlowWaitStop

T0 = FlowClock.T0
PR = "https://github.com/o/r/pull/7"
CONFIG = FlowWaitRepo.CONFIG


@pytest.fixture
def repo(tmp_path):
    return FlowWaitRepo(tmp_path)


def keys(result):
    return [t["key"] for t in result["tickets"]]


# --- outcomes -------------------------------------------------------------------


def test_constants():
    assert FlowWaiter.MAX_FAILURES == 5
    assert FlowWaiter.RELAUNCH_CAP == 3
    assert FlowCli.EXIT == {"slot-free": 0, "lost-watch": 0, "merged-orphan": 0, "stale": 0, "new-ready": 0, "idle-check": 0, "idle": 0, "error": 1}


@pytest.mark.parametrize("change", ["done", "merged", "aborted", "gone"])
def test_slot_free_when_a_slot_holder_finishes(repo, change):
    state = repo.state()
    repo.set_run("PROJ-1", "dev")
    repo.launched(state, "PROJ-1")

    def finish():
        if change == "gone":
            repo.remove_run("PROJ-1")
        else:
            repo.set_run("PROJ-1", change, pr=PR if change == "done" else None)

    repo.clock.events = [finish]
    result = repo.wait(state, poll_seconds=30)
    assert result["outcome"] == "slot-free"
    assert keys(result) == ["PROJ-1"]
    assert repo.clock.sleeps == [30]
    expected = {"done": "launched", "merged": "merged", "aborted": "aborted", "gone": "aborted"}[change]
    assert repo.saved().tickets["PROJ-1"]["status"] == expected


def test_a_run_already_in_review_does_not_free_a_slot_again(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(1))
    repo.launched(state, "PROJ-1", stage="done", prUrl=PR)
    repo.set_run("PROJ-2", "dev")
    repo.launched(state, "PROJ-2")
    repo.clock.events = [lambda: repo.set_run("PROJ-2", "review"), lambda: repo.set_run("PROJ-2", "done", pr=PR + "8")]
    result = repo.wait(state)
    assert (result["outcome"], keys(result), len(repo.clock.sleeps)) == ("slot-free", ["PROJ-2"], 2)


def test_lost_watch_and_relaunch_count(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(11), age_hours=1)
    repo.launched(state, "PROJ-1")
    result = repo.wait(state, lost_watch_minutes=10)
    assert result["outcome"] == "lost-watch"
    assert result["tickets"] == [{"key": "PROJ-1", "prUrl": PR, "stage": "done", "capped": False, "relaunches": 1}]
    assert repo.clock.sleeps == []
    saved = repo.saved().tickets["PROJ-1"]
    assert (saved["relaunches"], saved["lastRelaunchAt"]) == (1, FlowState.iso(repo.clock.t))
    # The relaunched session needs time to start its watch: no new report inside the window.
    with pytest.raises(FlowWaitStop):
        repo.waiter().wait(state=repo.saved(), config=CONFIG, lost_watch_minutes=10, poll_seconds=60)
    assert repo.saved().tickets["PROJ-1"]["relaunches"] == 1


def test_fresh_heartbeat_is_not_lost(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(9), age_hours=1)
    repo.launched(state, "PROJ-1")
    with pytest.raises(FlowWaitStop):
        repo.wait(state, lost_watch_minutes=10)


def test_done_run_without_any_heartbeat_falls_back_to_the_state_file_age(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, age_hours=1)
    repo.launched(state, "PROJ-1")
    assert repo.wait(state)["outcome"] == "lost-watch"


@pytest.mark.parametrize("minutes", [0, 9])
def test_an_old_heartbeat_with_a_fresh_state_file_is_not_a_lost_watch(repo, minutes):
    """A PR conflict that just ended (`current: null`) leaves an old heartbeat until the session starts its watch again."""
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(120), age_hours=minutes / 60)
    path = repo.tmp / "wt-PROJ-1" / "docs" / "tickets" / "PROJ-1" / "state.json"
    changed = path.stat()
    path.write_text(json.dumps({**json.loads(path.read_text()), "prConflicts": {"handledBaseHead": "abc", "rounds": [], "current": None}}))
    os.utime(path, (changed.st_mtime, changed.st_mtime))
    repo.launched(state, "PROJ-1")
    with pytest.raises(FlowWaitStop):
        repo.wait(state, lost_watch_minutes=10)
    assert repo.saved().tickets["PROJ-1"]["relaunches"] == 0


@pytest.mark.parametrize(("status", "minutes"), [("asking", 600), ("manual", 600), ("resolving", 120), ("resolving", 179)])
def test_an_open_pr_conflict_is_not_a_lost_watch(repo, status, minutes):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(60), age_hours=1, conflict={"status": status, "at": repo.heartbeat(minutes)})
    repo.launched(state, "PROJ-1")
    with pytest.raises(FlowWaitStop):
        repo.wait(state, stale_hours=3, lost_watch_minutes=10)
    assert repo.saved().tickets["PROJ-1"]["relaunches"] == 0


@pytest.mark.parametrize(
    "conflict",
    [
        {"status": "resolving", "minutes": 181},
        {"status": "resolving", "at": "garbage"},
        {"status": "resolving", "at": "2026-10-22T11:00:00"},  # no time zone: unreadable
        {"status": "resolving"},
        {"status": "something-else", "minutes": 1},
        {"status": ["asking"], "minutes": 1},
        "asking",
        None,
    ],
    ids=["too-old", "bad-at", "naive-at", "no-at", "unknown-status", "status-not-text", "current-not-an-object", "no-prConflicts"],
)
def test_a_conflict_record_that_holds_nothing_is_still_a_lost_watch(repo, conflict):
    if isinstance(conflict, dict) and "minutes" in conflict:
        conflict = {"status": conflict["status"], "at": repo.heartbeat(conflict["minutes"])}
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(60), age_hours=1, conflict=conflict)
    repo.launched(state, "PROJ-1")
    assert repo.wait(state, stale_hours=3, lost_watch_minutes=10)["outcome"] == "lost-watch"


def test_how_long_a_resolution_holds_follows_stale_hours(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(60), age_hours=1, conflict={"status": "resolving", "at": repo.heartbeat(120)})
    repo.launched(state, "PROJ-1")
    assert repo.wait(state, stale_hours=1)["outcome"] == "lost-watch"


def test_an_open_conflict_does_not_hide_a_merged_orphan(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(60), conflict={"status": "asking", "at": repo.heartbeat(60)})
    repo.prs[PR] = "MERGED"
    repo.launched(state, "PROJ-1")
    assert repo.wait(state)["outcome"] == "merged-orphan"


def test_relaunch_cap_reports_once_and_leaves_the_ticket(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(60), age_hours=1)
    repo.launched(state, "PROJ-1", relaunches=FlowWaiter.RELAUNCH_CAP)
    result = repo.wait(state)
    assert result["outcome"] == "lost-watch"
    assert result["tickets"][0]["capped"] is True
    assert repo.saved().tickets["PROJ-1"]["relaunches"] == FlowWaiter.RELAUNCH_CAP
    with pytest.raises(FlowWaitStop):
        repo.waiter().wait(state=repo.saved(), config=CONFIG)


def test_merged_orphan_when_the_watch_is_gone(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(30))
    repo.prs[PR] = "MERGED"
    repo.launched(state, "PROJ-1")
    result = repo.wait(state)
    assert result["outcome"] == "merged-orphan"
    assert result["tickets"] == [{"key": "PROJ-1", "prUrl": PR, "stage": "done", "capped": False, "relaunches": 1}]
    saved = repo.saved().tickets["PROJ-1"]
    assert (saved["status"], "orphan" in saved) == ("merged", False)


def test_merged_with_a_live_watch_is_left_to_the_ticket_session(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(1))
    repo.prs[PR] = "MERGED"
    repo.launched(state, "PROJ-1")
    assert repo.wait(state)["outcome"] == "idle"
    assert repo.saved().tickets["PROJ-1"]["status"] == "merged"


def test_orphan_found_together_with_slot_free_is_not_lost(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "addressing_review", pr=PR, heartbeat=repo.heartbeat(60))
    repo.prs[PR] = "MERGED"
    repo.launched(state, "PROJ-1")
    first = repo.wait(state)
    assert (first["outcome"], keys(first)) == ("slot-free", ["PROJ-1"])
    second = repo.waiter().wait(state=repo.saved(), config=CONFIG)
    assert (second["outcome"], keys(second)) == ("merged-orphan", ["PROJ-1"])


def test_auto_merged_run_gone_frees_its_slot_and_is_never_relaunched(repo):
    """The cause of tickets opened twice: an auto-merge has no PR and no watch, and its cleanup removes
    the worktree. It frees the slot as merged, and the next wait must not report it as an orphan."""
    state = repo.state()
    repo.set_run("PROJ-1", "complete")
    repo.launched(state, "PROJ-1")
    repo.auto_merged.add("PROJ-1")

    def merged_and_cleaned_up():
        repo.remove_run("PROJ-1")

    repo.clock.events = [merged_and_cleaned_up]
    first = repo.wait(state)
    assert (first["outcome"], keys(first)) == ("slot-free", ["PROJ-1"])
    saved = repo.saved().tickets["PROJ-1"]
    assert (saved["status"], saved.get("orphan")) == ("merged", False)
    assert repo.waiter().wait(state=repo.saved(), config=CONFIG)["outcome"] == "idle"
    assert repo.saved().tickets["PROJ-1"]["relaunches"] == 0


def test_merged_pr_whose_run_is_gone_had_its_cleanup_and_is_not_an_orphan(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(30))
    repo.launched(state, "PROJ-1")
    repo.prs[PR] = "MERGED"
    repo.remove_run("PROJ-1")
    assert repo.wait(state)["outcome"] == "idle"
    saved = repo.saved().tickets["PROJ-1"]
    assert (saved["status"], saved.get("orphan"), saved["relaunches"]) == ("merged", False, 0)


def test_run_merging_on_a_detached_head_keeps_its_slot(repo):
    """Section 9e builds the merge commit on a detached HEAD: the run must not look gone (aborted)."""
    state = repo.state()
    repo.set_run("PROJ-1", "complete")
    repo.launched(state, "PROJ-1")
    repo.set_run("PROJ-1", "complete", detached=True)
    with pytest.raises(FlowWaitStop):
        repo.wait(state)
    saved = repo.saved().tickets["PROJ-1"]
    assert (saved["status"], saved["stage"]) == ("launched", "complete")


def test_stale_is_reported_once_per_run(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "dev", age_hours=4)
    repo.launched(state, "PROJ-1")
    result = repo.wait(state, stale_hours=3)
    assert result["outcome"] == "stale"
    assert result["tickets"] == [{"key": "PROJ-1", "stage": "dev", "idleHours": 4.0}]
    assert repo.saved().tickets["PROJ-1"]["staleWarnedAt"] == FlowState.iso(repo.clock.t)
    with pytest.raises(FlowWaitStop):
        repo.waiter().wait(state=repo.saved(), config=CONFIG, stale_hours=3)


def test_run_without_state_json_is_stale_from_its_launch_time(repo):
    state = repo.state()
    repo.set_run("PROJ-1", None)
    repo.launched(state, "PROJ-1", launchedAt=FlowState.iso(T0 - timedelta(hours=5)))
    assert repo.wait(state, stale_hours=3)["outcome"] == "stale"


@pytest.mark.parametrize("waiting", ["awaiting_plan_approval", "awaiting_design_choice"])
def test_fresh_run_is_not_stale_and_a_waiting_stage_never_is(repo, waiting):
    state = repo.state()
    repo.set_run("PROJ-1", "dev", age_hours=1)
    repo.launched(state, "PROJ-1")
    repo.set_run("PROJ-2", waiting, age_hours=50)
    repo.launched(state, "PROJ-2")
    with pytest.raises(FlowWaitStop):
        repo.wait(state, stale_hours=3)
    assert repo.saved().tickets["PROJ-2"]["staleWarnedAt"] is None


def test_first_match_wins_slot_free_then_lost_watch_then_orphan_then_stale(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "dev")
    repo.launched(state, "PROJ-1")  # becomes done while we look: slot-free
    repo.set_run("PROJ-2", "done", pr=PR + "2", heartbeat=repo.heartbeat(60), age_hours=1)
    repo.launched(state, "PROJ-2", stage="done", prUrl=PR + "2")  # lost watch
    repo.set_run("PROJ-3", "dev", age_hours=9)
    repo.launched(state, "PROJ-3")  # stale
    repo.set_run("PROJ-1", "done", pr=PR + "1")
    result = repo.wait(state, stale_hours=3)
    assert (result["outcome"], keys(result)) == ("slot-free", ["PROJ-1"])
    assert repo.saved().tickets["PROJ-3"]["staleWarnedAt"] is None  # not consumed by a lower match
    assert repo.saved().tickets["PROJ-2"]["relaunches"] == 0
    second = repo.waiter().wait(state=repo.saved(), config=CONFIG, stale_hours=3)
    assert (second["outcome"], keys(second)) == ("lost-watch", ["PROJ-2"])
    third = repo.waiter().wait(state=repo.saved(), config=CONFIG, stale_hours=3)
    assert (third["outcome"], keys(third)) == ("stale", ["PROJ-3"])


# --- errors ---------------------------------------------------------------------


def test_five_failed_polls_in_a_row_are_an_error(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(1))
    repo.launched(state, "PROJ-1")
    repo.gh_fail = True
    repo.clock.events = [lambda: None] * 10
    result = repo.wait(state, poll_seconds=15)
    assert result["outcome"] == "error"
    assert "gh failed" in result["message"]
    assert len(repo.clock.sleeps) == 4  # five polls, four sleeps between


def test_a_good_poll_resets_the_failure_count(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(1))
    repo.launched(state, "PROJ-1")
    repo.gh_fail = True

    def heal():
        repo.gh_fail = False

    def break_again():
        repo.gh_fail = True

    # 3 failures, 1 good, then failures again: never 5 in a row, so the script runs out instead.
    repo.clock.events = [lambda: None, lambda: None, heal, break_again, lambda: None, lambda: None, lambda: None]
    with pytest.raises(FlowWaitStop):
        repo.wait(state)
    assert len(repo.clock.sleeps) == 8


def test_unreadable_flow_state_is_an_immediate_error(repo):
    state = repo.state()
    state.save()
    state.path.write_text("not json")
    result = repo.waiter().wait(state=state, config=CONFIG)
    assert result["outcome"] == "error"
    assert "cannot read" in result["message"]
    assert repo.clock.sleeps == []


def test_lock_held_by_a_live_process_counts_as_failed_polls(repo):
    state = repo.state()
    state.save()
    state.lock_path.write_text("999\n")
    state.is_alive = lambda pid: True
    repo.clock.events = [lambda: None] * 10
    result = repo.waiter().wait(state=state, config=CONFIG)
    assert result["outcome"] == "error"
    assert "another /ticket-flow driver" in result["message"]


def test_waiter_leaves_the_lock_released(repo):
    state = repo.state()
    repo.set_run("PROJ-1", "done", pr=PR, heartbeat=repo.heartbeat(60), age_hours=1)
    repo.launched(state, "PROJ-1")
    repo.wait(state)
    assert not state.lock_path.exists()


# --- cli ------------------------------------------------------------------------


@pytest.fixture
def cli(repo, monkeypatch):
    return FlowCliRunner(repo, monkeypatch=monkeypatch)


def flow_file(repo):
    return repo.tmp / ".git" / "gated-dev" / "flow" / "PROJ-100.json"


def test_launch_records_the_ticket_after_the_launcher_succeeded(repo, cli):
    code, lines = cli.run("launch", "--parent", "PROJ-100", "PROJ-1", "--summary", "Add export", "--reason", "first ready", "--max", "2")
    assert code == 0
    assert lines[0]["launched"] is True
    saved = repo.saved()
    ticket = saved.tickets["PROJ-1"]
    assert (ticket["status"], ticket["summary"], ticket["reason"], ticket["worktree"]) == ("launched", "Add export", "first ready", str(repo.tmp / "wt-PROJ-1"))
    assert saved.max == 2
    assert saved.picks[-1]["key"] == "PROJ-1"
    assert not saved.lock_path.exists()


def test_launch_from_a_linked_worktree_writes_only_into_the_temporary_repo(repo, cli, monkeypatch, tmp_path_factory):
    """Issue #41: run from a linked worktree (`.git` is a file), the CLI writes `info/exclude` of the temporary repo and nothing else."""
    outside = tmp_path_factory.mktemp("linked-worktree")
    (outside / ".git").write_text("gitdir: /elsewhere/.git/worktrees/x\n")
    monkeypatch.chdir(outside)
    code, _ = cli.run("launch", "--parent", "PROJ-100", "PROJ-1")
    assert code == 0
    assert "/.claude/gated-dev-simple-workflow/" in (repo.tmp / ".git" / "info" / "exclude").read_text().splitlines()
    assert sorted(x.name for x in outside.iterdir()) == [".git"]
    assert (outside / ".git").is_file()


def test_failed_launch_saves_nothing(repo, monkeypatch):
    def broken(**kwargs):
        raise LaunchError("orca failed")

    cli = FlowCliRunner(repo, launcher=broken, monkeypatch=monkeypatch)
    code, lines = cli.run("launch", "--parent", "PROJ-100", "PROJ-1")
    assert code == 1
    assert lines == [{"outcome": "error", "message": "orca failed"}]
    assert not flow_file(repo).exists()


def test_launch_refuses_a_key_already_in_the_state(repo, cli):
    state = repo.state()
    state.skip("PROJ-1", "later")
    state.save()
    code, lines = cli.run("launch", "--parent", "PROJ-100", "PROJ-1")
    assert code == 1
    assert "already in the flow" in lines[0]["message"]
    assert cli.launches == []


def test_launch_refuses_a_key_that_already_has_a_run(repo, cli):
    repo.set_run("PROJ-1", "dev")
    code, lines = cli.run("launch", "--parent", "PROJ-100", "PROJ-1")
    assert code == 1
    assert "already has a run" in lines[0]["message"]
    assert cli.launches == [] and not flow_file(repo).exists()


def test_launch_takes_remote_control_from_the_config_unless_a_flag_overrides_it(repo, cli):
    assert cli.run("launch", "--parent", "PROJ-100", "PROJ-1", "--dry-run")[0] == 0
    assert cli.run("launch", "--parent", "PROJ-100", "PROJ-1", "--dry-run", "--no-remote-control")[0] == 0
    assert [launch["remote_control"] for launch in cli.launches] == [True, False]


def test_launch_dry_run_writes_nothing(repo, cli):
    code, lines = cli.run("launch", "--parent", "PROJ-100", "PROJ-1", "--dry-run", "--remote-control")
    assert code == 0
    assert (lines[0]["dryRun"], lines[0]["launched"]) == (True, False)
    assert cli.launches == [{"key": "PROJ-1", "dry_run": True, "remote_control": True, "ticket_mode": None}]
    assert not (repo.tmp / ".git" / "gated-dev").exists()


def test_launch_passes_the_summary_and_the_parent_to_the_launcher(repo, monkeypatch):
    seen = []

    def with_summary(*, root, key, config, summary=None, parent=None, ticket_mode=None, remote_control=False, dry_run=False, env=None, run=None, log=None):
        seen.append((summary, parent))
        return {"key": key, "mode": "main-checkout", "launched": True, "worktree": None}

    cli = FlowCliRunner(repo, launcher=with_summary, monkeypatch=monkeypatch)
    assert cli.run("launch", "--parent", "PROJ-100", "PROJ-1", "--summary", "Add export")[0] == 0
    assert seen == [("Add export", "PROJ-100")]
    assert repo.saved().tickets["PROJ-1"]["worktree"] is None


def test_launch_mode_is_passed_to_the_launcher_and_stored(repo, cli):
    code, lines = cli.run("launch", "--parent", "PROJ-100", "PROJ-1", "--mode", "light")
    assert code == 0
    assert cli.launches[0]["ticket_mode"] == "light"
    assert repo.saved().tickets["PROJ-1"]["mode"] == "light"
    assert lines[0]["mode"] == "orca-worktree"  # the launch path, not the pipeline mode


def test_launch_without_mode_stores_none(repo, cli):
    assert cli.run("launch", "--parent", "PROJ-100", "PROJ-1")[0] == 0
    assert cli.launches[0]["ticket_mode"] is None
    assert repo.saved().tickets["PROJ-1"]["mode"] is None


def test_launch_rejects_an_invalid_mode(repo, cli):
    code, lines = cli.run("launch", "--parent", "PROJ-100", "PROJ-1", "--mode", "huge")
    assert code == 2
    assert "mode must be one of" in lines[0]["message"]
    assert cli.launches == []


def test_mode_does_not_apply_to_other_commands(repo, cli):
    assert cli.run("status", "--parent", "PROJ-100", "--mode", "light")[0] == 2


def test_status_shows_the_mode_and_a_dash_for_unknown(repo, cli):
    assert cli.run("launch", "--parent", "PROJ-100", "PROJ-1", "--mode", "heavy")[0] == 0
    assert cli.run("launch", "--parent", "PROJ-100", "PROJ-2")[0] == 0
    state = repo.state()
    state.load()
    del state.tickets["PROJ-2"]["mode"]  # a state file written before modes existed
    state.save()
    cli.out.clear()
    code, lines = cli.run("status", "--parent", "PROJ-100")
    assert code == 0
    assert (lines[0]["tickets"]["PROJ-1"]["mode"], lines[0]["tickets"]["PROJ-2"]["mode"]) == ("heavy", "-")


def test_status_of_a_new_flow_writes_nothing(repo, cli):
    code, lines = cli.run("status", "--parent", "PROJ-100", "--candidate", "PROJ-9")
    assert code == 0
    assert (lines[0]["new"], lines[0]["saved"], lines[0]["freeSlots"], lines[0]["foreign"]) == (True, False, 1, [])
    assert not flow_file(repo).exists()


def test_status_observes_saves_and_reports_foreign_runs(repo, cli):
    state = repo.state()
    repo.set_run("PROJ-1", "review")
    repo.launched(state, "PROJ-1")
    state.save()
    repo.set_run("PROJ-9", "dev")  # started by hand
    code, lines = cli.run("status", "--parent", "PROJ-100", "--candidate", "PROJ-9", "--candidate", "PROJ-10")
    assert code == 0
    status = lines[0]
    assert (status["saved"], status["slotsUsed"], status["freeSlots"], status["foreign"]) == (True, 1, 0, ["PROJ-9"])
    assert status["tickets"]["PROJ-1"]["stage"] == "review"
    assert repo.saved().tickets["PROJ-1"]["stage"] == "review"


def test_status_with_max_creates_the_flow_and_a_held_lock_only_stops_saving(repo, cli):
    assert cli.run("status", "--parent", "PROJ-100", "--max", "3")[1][0]["max"] == 3
    assert repo.saved().max == 3
    lock = repo.saved().lock_path
    lock.write_text(f"{os.getpid()}\n")
    cli_alive = FlowCli.main(
        ["status", "--parent", "PROJ-100", "--max", "5"],
        env={}, run=repo.git, gh_run=repo.gh, is_alive=lambda pid: True, out=cli.out.append, err=cli.err.append, now=repo.clock.now,
    )
    assert cli_alive == 0
    assert json.loads(cli.out[-1])["saved"] is False
    assert repo.saved().max == 3
    assert lock.exists()


def test_skip_and_retry(repo, cli):
    assert cli.run("skip", "--parent", "PROJ-100", "PROJ-4", "--reason", "needs a vendor contract")[0] == 0
    assert repo.saved().tickets["PROJ-4"]["reason"] == "needs a vendor contract"
    assert cli.run("retry", "--parent", "PROJ-100", "PROJ-4")[0] == 0
    assert "PROJ-4" not in repo.saved().tickets
    code, lines = cli.run("retry", "--parent", "PROJ-100", "PROJ-4")
    assert code == 1
    assert "PROJ-4 is not skipped, aborted or passed over in the flow of PROJ-100" in lines[-1]["message"]


def test_pass_records_the_keys_and_creates_the_flow(repo, cli):
    code, lines = cli.run("pass", "--parent", "PROJ-100", "PROJ-4", "PROJ-5", "--reason", "needs a decision")
    assert (code, lines) == (0, [{"command": "pass", "parent": "PROJ-100", "keys": ["PROJ-4", "PROJ-5"], "ok": True}])
    saved = repo.saved()
    assert {k: (v["by"], v["reason"]) for k, v in saved.seen.items()} == {"PROJ-4": ("passed", "needs a decision"), "PROJ-5": ("passed", "needs a decision")}
    assert (saved.tickets, saved.idle_reported) == ({}, True)
    assert not saved.lock_path.exists()
    cli.out.clear()
    code, lines = cli.run("status", "--parent", "PROJ-100")
    assert (code, lines[0]["new"], lines[0]["seen"]) == (0, False, saved.seen)


def test_pass_then_retry_makes_the_key_reportable_again(repo, cli):
    assert cli.run("pass", "--parent", "PROJ-100", "PROJ-4")[0] == 0
    assert cli.run("retry", "--parent", "PROJ-100", "PROJ-4")[0] == 0
    assert repo.saved().seen == {}


def test_pass_refuses_a_key_of_the_flow_and_saves_nothing(repo, cli):
    assert cli.run("skip", "--parent", "PROJ-100", "PROJ-4")[0] == 0
    before = flow_file(repo).read_text()
    cli.out.clear()
    code, lines = cli.run("pass", "--parent", "PROJ-100", "PROJ-5", "PROJ-4")
    assert (code, lines[0]["outcome"]) == (1, "error")
    assert "PROJ-4 is already in the flow of PROJ-100 (skipped)" in lines[0]["message"]
    assert flow_file(repo).read_text() == before


def test_pass_in_a_github_flow_takes_issue_keys_only(repo, cli):
    config = repo.tmp / ".claude" / "gated-dev-simple-workflow"
    config.mkdir(parents=True)
    (config / "config.json").write_text(json.dumps({"tracker": {"type": "github"}}))
    code, lines = cli.run("pass", "--parent", "milestone:v1", "GH-4", "PROJ-4")
    assert code == 1
    assert '"PROJ-4" is not a valid ticket key' in lines[0]["message"]
    assert not (repo.tmp / ".git" / "gated-dev").exists()


def test_wait_through_the_cli_exits_by_outcome(repo, cli):
    state = repo.state()
    repo.set_run("PROJ-1", "dev")
    repo.launched(state, "PROJ-1")
    state.save()
    repo.clock.events = [lambda: repo.set_run("PROJ-1", "done", pr=PR)]
    code, lines = cli.run("wait", "--parent", "PROJ-100", "--poll-seconds", "20")
    assert (code, lines[0]["outcome"], repo.clock.sleeps) == (0, "slot-free", [20])


def test_wait_error_exits_1_and_needs_a_flow(repo, cli):
    code, lines = cli.run("wait", "--parent", "PROJ-100")
    assert code == 1
    assert "no flow state" in lines[0]["message"]
    state = repo.state()
    state.save()
    state.path.write_text("garbage")
    code, lines = cli.run("wait", "--parent", "PROJ-100")
    assert (code, lines[-1]["outcome"]) == (1, "error")


def test_cli_moves_a_legacy_config_file_and_reports_it(repo, cli):
    (repo.tmp / ".claude").mkdir()
    (repo.tmp / ".claude" / "gated-dev.json").write_text('{"ticketsDir": "t"}')
    cli.run("wait", "--parent", "PROJ-100")
    assert any(re.search(r"moved .*gated-dev\.json to .*config\.json", line) for line in cli.err)
    assert not (repo.tmp / ".claude" / "gated-dev.json").exists()
    moved = json.loads((repo.tmp / ".claude" / "gated-dev-simple-workflow" / "config.json").read_text())
    assert (moved["ticketsDir"], moved["autoMerge"]) == ("t", False)


def test_flow_settings_come_from_the_config_and_flags_win(repo, cli):
    (repo.tmp / ".claude" / "gated-dev-simple-workflow").mkdir(parents=True)
    (repo.tmp / ".claude" / "gated-dev-simple-workflow" / "config.json").write_text("{}")
    settings = FlowCli(env={}, run=repo.git, gh_run=repo.gh, sleep=repo.clock.sleep, now=repo.clock.now, is_alive=bool, out=print, err=print)._settings
    assert settings({}, {}) == {"max": 1, "pollSeconds": 60, "staleHours": 3, "lostWatchMinutes": 10, "sourcePollSeconds": 300}
    assert settings({"flow": {"pollSeconds": 30, "max": 2}}, {"max": 4}) == {
        "max": 4, "pollSeconds": 30, "staleHours": 3, "lostWatchMinutes": 10, "sourcePollSeconds": 300,
    }  # fmt: skip


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        ([], "give a command"),
        (["bogus", "--parent", "PROJ-100"], "unknown command"),
        (["status"], "--parent is required"),
        (["status", "--parent"], "--parent needs a value"),
        (["status", "--parent", "PROJ-100", "--nope"], "unknown option --nope"),
        (["launch", "--parent", "PROJ-100"], "exactly one ticket key"),
        (["launch", "--parent", "PROJ-100", "A-1", "B-2"], "exactly one ticket key"),
        (["status", "--parent", "PROJ-100", "PROJ-1"], "takes no ticket key"),
        (["wait", "--parent", "PROJ-100", "--summary", "x"], "does not apply"),
        (["pass", "--parent", "PROJ-100"], "pass needs at least one ticket key"),
        (["pass", "PROJ-1"], "--parent is required"),
        (["pass", "--parent", "PROJ-100", "PROJ-1", "--dry-run"], "does not apply"),
        (["pass", "--parent", "PROJ-100", "PROJ-1", "--max", "2"], "does not apply"),
        (["skip", "--parent", "PROJ-100", "PROJ-1", "--dry-run"], "does not apply"),
        (["launch", "--parent", "PROJ-100", "PROJ-1", "--max", "0"], "max must be"),
        (["launch", "--parent", "PROJ-100", "PROJ-1", "--max", "1.5"], "max must be"),
        (["wait", "--parent", "PROJ-100", "--poll-seconds", "5"], "pollSeconds must be"),
        (["wait", "--parent", "PROJ-100", "--stale-hours", "abc"], "must be a number"),
        (["preflight", "--parent", "PROJ-100", "PROJ-1"], "takes no ticket key"),
        (["preflight", "--parent", "PROJ-100", "--max", "2"], "does not apply"),
        (["status", "--parent", "PROJ-100", "--result", "x"], "does not apply"),
        (["requirements", "--parent", "PROJ-100", "PROJ-1"], "takes no ticket key"),
        (["requirements", "--parent", "PROJ-100", "--watch"], "does not apply"),
        (["requirements", "--parent", "PROJ-100", "--tickets"], "--tickets needs a value"),
        (["collect", "--parent", "PROJ-100"], "collect needs at least one ticket key or --failed"),
        (["collect", "--parent", "PROJ-100", "PROJ-1", "--dry-run"], "does not apply"),
        (["answer", "--parent", "PROJ-100", "PROJ-1"], "answer needs at least one --item"),
        (["answer", "--parent", "PROJ-100", "--item", "needs seen"], "exactly one ticket key"),
        (["answer", "--parent", "PROJ-100", "PROJ-1", "PROJ-2", "--item", "needs seen"], "exactly one ticket key"),
        (["status", "--parent", "PROJ-100", "--item", "x"], "does not apply"),
        (["status", "--parent", "PROJ-100", "--refresh"], "does not apply"),
        (["preflight", "--parent", "PROJ-100", "--for", "PROJ-1"], "--for needs the results"),
    ],
)
def test_usage_errors_exit_2_with_a_clear_message(repo, cli, argv, message):
    code, lines = cli.run(*argv)
    assert code == 2
    assert lines[0]["outcome"] == "usage"
    assert message in lines[0]["message"]
    assert any("Usage: flow.py" in line for line in cli.err)
    assert not (repo.tmp / ".git" / "gated-dev").exists()


def test_invalid_keys_and_help(repo, cli):
    code, lines = cli.run("launch", "--parent", "PROJ-100", "bad key")
    assert (code, lines[0]["outcome"]) == (1, "error")
    assert "not a valid ticket key" in lines[0]["message"]
    code, lines = cli.run("status", "--parent", "../x")
    assert code == 1
    cli.out.clear()
    assert cli.run("--help")[0] == 0
    assert cli.out[0].startswith("Usage: flow.py ")


def test_transaction_holds_the_lock_while_loading_and_releases_it(repo):
    state = repo.state()
    state.add_launched("PROJ-1", summary="s", reason="r")
    state.save()
    fresh = repo.state()
    with fresh.transaction() as loaded:
        assert loaded is True
        assert fresh.lock_path.exists()
        assert "PROJ-1" in fresh.tickets
    assert not fresh.lock_path.exists()
    with pytest.raises(RuntimeError), fresh.transaction():
        raise RuntimeError
    assert not fresh.lock_path.exists()
