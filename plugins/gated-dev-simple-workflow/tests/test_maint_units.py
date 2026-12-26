"""MaintLog (the committed log) and MaintState (the local state)."""

import json
import os
import re
from datetime import timedelta

import pytest

from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.maint.maint_log import MaintLog
from gated_dev.maint.maint_state import MaintState
from gd_testkit.flow_clock import FlowClock

SHA = "0123456789abcdef0123456789abcdef01234567"
RETRO = {"n": 1, "at": "2026-11-22T09:00:00Z", "baseCommit": SHA, "tickets": ["PROJ-1", "PROJ-2"], "report": "retro/retro-1.md"}
CLAUDE_MD = {"at": "2026-11-23T09:00:00Z", "baseCommit": SHA[:7], "changed": ["CLAUDE.md"], "report": "claude-md/2026-11-23.md"}
SENT = {"slug": "plan/known-flag", "url": "https://github.com/acme/web/issues/7", "at": "2026-12-01T09:00:00Z"}


def make_log(data, source="origin/main:log.json") -> MaintLog:
    return MaintLog(json.dumps(data), source=source, kinds=MaintKinds())


# --- MaintLog -----------------------------------------------------------------


def test_no_file_is_an_empty_log():
    log = MaintLog(None, source="log.json", kinds=MaintKinds())
    assert log.entries("retro") == []
    assert log.last("claude-md") is None
    assert log.next_number("retro") == 1
    assert json.loads(log.text()) == {"version": 1}


def test_a_valid_log_round_trips_through_text():
    data = {"version": 1, "retro": [RETRO], "claudeMd": [CLAUDE_MD], "other": {"kept": True}}
    log = make_log(data)
    assert json.loads(log.text()) == data
    assert log.text().endswith("}\n")
    assert make_log(json.loads(log.text())).text() == log.text()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{not json", "not valid JSON"),
        ("[]", "must be a JSON object"),
        ('"x"', "must be a JSON object"),
        ("{}", "version must be 1"),
        ('{"version": 2}', "version must be 1"),
        ('{"version": true}', "version must be 1"),
        ('{"version": 1, "retro": {}}', '"retro" must be a list'),
        ('{"version": 1, "claudeMd": "x"}', '"claudeMd" must be a list'),
        ('{"version": 1, "retro": [1]}', "retro[0] must be an object"),
    ],
)
def test_an_invalid_log_raises_and_names_the_source(text, message):
    with pytest.raises(MaintError, match=f"^my-source: .*{re.escape(message)}"):
        MaintLog(text, source="my-source", kinds=MaintKinds())


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"at": None}, r"retro\[0\]\.at"),
        ({"at": 5}, r"retro\[0\]\.at"),
        ({"at": "yesterday"}, r"retro\[0\]\.at"),
        ({"baseCommit": None}, r"retro\[0\]\.baseCommit"),
        ({"baseCommit": "xyz"}, r"retro\[0\]\.baseCommit"),
        ({"baseCommit": "abc12"}, r"retro\[0\]\.baseCommit"),
        ({"report": None}, r"retro\[0\]\.report"),
        ({"report": "/abs/report.md"}, r"retro\[0\]\.report"),
        ({"report": "../report.md"}, r"retro\[0\]\.report"),
        ({"n": None}, r"retro\[0\]\.n"),
        ({"n": 0}, r"retro\[0\]\.n"),
        ({"n": True}, r"retro\[0\]\.n"),
        ({"n": "1"}, r"retro\[0\]\.n"),
        ({"tickets": None}, r"retro\[0\]\.tickets"),
        ({"tickets": "PROJ-1"}, r"retro\[0\]\.tickets"),
        ({"tickets": [1]}, r"retro\[0\]\.tickets"),
    ],
)
def test_an_entry_with_a_missing_or_wrong_field_raises(change, message):
    entry = {**RETRO, **change}
    with pytest.raises(MaintError, match=message):
        make_log({"version": 1, "retro": [entry]})


@pytest.mark.parametrize("field", ["at", "baseCommit", "report", "n", "tickets"])
def test_an_entry_missing_a_field_raises(field):
    entry = {key: value for key, value in RETRO.items() if key != field}
    with pytest.raises(MaintError, match=rf"retro\[0\]\.{field}"):
        make_log({"version": 1, "retro": [entry]})


def test_a_bootstrap_entry_has_only_the_common_fields():
    entry = {"at": "2026-11-24T09:00:00Z", "baseCommit": SHA, "report": "docs/workflow/bootstrap/report.md"}
    log = make_log({"version": 1, "retro": [RETRO], "bootstrap": [entry]})
    assert log.last("bootstrap") == entry
    with pytest.raises(MaintError, match=r"bootstrap\[0\]\.report"):
        make_log({"version": 1, "bootstrap": [{**entry, "report": "/abs/report.md"}]})
    with pytest.raises(MaintError, match='"bootstrap" must be a list'):
        make_log({"version": 1, "bootstrap": {}})


def test_a_claude_md_entry_needs_changed():
    entry = {key: value for key, value in CLAUDE_MD.items() if key != "changed"}
    with pytest.raises(MaintError, match=r"claudeMd\[0\]\.changed"):
        make_log({"version": 1, "claudeMd": [entry]})
    with pytest.raises(MaintError, match=r"claudeMd\[0\]\.changed"):
        make_log({"version": 1, "claudeMd": [{**CLAUDE_MD, "changed": [1]}]})


def test_next_number_is_the_highest_n_plus_one():
    log = make_log({"version": 1, "retro": [{**RETRO, "n": 2}, {**RETRO, "n": 5}, {**RETRO, "n": 3}]})
    assert log.next_number("retro") == 6
    assert log.next_number("claude-md") == 1


def test_append_then_last_returns_the_entry_and_text_holds_it():
    log = MaintLog(None, source="log.json", kinds=MaintKinds())
    log.append("retro", RETRO)
    log.append("retro", {**RETRO, "n": 2})
    log.append("claude-md", CLAUDE_MD)
    assert log.last("retro") == {**RETRO, "n": 2}
    assert [entry["n"] for entry in log.entries("retro")] == [1, 2]
    assert log.last("claude-md") == CLAUDE_MD
    assert log.next_number("retro") == 3
    assert json.loads(log.text()) == {"version": 1, "retro": [RETRO, {**RETRO, "n": 2}], "claudeMd": [CLAUDE_MD]}


def test_append_refuses_an_invalid_entry_and_leaves_the_log_alone():
    log = MaintLog(None, source="log.json", kinds=MaintKinds())
    with pytest.raises(MaintError, match=r"log.json: retro\[0\]\.n"):
        log.append("retro", {**RETRO, "n": 0})
    assert json.loads(log.text()) == {"version": 1}


def test_a_returned_entry_is_a_copy():
    log = make_log({"version": 1, "retro": [RETRO]})
    log.last("retro")["n"] = 99
    log.entries("retro")[0]["n"] = 98
    assert log.last("retro")["n"] == 1


def test_an_unknown_kind_raises():
    with pytest.raises(MaintError, match="unknown kind"):
        MaintLog(None, source="log.json", kinds=MaintKinds()).last("nope")


def test_a_kind_added_to_the_table_is_checked_with_the_common_fields_only():
    kinds = MaintKinds({**MaintKinds.TABLE, "demo": {**MaintKinds.TABLE["retro"], "configKey": "demo", "logKey": "demo", "modelKey": "demo"}})
    log = MaintLog(json.dumps({"version": 1, "demo": [{"at": "2026-11-22T09:00:00Z", "baseCommit": SHA, "report": "demo/1.md"}]}), source="s", kinds=kinds)
    assert log.last("demo")["report"] == "demo/1.md"
    with pytest.raises(MaintError, match=r"demo\[0\]\.at"):
        MaintLog(json.dumps({"version": 1, "demo": [{"baseCommit": SHA, "report": "x"}]}), source="s", kinds=kinds)


# --- MaintLog: the sent plugin feedback ---------------------------------------


def test_a_log_without_the_feedback_key_has_no_sent_notes():
    assert make_log({"version": 1, "retro": [RETRO]}).feedback() == []
    assert MaintLog(None, source="log.json", kinds=MaintKinds()).feedback() == []


def test_the_sent_notes_round_trip_and_the_kinds_do_not_see_them():
    data = {"version": 1, "retro": [RETRO], "pluginFeedback": [SENT]}
    log = make_log(data)
    assert log.feedback() == [SENT]
    assert json.loads(log.text()) == data
    assert log.next_number("retro") == 2
    assert log.last("claude-md") is None


def test_append_feedback_adds_at_the_end_and_feedback_returns_copies():
    log = MaintLog(None, source="log.json", kinds=MaintKinds())
    log.append_feedback(SENT)
    log.append_feedback({**SENT, "slug": "dev/test-first"})
    log.feedback()[0]["slug"] = "changed"
    assert [entry["slug"] for entry in log.feedback()] == ["plan/known-flag", "dev/test-first"]
    assert json.loads(log.text()) == {"version": 1, "pluginFeedback": [SENT, {**SENT, "slug": "dev/test-first"}]}


@pytest.mark.parametrize(
    ("entries", "message"),
    [
        ({}, '"pluginFeedback" must be a list'),
        (None, '"pluginFeedback" must be a list'),
        ([1], r"pluginFeedback\[0\] must be an object"),
        ([SENT, {**SENT, "slug": ""}], r"pluginFeedback\[1\]\.slug"),
        ([{**SENT, "slug": 5}], r"pluginFeedback\[0\]\.slug"),
        ([{key: value for key, value in SENT.items() if key != "slug"}], r"pluginFeedback\[0\]\.slug"),
        ([{**SENT, "url": ""}], r"pluginFeedback\[0\]\.url"),
        ([{**SENT, "url": None}], r"pluginFeedback\[0\]\.url"),
        ([{**SENT, "at": ""}], r"pluginFeedback\[0\]\.at"),
        ([{**SENT, "at": "yesterday"}], r"pluginFeedback\[0\]\.at"),
    ],
)
def test_an_invalid_feedback_entry_raises_and_names_the_source(entries, message):
    with pytest.raises(MaintError, match=f"^origin/main:log.json: .*{message}"):
        make_log({"version": 1, "pluginFeedback": entries})


def test_append_feedback_refuses_an_invalid_entry_and_leaves_the_log_alone():
    log = MaintLog(None, source="log.json", kinds=MaintKinds())
    with pytest.raises(MaintError, match=r"log.json: pluginFeedback\[0\]\.url"):
        log.append_feedback({**SENT, "url": ""})
    assert json.loads(log.text()) == {"version": 1}


# --- MaintState ---------------------------------------------------------------


def make_state(tmp_path, clock=None, is_alive=lambda pid: False) -> MaintState:
    clock = clock or FlowClock()
    return MaintState(directory=tmp_path / "maint", now=clock.now, is_alive=is_alive)


def test_a_new_state_has_nothing(tmp_path):
    state = make_state(tmp_path)
    assert state.load() is False
    assert state.kind("retro") == {"launch": None, "finished": None, "covered": None, "prUrl": None}
    assert state.running("retro") is None
    assert state.stale_launch("retro") is None
    assert state.path == tmp_path / "maint" / "state.json"
    assert state.lock_path == tmp_path / "maint" / "state.lock"


def test_a_launch_is_running_until_a_run_finishes(tmp_path):
    clock = FlowClock()
    state = make_state(tmp_path, clock)
    state.record_launch("retro", branch="maint/retro-1", worktree="/w/maint-retro-1", base_commit=SHA)
    assert state.running("retro") == {"launchedAt": "2026-11-22T09:00:00Z", "branch": "maint/retro-1", "worktree": "/w/maint-retro-1", "baseCommit": SHA}
    assert state.running("claude-md") is None
    clock.t += timedelta(minutes=30)
    state.record_finish("retro", outcome="delivered", base_commit=SHA)
    assert state.running("retro") is None
    assert state.kind("retro")["launch"]["branch"] == "maint/retro-1"  # kept for status
    clock.t += timedelta(minutes=5)
    state.record_launch("retro", branch="maint/retro-2", worktree="/w/maint-retro-2", base_commit=SHA)
    assert state.running("retro")["branch"] == "maint/retro-2"


def test_a_launch_older_than_48_hours_is_stale_and_not_running(tmp_path):
    clock = FlowClock()
    state = make_state(tmp_path, clock)
    state.record_launch("retro", branch="maint/retro-1", worktree="/w", base_commit=SHA)
    clock.t += timedelta(hours=47, minutes=59)
    assert state.running("retro") is not None
    assert state.stale_launch("retro") is None
    clock.t += timedelta(minutes=1)
    assert state.running("retro") is None
    assert state.stale_launch("retro")["branch"] == "maint/retro-1"
    clock.t += timedelta(hours=1)
    assert state.stale_launch("retro") is not None


def test_a_finished_launch_is_not_stale(tmp_path):
    clock = FlowClock()
    state = make_state(tmp_path, clock)
    state.record_launch("retro", branch="b", worktree="/w", base_commit=SHA)
    clock.t += timedelta(hours=1)
    state.record_finish("retro", outcome="failed", base_commit=SHA)
    clock.t += timedelta(days=5)
    assert state.stale_launch("retro") is None


def test_no_change_and_delivered_set_covered_and_failed_sets_only_finished(tmp_path):
    clock = FlowClock()
    state = make_state(tmp_path, clock)
    other = "f" * 40
    state.record_finish("claude-md", outcome="no-change", base_commit=SHA)
    assert state.kind("claude-md")["covered"] == {"finishedAt": "2026-11-22T09:00:00Z", "baseCommit": SHA}
    assert state.kind("claude-md")["finished"] == {"finishedAt": "2026-11-22T09:00:00Z", "baseCommit": SHA, "outcome": "no-change"}
    clock.t += timedelta(days=1)
    state.record_finish("claude-md", outcome="failed", base_commit=other)
    assert state.kind("claude-md")["finished"] == {"finishedAt": "2026-11-23T09:00:00Z", "baseCommit": other, "outcome": "failed"}
    assert state.kind("claude-md")["covered"] == {"finishedAt": "2026-11-22T09:00:00Z", "baseCommit": SHA}
    clock.t += timedelta(days=1)
    state.record_finish("claude-md", outcome="delivered", base_commit=other)
    assert state.kind("claude-md")["covered"] == {"finishedAt": "2026-11-24T09:00:00Z", "baseCommit": other}


def test_set_pr_stores_the_url_and_a_new_launch_clears_it(tmp_path):
    state = make_state(tmp_path)
    state.set_pr("retro", "https://example.com/acme/my-app/pull/7")
    assert state.kind("retro")["prUrl"] == "https://example.com/acme/my-app/pull/7"
    state.record_launch("retro", branch="b", worktree="/w", base_commit=SHA)
    assert state.kind("retro")["prUrl"] is None


def test_an_unknown_outcome_raises_and_changes_nothing(tmp_path):
    state = make_state(tmp_path)
    with pytest.raises(MaintError, match="unknown outcome 'done'"):
        state.record_finish("retro", outcome="done", base_commit=SHA)
    assert state.kind("retro")["finished"] is None


def test_save_and_load_round_trip_without_a_temp_file(tmp_path):
    state = make_state(tmp_path)
    state.record_launch("retro", branch="maint/retro-1", worktree="/w", base_commit=SHA)
    state.set_pr("retro", "https://example.com/acme/my-app/pull/7")
    state.record_finish("retro", outcome="delivered", base_commit=SHA)
    state.save()
    assert sorted(p.name for p in state.path.parent.iterdir()) == ["state.json"]
    saved = json.loads(state.path.read_text())
    assert saved["version"] == 1
    assert saved["updatedAt"] == "2026-11-22T09:00:00Z"
    assert set(saved["kinds"]) == {"retro"}
    again = make_state(tmp_path)
    assert again.load() is True
    assert again.kind("retro") == state.kind("retro")


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        "[]",
        '{"version": 2, "kinds": {}}',
        '{"kinds": {}}',
        '{"version": 1, "kinds": []}',
        '{"version": 1, "kinds": {"retro": 5}}',
        '{"version": 1, "kinds": {"retro": {"launch": {"launchedAt": "2026-11-22T09:00:00Z"}}}}',
        '{"version": 1, "kinds": {"retro": {"launch": {"launchedAt": "soon", "branch": "b", "worktree": "w", "baseCommit": "c"}}}}',
        '{"version": 1, "kinds": {"retro": {"prUrl": 5}}}',
    ],
)
def test_an_unreadable_or_invalid_state_raises(tmp_path, content):
    state = make_state(tmp_path)
    state.path.parent.mkdir(parents=True)
    state.path.write_text(content)
    with pytest.raises(MaintError, match=r"state\.json"):
        state.load()


def test_transaction_takes_the_lock_loads_and_releases(tmp_path):
    state = make_state(tmp_path)
    state.record_launch("retro", branch="b", worktree="/w", base_commit=SHA)
    state.save()
    other = make_state(tmp_path)
    with other.transaction() as loaded:
        assert loaded is True
        assert other.lock_path.read_text().strip() == str(os.getpid())
        assert other.kind("retro")["launch"]["branch"] == "b"
    assert not other.lock_path.exists()


def test_transaction_on_a_new_state_yields_false(tmp_path):
    state = make_state(tmp_path)
    with state.transaction() as loaded:
        assert loaded is False


def test_a_live_lock_holder_is_refused(tmp_path):
    state = make_state(tmp_path, is_alive=lambda pid: pid == 4242)
    state.lock_path.parent.mkdir(parents=True)
    state.lock_path.write_text("4242\n")
    with pytest.raises(MaintError, match=r"another maintenance command is changing the state \(pid 4242, .*state\.lock\)"), state.transaction():
        pass
    assert state.lock_path.read_text().strip() == "4242"


def test_the_lock_of_a_dead_pid_is_taken_over_and_released(tmp_path):
    state = make_state(tmp_path)
    state.lock_path.parent.mkdir(parents=True)
    state.lock_path.write_text("999\n")
    with state.transaction():
        assert state.lock_path.read_text().strip() == str(os.getpid())
    assert not state.lock_path.exists()
