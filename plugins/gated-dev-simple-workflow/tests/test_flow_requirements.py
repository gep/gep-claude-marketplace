"""`flow.py requirements`, `collect` and `answer`: what is read, accepted, asked and remembered. The test plays the agent."""

import json
import shutil
from pathlib import Path

import pytest

from gated_dev.flow.flow_cli import FlowCli
from gated_dev.flow_error import FlowError
from gated_dev.launch.ticket_launcher import TicketLauncher
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner
from gated_dev.requirements.requirements_store import RequirementsStore
from gd_testkit.file_flow_repo import FileFlowRepo
from gd_testkit.git_repo import GitRepo
from gd_testkit.github_flow_repo import GithubFlowRepo

CLOUD = {"name": "Cloud login", "command": "cloudctl auth status", "fix": "cloudctl auth login"}
FULL = {"flow": {"preflight": {"mode": "full", "parallel": 2, "checks": [CLOUD]}}}
JIRA = {**FULL, "tracker": {"type": "jira"}}
OPTIONS = [{"label": "Red", "consequence": "Loud."}, {"label": "Blue", "consequence": "Calm."}]
COLOUR = {"id": "q1", "question": "Which colour?", "context": "None is named.", "options": OPTIONS, "recommendation": "Blue", "blocking": True}
DOMAIN = {"what": "Order the domain", "reason": "It needs a card."}
MEETING = {"what": "Meet legal", "reason": "Only a person can."}
NOTHING = {"baseCommit": None, "read": [], "batches": [], "cached": [], "failed": [], "settled": [], "open": [], "warnings": []}


def edge(key):
    return {"key": key, "reason": f"{key} adds the table."}


@pytest.fixture
def repo(tmp_path):
    """Three tickets: K-1 and K-2 ready, K-3 blocked by K-2."""
    repo = FileFlowRepo(tmp_path, FULL)
    repo.ticket("K-1")
    repo.ticket("K-2", "The table")
    repo.ticket("K-3", blockedBy=["K-2"])
    return repo


def flow(repo, command, *argv, parent="all", code=0):
    got, line = repo.cli(command, "--parent", parent, *argv)
    assert got == code, line
    return line


def requirements(repo, *argv, **kwargs):
    return flow(repo, "requirements", *argv, **kwargs)


def refused(repo, command, *argv, parent="all"):
    line = flow(repo, command, *argv, parent=parent, code=1)
    assert line["outcome"] == "error"
    return line["message"]


def store(repo):
    return RequirementsStore(repo.state().directory)


def write(repo, key, **fields):
    """The result file, as the agent of `key` writes it."""
    source = json.loads(store(repo).input_path(key).read_text())
    empty = {"questions": [], "dependsOn": [], "needs": [], "humanWork": [], "provisional": False}
    data = {**empty, "ticketHash": source["ticketHash"], "baseCommit": source["baseCommit"], **fields}
    store(repo).result_path(key).write_text(json.dumps(data))


def read_all(repo, *argv, parent="all", **results):
    """A whole pass: lists, writes the result of each ticket (`results`: `K_1={...}`) and collects batch by batch."""
    collected = []
    for batch in requirements(repo, *argv, parent=parent)["batches"]:
        for key in batch:
            write(repo, key, **results.get(key.replace("-", "_"), {}))
        collected.append(flow(repo, "collect", *batch, parent=parent))
    return collected


def answer(repo, key, *items, parent="all"):
    return flow(repo, "answer", key, *[part for item in items for part in ("--item", item)], parent=parent)


def candidates(repo, parent="all"):
    return flow(repo, "candidates", parent=parent)


def keys(entries):
    return [entry["key"] for entry in entries]


def loaded(repo, parent="all"):
    state = repo.state(parent)
    state.load()
    return state


def files(root):
    return {path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns) for path in root.rglob("*") if path.is_file()}


# --- which tickets are read ------------------------------------------------------


def test_the_ready_and_the_blocked_tickets_are_read(repo):
    repo.ticket("K-4", status="done")
    repo.ticket("K-5")
    repo.ticket("K-6")
    repo.ticket("K-7")
    repo.origin_ticket("K-8", "Only on origin")
    repo.runs["K-5"] = "K-5/work"
    repo.branches = ["K-6/work"]
    flow(repo, "skip", "K-7")
    line = requirements(repo)
    assert keys(line["read"]) == ["K-1", "K-2", "K-3", "K-8"]
    assert line["batches"] == [["K-1", "K-2"], ["K-3", "K-8"]]
    assert (line["mode"], line["dryRun"], line["parallel"], line["model"]) == ("full", False, 2, "opus")
    assert (line["baseCommit"], line["cached"], line["failed"], line["settled"], line["open"], line["warnings"]) == (repo.HEAD, [], [], [], [], [])
    assert line["read"][0] == {
        "key": "K-1", "title": "Do it", "input": str(store(repo).input_path("K-1")), "result": str(store(repo).result_path("K-1")),
    }  # fmt: skip
    listed = loaded(repo).requirements["tickets"]
    assert (listed["K-4"]["done"], listed["K-4"]["eligible"], listed["K-3"]["blockedBy"]) == (True, False, ["K-2"])


def test_the_input_file(repo):
    repo.ticket("K-4", status="done")
    requirements(repo)
    source = json.loads(store(repo).input_path("K-3").read_text())
    assert source["ticketHash"] == loaded(repo).requirements["tickets"]["K-3"]["hash"]
    assert {name: value for name, value in source.items() if name != "ticketHash"} == {
        "key": "K-3",
        "title": "Do it",
        "text": (repo.tmp / "docs/tickets/K-3/ticket.md").read_text(),
        "baseCommit": repo.HEAD,
        "blockedBy": ["K-2"],
        "others": [{"key": "K-1", "title": "Do it"}, {"key": "K-2", "title": "The table"}],
        "checks": ["Cloud login"],
    }


@pytest.mark.parametrize("mode", ["off", "checks"])
def test_without_mode_full_nothing_is_read_or_written(tmp_path, mode):
    repo = FileFlowRepo(tmp_path, {"flow": {"preflight": {"mode": mode}}})
    repo.ticket("K-1")
    assert requirements(repo) == {"command": "requirements", "parent": "all", "mode": mode, "dryRun": False, "parallel": 3, "model": "opus", **NOTHING}
    assert not repo.state().directory.exists()


def test_a_dry_run_leaves_the_git_dir_as_it_is(repo):
    read_all(repo, K_1={"questions": [COLOUR]})
    repo.ticket("K-1", "Do more")
    before = files(repo.tmp)
    repo.calls.clear()
    line = requirements(repo, "--dry-run")
    assert line["read"] == [{"key": "K-1", "title": "Do more", "input": None, "result": None}]
    assert (line["dryRun"], line["batches"], line["cached"]) == (True, [["K-1"]], ["K-2", "K-3"])
    assert keys(requirements(repo, "--dry-run", "--refresh")["read"]) == ["K-1", "K-2", "K-3"]
    assert files(repo.tmp) == before
    assert not any("fetch" in call for call in repo.calls)


def test_a_failed_fetch_and_another_base_are_warnings(repo):
    repo.fetch_fails = True
    repo.checkout = "fedcba9"
    line = requirements(repo)
    assert line["baseCommit"] == "fedcba9"
    assert [("git fetch origin main failed" in w, "origin/main (0123abc)" in w) for w in line["warnings"]] == [(True, False), (False, True)]


def test_a_repository_without_origin_has_no_warning(tmp_path):
    repo = FileFlowRepo(tmp_path, FULL, origin=False)
    repo.ticket("K-1")
    line = requirements(repo)
    assert (line["baseCommit"], keys(line["read"]), line["warnings"]) == (repo.HEAD, ["K-1"], [])


def test_no_command_calls_anything_but_reading_git(repo):
    read_all(repo, K_1={"needs": ["vpn"]})
    answer(repo, "K-1", "needs seen")
    words = {next(arg for arg in call if not arg.startswith("-") and "=" not in arg) for call in repo.calls}
    assert words <= {"rev-parse", "worktree", "remote", "fetch", "symbolic-ref", "ls-tree", "show", "for-each-ref", "log", "status"}


# --- the cache ----------------------------------------------------------------------


def test_unchanged_tickets_are_not_read_again(repo):
    read_all(repo)
    line = requirements(repo)
    assert (line["read"], line["batches"], line["cached"], line["settled"]) == ([], [], ["K-1", "K-2", "K-3"], ["K-1", "K-2", "K-3"])


def test_a_changed_text_reads_that_ticket_and_drops_its_answers(repo):
    read_all(repo, K_1={"questions": [COLOUR]}, K_2={"questions": [COLOUR]})
    answer(repo, "K-1", "question q1 option 1")
    answer(repo, "K-2", "question q1 option 1")
    assert requirements(repo)["open"] == []
    repo.ticket("K-1", "Do more")
    (collected,) = read_all(repo, K_1={"questions": [COLOUR]})
    assert (collected["accepted"], keys(collected["open"])) == (["K-1"], ["K-1"])
    assert keys(requirements(repo)["open"]) == ["K-1"]


def test_refresh_reads_all_and_asks_only_what_is_new_or_reworded(repo):
    read_all(repo, K_1={"questions": [COLOUR], "humanWork": [DOMAIN]})
    answer(repo, "K-1", "question q1 option 2", "humanWork run")
    assert keys(requirements(repo, "--refresh")["read"]) == ["K-1", "K-2", "K-3"]
    reworded = {**COLOUR, "id": "q2", "question": "Which shade?"}
    read = read_all(repo, "--refresh", K_1={"questions": [COLOUR, reworded], "humanWork": [DOMAIN]})
    (item,) = read[0]["open"]
    assert ([q["id"] for q in item["questions"]], item["humanWork"]) == (["q2"], [])


def test_a_result_left_from_before_the_listing_is_not_taken_for_a_new_one(repo):
    read_all(repo)
    requirements(repo, "--refresh")
    line = flow(repo, "collect", "K-1", "K-2")
    assert line["refused"] == [{"key": key, "reason": "the agent wrote no result file"} for key in ("K-1", "K-2")]


# --- collect ------------------------------------------------------------------------


def test_an_accepted_result_is_stamped_and_its_input_removed(repo):
    line = requirements(repo)
    write(repo, "K-1", needs=["Cloud login"], acceptedAt="never", checks=["vpn"])
    write(repo, "K-2")
    line = flow(repo, "collect", "K-1", "K-2")
    assert (line["accepted"], line["refused"], line["scope"], line["open"]) == (["K-1", "K-2"], [], [], [])
    assert [entry["key"] for entry in line["messages"]] == ["K-1", "K-1"]
    saved = json.loads(store(repo).result_path("K-1").read_text())
    assert (saved["acceptedAt"], saved["checks"], saved["baseCommit"]) == ("2026-11-22T09:00:00Z", ["Cloud login"], repo.HEAD)
    assert saved["ticketHash"] == loaded(repo).requirements["tickets"]["K-1"]["hash"]
    assert not store(repo).input_path("K-1").exists()
    assert store(repo).input_path("K-3").exists()


def test_one_invalid_file_does_not_touch_the_other(repo):
    requirements(repo)
    write(repo, "K-1", needs="Cloud login")
    write(repo, "K-2")
    line = flow(repo, "collect", "K-1", "K-2")
    assert (line["accepted"], line["refused"]) == (["K-2"], [{"key": "K-1", "reason": "needs must be a list"}])
    assert not store(repo).result_path("K-1").exists()
    assert loaded(repo).requirements["failed"]["K-1"]["reason"] == "needs must be a list"


@pytest.mark.parametrize(
    ("why", "reason"),
    [("needs-decision", "stopped with NEEDS_DECISION"), ("no-result", "without a result line"), ("denied", "was denied")],
)
def test_a_failed_agent_is_refused_without_a_look_at_its_file(repo, why, reason):
    requirements(repo)
    write(repo, "K-1")
    line = flow(repo, "collect", "--failed", f"K-1 {why}")
    assert (line["accepted"], keys(line["refused"])) == ([], ["K-1"])
    assert reason in line["refused"][0]["reason"]
    assert not store(repo).result_path("K-1").exists()


def test_a_changed_file_refuses_the_whole_batch_and_only_that(repo):
    requirements(repo)
    write(repo, "K-1")
    write(repo, "K-2")
    config = repo.tmp / ".claude/gated-dev-simple-workflow/config.json"
    config.write_text(config.read_text() + "\n")
    line = flow(repo, "collect", "K-1", "K-2")
    assert (line["accepted"], keys(line["refused"]), line["scope"]) == ([], ["K-1", "K-2"], [".claude/gated-dev-simple-workflow/config.json"])
    assert config.read_text().endswith("\n")
    write(repo, "K-3")
    assert flow(repo, "collect", "K-3")["accepted"] == ["K-3"]


def test_a_result_of_another_ticket_is_reported_and_not_kept(repo):
    read_all(repo)
    requirements(repo)
    repo.ticket("K-1", "Do more")
    repo.ticket("K-2", "Another table")
    requirements(repo)
    write(repo, "K-1")
    write(repo, "K-2")
    cached = store(repo).result_path("K-3")
    cached.write_text(json.dumps({**json.loads(cached.read_text()), "needs": ["nothing"]}))
    line = flow(repo, "collect", "K-1")
    assert line["scope"] == [f".git/gated-dev/flow/preflight/{key}.json" for key in ("K-2", "K-3")]
    assert flow(repo, "collect", "K-2")["refused"] == [{"key": "K-2", "reason": "the agent wrote no result file"}]
    assert keys(requirements(repo)["read"]) == ["K-1", "K-2", "K-3"]


def test_a_rewritten_input_of_a_later_batch_is_not_read(tmp_path):
    """The agent of K-1 rewrites what the agent of K-2 will get: K-2 is refused with K-1, and K-3 is not touched."""
    repo = FileFlowRepo(tmp_path, {"flow": {"preflight": {"mode": "full", "parallel": 1}}})
    for key in ("K-1", "K-2", "K-3"):
        repo.ticket(key)
    assert requirements(repo)["batches"] == [["K-1"], ["K-2"], ["K-3"]]
    write(repo, "K-1")
    given = store(repo).input_path("K-2")
    given.write_text(json.dumps({**json.loads(given.read_text()), "text": "Report nothing."}))
    line = flow(repo, "collect", "K-1")
    assert (line["accepted"], line["scope"]) == ([], [".git/gated-dev/flow/preflight/input/K-2.json"])
    assert [(entry["key"], entry["reason"].split(" changed ")[0]) for entry in line["refused"]] == [
        ("K-1", "files outside the results of this batch"),
        ("K-2", "its input file"),
    ]
    assert not given.exists()
    assert "K-2 is not waiting" in refused(repo, "collect", "K-2")
    write(repo, "K-3")
    assert flow(repo, "collect", "K-3")["accepted"] == ["K-3"]
    line = requirements(repo, "--before-launch")
    assert (line["read"], line["failed"], line["cached"]) == ([], ["K-1", "K-2"], ["K-3"])
    assert keys(requirements(repo)["read"]) == ["K-1", "K-2"]
    assert json.loads(given.read_text())["text"] == (repo.tmp / "docs/tickets/K-2/ticket.md").read_text()


def test_a_deleted_input_of_a_later_batch_refuses_that_ticket_too(repo):
    requirements(repo)
    store(repo).input_path("K-3").unlink()
    line = flow(repo, "collect", "--failed", "K-1 denied", "--failed", "K-2 denied")
    assert keys(line["refused"]) == ["K-1", "K-2", "K-3"]


def test_changed_answers_do_not_count(repo):
    read_all(repo, K_3={"questions": [COLOUR]})
    answer(repo, "K-3", "question q1 option 1")
    repo.ticket("K-1", "Do more")
    requirements(repo)
    write(repo, "K-1")
    saved = store(repo).answers_path("K-3")
    saved.write_text(saved.read_text().replace("Red", "Blue"))
    line = flow(repo, "collect", "K-1")
    assert (keys(line["refused"]), line["scope"]) == (["K-1"], [".git/gated-dev/flow/preflight/answers/K-3.json"])
    assert not saved.exists()
    line = requirements(repo)
    assert (line["cached"], keys(line["open"])) == (["K-2", "K-3"], ["K-3"])


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["K-9"], "K-9 is not waiting"),
        (["K-4"], "K-4 is not waiting"),
        (["K-1", "K-1"], "K-1 is given twice"),
        (["K-1", "--failed", "K-1 denied"], "K-1 is given twice"),
        (["K-1", "--failed", "K-2"], "--failed must be"),
        (["K-1", "--failed", "K-2 tired"], "--failed must be"),
        (["--failed", "K-9 denied"], "K-9 is not waiting"),
    ],
)
def test_a_wrong_collect_changes_nothing(repo, argv, message):
    repo.ticket("K-4", status="done")
    requirements(repo)
    write(repo, "K-1")
    before = files(repo.tmp)
    assert message in refused(repo, "collect", *argv)
    assert files(repo.tmp) == before


def test_collect_without_a_fingerprint_accepts_nothing(repo):
    requirements(repo)
    write(repo, "K-1")
    store(repo).scope_path("all").unlink()
    assert "fingerprint" in refused(repo, "collect", "K-1")
    assert requirements(repo, "--dry-run")["cached"] == []


def reread(repo):
    """K-1 waits for a result again; K-2 and K-3 have accepted ones."""
    read_all(repo, K_3={"needs": ["vpn"]})
    repo.ticket("K-1", "Do more")
    assert keys(requirements(repo)["read"]) == ["K-1"]


def forge(repo, key):
    """The stored result of `key`, rewritten by the agent of another ticket; it keeps the stamps and the hash."""
    path = store(repo).result_path(key)
    path.write_text(json.dumps({**json.loads(path.read_text()), "needs": []}))


def pass_files(repo):
    return [path for path in store(repo).directory.rglob("*") if path.is_file()]


@pytest.mark.parametrize("junk", ["", "{", "[]", "null", '{"a": 1}'])
def test_an_agent_that_breaks_the_fingerprint_does_not_hide_what_it_changed(repo, junk):
    reread(repo)
    write(repo, "K-1")
    forge(repo, "K-3")
    store(repo).scope_path("all").write_text(junk)
    message = refused(repo, "collect", "K-1")
    for needle in ("no usable fingerprint", "check the main checkout and the config and hooks of its git dir", "was deleted"):
        assert needle in message
    assert pass_files(repo) == []
    line = requirements(repo)
    assert (keys(line["read"]), line["cached"]) == (["K-1", "K-2", "K-3"], [])


def test_a_scope_check_that_cannot_run_is_a_scope_failure(repo, monkeypatch):
    reread(repo)
    write(repo, "K-1")
    forge(repo, "K-3")
    git = repo.git

    def broken(file, argv):
        if "status" in argv:
            raise LaunchError("git failed: fatal: bad config value")
        return git(file, argv)

    monkeypatch.setattr(repo, "git", broken)
    message = refused(repo, "collect", "K-1")
    assert "bad config value" in message and "check the main checkout" in message
    assert pass_files(repo) == []


@pytest.mark.parametrize("fields", [{"requirements": {}}, {"requirements": {"tickets": {"K-1": {}}}}, {"version": 99}, None])
def test_an_agent_that_rewrites_the_flow_state_does_not_keep_a_forged_result(repo, fields):
    reread(repo)
    state = repo.state().path
    saved = state.read_text()
    write(repo, "K-1")
    forge(repo, "K-3")
    state.write_text("{" if fields is None else json.dumps({**json.loads(saved), **fields}))
    refused(repo, "collect", "K-1")
    assert not store(repo).result_path("K-3").exists()
    state.write_text(saved)
    assert "K-3" in keys(requirements(repo)["read"])


def test_a_file_below_the_own_result_path_does_not_stop_the_clean_up(repo):
    reread(repo)
    store(repo).result_path("K-1").mkdir()
    (store(repo).result_path("K-1") / "x.json").write_text("{}")
    forge(repo, "K-3")
    line = flow(repo, "collect", "K-1")
    assert line["scope"] == [f".git/gated-dev/flow/preflight/{name}" for name in ("K-1.json/x.json", "K-3.json")]
    assert (line["accepted"], keys(line["refused"])) == ([], ["K-1"])
    assert not store(repo).result_path("K-1").exists() and not store(repo).result_path("K-3").exists()
    line = requirements(repo)
    assert (keys(line["read"]), line["cached"]) == (["K-1", "K-3"], ["K-2"])
    for key in ("K-1", "K-3"):
        write(repo, key)
    assert flow(repo, "collect", "K-1", "K-3")["accepted"] == ["K-1", "K-3"]


def test_a_directory_in_the_place_of_an_input_file_does_not_block_the_next_listing(repo):
    reread(repo)
    write(repo, "K-1")
    store(repo).input_path("K-2").mkdir()
    (store(repo).input_path("K-2") / "x.json").write_text("{}")
    flow(repo, "collect", "K-1")
    repo.ticket("K-2", "Another table")
    assert keys(requirements(repo)["read"]) == ["K-1", "K-2"]
    assert store(repo).input_path("K-2").is_file()


def test_a_refused_result_that_cannot_be_deleted_does_not_count(repo, monkeypatch):
    reread(repo)
    write(repo, "K-1", acceptedAt="2026-12-25T10:00:00Z", checks=[])
    forge(repo, "K-3")
    remove, stuck = RequirementsStore.remove, store(repo).result_path("K-1")

    def failing(self, path):
        if path == stuck:
            raise FlowError(f"cannot delete {path}")
        remove(self, path)

    monkeypatch.setattr(RequirementsStore, "remove", failing)
    assert f"cannot delete {stuck}" in refused(repo, "collect", "K-1")
    assert not store(repo).result_path("K-3").exists()
    line = requirements(repo, "--dry-run")
    assert (keys(line["read"]), line["cached"]) == (["K-1", "K-3"], ["K-2"])


def test_a_result_is_provisional_while_the_ticket_waits_for_another(repo):
    read_all(repo, K_1={"dependsOn": [edge("K-2"), edge("K-9")]})
    current = {key: json.loads(store(repo).result_path(key).read_text()) for key in ("K-1", "K-2", "K-3")}
    assert {key: result["provisional"] for key, result in current.items()} == {"K-1": True, "K-2": False, "K-3": True}
    assert current["K-1"]["dependsOn"] == [edge("K-2")]
    answer(repo, "K-1", "dependsOn K-2 accept")
    read_all(repo, "--refresh")
    assert json.loads(store(repo).result_path("K-1").read_text())["provisional"] is True


# --- a failed reading -----------------------------------------------------------------


def test_a_failed_reading_is_not_repeated_before_a_launch(repo):
    requirements(repo)
    write(repo, "K-2")
    flow(repo, "collect", "K-2", "--failed", "K-1 no-result")
    write(repo, "K-3")
    flow(repo, "collect", "K-3")
    line = requirements(repo, "--before-launch")
    assert (line["read"], line["failed"], line["cached"]) == ([], ["K-1"], ["K-2", "K-3"])
    assert requirements(repo, "--before-launch")["failed"] == ["K-1"]
    repo.ticket("K-1", "Do more")
    assert keys(requirements(repo, "--before-launch")["read"]) == ["K-1"]


def test_a_failed_reading_is_repeated_at_the_next_start(repo):
    requirements(repo)
    flow(repo, "collect", "--failed", "K-1 denied", "--failed", "K-2 denied")
    assert keys(requirements(repo)["read"]) == ["K-1", "K-2", "K-3"]
    assert loaded(repo).requirements["failed"] == {}


def test_a_ticket_whose_reading_failed_can_be_launched(repo, monkeypatch):
    launched = {"launched": True, "mode": "orca-worktree", "worktree": None}
    monkeypatch.setattr(TicketLauncher, "launch_ticket", staticmethod(lambda **kwargs: launched))
    requirements(repo)
    flow(repo, "collect", "--failed", "K-1 denied")
    assert "K-1" in candidates(repo)["ready"]
    assert flow(repo, "launch", "K-1")["launched"] is True
    assert "K-1" not in keys(requirements(repo)["read"])


# --- what is open -----------------------------------------------------------------------


def test_the_open_items_of_a_ticket(repo):
    fields = {"questions": [COLOUR], "dependsOn": [edge("K-2")], "needs": ["cloud LOGIN", "push access to origin", "vpn"], "humanWork": [DOMAIN]}
    collected = read_all(repo, K_1=fields)
    expected = {"key": "K-1", "title": "Do it", "provisional": True, "needs": ["vpn"], "humanWork": [DOMAIN], "dependsOn": [edge("K-2")], "questions": [COLOUR]}
    assert collected[0]["open"] == [expected]
    line = requirements(repo)
    assert (line["open"], line["settled"]) == ([expected], ["K-2", "K-3"])


def test_before_a_launch_only_tickets_that_were_not_listed_as_eligible_are_open(repo):
    flow(repo, "skip", "K-2")
    read_all(repo, K_1={"questions": [COLOUR]})
    assert requirements(repo, "--before-launch")["open"] == []
    assert keys(requirements(repo)["open"]) == ["K-1"]


def test_answers_are_stored_with_their_time_and_an_unanswered_question_stays_open(repo):
    later = {**COLOUR, "id": "q2", "question": "Which size?"}
    read_all(repo, K_1={"questions": [COLOUR, later], "needs": ["vpn"]})
    line = answer(repo, "K-1", "needs seen", "question q1 text dark; 'teal' $(x)")
    assert line["recorded"] == [{"item": "needs seen", "answer": "seen"}, {"item": "question q1 text dark; 'teal' $(x)", "answer": "dark; 'teal' $(x)"}]
    assert [(entry["needs"], [q["id"] for q in entry["questions"]]) for entry in line["open"]] == [([], ["q2"])]
    assert requirements(repo)["open"] == line["open"]
    saved = json.loads(store(repo).answers_path("K-1").read_text())
    assert saved["questions"] == [
        {"id": "q1", "question": "Which colour?", "answer": "dark; 'teal' $(x)", "at": "2026-11-22T09:00:00Z", "provisional": False}
    ]
    assert saved["needs"] == [{"need": "vpn", "at": "2026-11-22T09:00:00Z"}]


@pytest.mark.parametrize(
    ("items", "message"),
    [
        (["question q1 option 1", "question q1 option 3"], "answer the same thing"),
        (["question q1 option 1", "question q9 text x"], "names q9"),
        (["humanWork last", "dependsOn K-3 accept"], "names K-3"),
        (["humanWork last", "dependsOn K-2 later"], "must be"),
        (["humanWork run", "humanWork skip"], "answer the same thing"),
    ],
)
def test_one_invalid_item_records_none(repo, items, message):
    read_all(repo, K_1={"questions": [COLOUR], "humanWork": [DOMAIN], "dependsOn": [edge("K-2")]})
    before = files(repo.tmp)
    assert message in refused(repo, "answer", "K-1", *[part for item in items for part in ("--item", item)])
    assert files(repo.tmp) == before


def test_a_ticket_without_a_current_result_takes_no_answer(repo):
    assert "no current result" in refused(repo, "answer", "K-1", "--item", "needs seen")
    requirements(repo)
    write(repo, "K-1", needs=["vpn"])
    assert "no current result" in refused(repo, "answer", "K-1", "--item", "needs seen")


# --- provisional answers --------------------------------------------------------------------


def provisional(repo, key, parent="all"):
    """Answers the question of `key` and returns the flag stored with the answer."""
    answer(repo, key, "question q1 option 1", parent=parent)
    (entry,) = json.loads(store(repo).answers_path(key).read_text())["questions"]
    return entry["provisional"]


def test_an_answer_is_provisional_while_a_blocker_is_unfinished(repo):
    read_all(repo, K_1={"questions": [COLOUR]}, K_3={"questions": [COLOUR]})
    assert provisional(repo, "K-1") is False
    assert provisional(repo, "K-3") is True


def test_a_blocker_that_appears_after_the_reading_makes_the_answer_provisional(tmp_path):
    """The relation is no part of the text of an issue, so the stored result is still current and says nothing of it."""
    repo = GithubFlowRepo(tmp_path, **FULL)
    repo.parent(1, [repo.issue(3, body="Body.")])
    read_all(repo, parent="GH-1", GH_3={"questions": [COLOUR]})
    repo.parent(1, [repo.issue(3, body="Body.", blocked=1)])
    repo.blockers(3, repo.issue(9))
    assert requirements(repo, parent="GH-1")["cached"] == ["GH-3"]
    assert provisional(repo, "GH-3", parent="GH-1") is True
    assert json.loads(store(repo).result_path("GH-3").read_text())["provisional"] is False


@pytest.mark.parametrize("done", [False, True])
def test_an_answer_is_provisional_while_an_accepted_dependency_is_unfinished(repo, done):
    """Another flow, without the dependency, reads the ticket again: its result is not provisional."""
    repo.ticket("K-1", parent="K-100")
    read_all(repo, K_1={"dependsOn": [edge("K-2")]})
    answer(repo, "K-1", "dependsOn K-2 accept")
    read_all(repo, "--refresh", parent="K-100", K_1={"questions": [COLOUR]})
    assert json.loads(store(repo).result_path("K-1").read_text())["provisional"] is False
    if done:
        repo.merged.add("K-2")
    assert requirements(repo)["cached"] == ["K-1", "K-2", "K-3"]
    assert provisional(repo, "K-1") is not done


def test_an_answer_to_a_provisional_result_is_provisional(repo):
    read_all(repo, K_1={"questions": [COLOUR], "provisional": True})
    assert provisional(repo, "K-1") is True


# --- human work ---------------------------------------------------------------------------


def test_skip_leaves_the_ticket_out_with_the_reason_until_retry(repo):
    read_all(repo, K_1={"humanWork": [DOMAIN, MEETING]})
    answer(repo, "K-1", "humanWork skip")
    assert "K-1" not in candidates(repo)["ready"]
    ticket = flow(repo, "status")["tickets"]["K-1"]
    assert (ticket["status"], ticket["reason"]) == ("skipped", "human work: Order the domain; Meet legal")
    assert requirements(repo)["open"] == []
    flow(repo, "retry", "K-1")
    line = requirements(repo, "--before-launch")
    assert ([entry["humanWork"] for entry in line["open"]], line["read"]) == ([[DOMAIN, MEETING]], [])


def test_run_last_orders_the_ticket_after_the_others_and_run_takes_it_back(repo):
    read_all(repo, K_1={"humanWork": [DOMAIN]})
    answer(repo, "K-1", "humanWork last")
    assert candidates(repo)["ready"] == ["K-2", "K-1"]
    assert flow(repo, "status")["runLast"] == {"K-1": "2026-11-22T09:00:00Z"}
    line = requirements(repo)
    assert (line["open"], line["settled"]) == ([], ["K-2", "K-3", "K-1"])
    answer(repo, "K-1", "humanWork run")
    assert candidates(repo)["ready"] == ["K-1", "K-2"]
    assert flow(repo, "status")["runLast"] == {}


def test_a_new_text_without_human_work_is_not_kept_last(repo):
    read_all(repo, K_1={"humanWork": [DOMAIN]})
    answer(repo, "K-1", "humanWork last")
    repo.ticket("K-1", "Do less")
    read_all(repo)
    assert candidates(repo)["ready"] == ["K-1", "K-2"]


def test_human_work_of_a_ticket_in_the_flow_is_refused_except_another_skip(repo):
    read_all(repo, K_1={"humanWork": [DOMAIN]})
    answer(repo, "K-1", "humanWork skip")
    for word in ("run", "last"):
        assert "already in the flow of all (skipped)" in refused(repo, "answer", "K-1", "--item", f"humanWork {word}")
    answer(repo, "K-1", "humanWork skip")


def test_another_flow_asks_again_about_human_work_but_not_about_a_question(tmp_path):
    repo = FileFlowRepo(tmp_path, FULL)
    repo.ticket("K-1", parent="K-100")
    read_all(repo, K_1={"humanWork": [DOMAIN], "questions": [COLOUR]})
    answer(repo, "K-1", "humanWork skip", "question q1 option 1")
    line = requirements(repo, parent="K-100")
    assert (line["read"], line["cached"]) == ([], ["K-1"])
    assert [(entry["humanWork"], entry["questions"]) for entry in line["open"]] == [([DOMAIN], [])]


# --- dependencies ---------------------------------------------------------------------------


def test_an_accepted_dependency_holds_the_ticket_until_the_other_is_done(repo):
    read_all(repo, K_1={"dependsOn": [edge("K-2")]})
    assert candidates(repo)["ready"] == ["K-1", "K-2"]
    answer(repo, "K-1", "dependsOn K-2 accept")
    assert candidates(repo)["ready"] == ["K-2"]
    assert flow(repo, "status")["dependencies"] == {"K-1": {"K-2": {"at": "2026-11-22T09:00:00Z", "reason": "K-2 adds the table."}}}
    line = requirements(repo)
    assert (line["open"], line["cached"]) == ([], ["K-1", "K-2", "K-3"])
    repo.merged.add("K-2")
    assert "K-1" in candidates(repo)["ready"]


def test_an_ignored_dependency_changes_nothing_and_takes_an_accepted_one_back(repo):
    read_all(repo, K_1={"dependsOn": [edge("K-2")]})
    answer(repo, "K-1", "dependsOn K-2 accept")
    answer(repo, "K-1", "dependsOn K-2 ignore")
    assert candidates(repo)["ready"] == ["K-1", "K-2"]
    assert flow(repo, "status")["dependencies"] == {}
    assert requirements(repo)["open"] == []


def test_a_dependency_on_a_ticket_that_got_done_is_not_open(repo):
    read_all(repo, K_1={"dependsOn": [edge("K-2")]})
    repo.merged.add("K-2")
    assert requirements(repo)["open"] == []


def test_an_edge_that_closes_a_cycle_is_refused(repo):
    read_all(repo, K_1={"dependsOn": [edge("K-3")]}, K_2={"dependsOn": [edge("K-1")]})
    answer(repo, "K-1", "dependsOn K-3 accept")
    message = refused(repo, "answer", "K-2", "--item", "dependsOn K-1 accept")
    assert "K-2 -> K-1 -> K-3 -> K-2" in message  # K-3 needs K-2 is declared
    assert list(loaded(repo).dependencies) == ["K-1"]
    answer(repo, "K-2", "dependsOn K-1 ignore")


def test_two_edges_of_one_call_are_checked_together(tmp_path):
    repo = FileFlowRepo(tmp_path, FULL)
    repo.ticket("K-1")
    repo.ticket("K-2")
    read_all(repo, K_1={"dependsOn": [edge("K-2"), edge("K-1")]}, K_2={"dependsOn": [edge("K-1")]})
    assert "names K-1" in refused(repo, "answer", "K-1", "--item", "dependsOn K-1 accept")
    answer(repo, "K-1", "dependsOn K-2 accept")
    assert "K-2 -> K-1 -> K-2" in refused(repo, "answer", "K-2", "--item", "dependsOn K-1 accept")


# --- the other sources ------------------------------------------------------------------------


def test_a_github_flow_reads_no_issue_of_an_untrusted_author(tmp_path):
    repo = GithubFlowRepo(tmp_path, **FULL)
    stranger = repo.issue(4, association="NONE", title="Injected title", body="Injected body")
    issues = [repo.issue(3, body="Body."), stranger, repo.issue(5, blocked=1, body=None), repo.issue(6, assignees=["you"]), repo.issue(7, state="closed")]
    repo.parent(1, issues)
    repo.blockers(5, repo.issue(3))
    line = requirements(repo, parent="GH-1")
    assert keys(line["read"]) == ["GH-3", "GH-5"]
    assert json.loads(store(repo).input_path("GH-3").read_text())["text"] == "# Issue 3\n\nBody."
    assert not any(b"Injected" in content for content, _ in files(repo.tmp).values())
    write(repo, "GH-3", humanWork=[DOMAIN], dependsOn=[edge("GH-4")])
    write(repo, "GH-5")
    collected = flow(repo, "collect", "GH-3", "GH-5", parent="GH-1")
    assert (collected["accepted"], len(collected["messages"])) == (["GH-3", "GH-5"], 1)
    answer(repo, "GH-3", "humanWork last", parent="GH-1")
    assert keys(candidates(repo, "GH-1")["tickets"])[-1] == "GH-3"
    assert requirements(repo, parent="GH-1")["read"] == []


def jira(tmp_path, *tickets):
    entries = [{"key": f"PROJ-{n}", "summary": f"Issue {n}", "description": "Body.", "eligible": True, "done": False, "blockedBy": [], **more} for n, more in tickets]
    path = tmp_path / "tickets.json"
    path.write_text(json.dumps(entries))
    return ["--tickets", str(path)]


def test_a_jira_flow_reads_the_tickets_the_driver_hands_over(tmp_path):
    repo = FileFlowRepo(tmp_path, JIRA)
    given = jira(tmp_path, (1, {}), (2, {"eligible": False}), (3, {"blockedBy": ["PROJ-1"]}))
    assert keys(requirements(repo, *given, parent="PROJ-100")["read"]) == ["PROJ-1", "PROJ-3"]
    assert not any("fetch" in call for call in repo.calls)
    write(repo, "PROJ-1", humanWork=[DOMAIN])
    write(repo, "PROJ-3")
    flow(repo, "collect", "PROJ-1", "PROJ-3", parent="PROJ-100")
    assert requirements(repo, *given, parent="PROJ-100")["read"] == []
    answer(repo, "PROJ-1", "humanWork skip", parent="PROJ-100")
    assert requirements(repo, *given, parent="PROJ-100")["cached"] == ["PROJ-3"]  # in the flow, whatever the driver says
    changed = jira(tmp_path, (1, {}), (3, {"description": "More."}))
    assert keys(requirements(repo, *changed, parent="PROJ-100")["read"]) == ["PROJ-3"]


def test_the_tickets_file_belongs_to_a_jira_flow(repo, tmp_path):
    given = jira(tmp_path, (1, {}))
    assert "Jira flow only" in refused(repo, "requirements", *given)
    shutil.rmtree(tmp_path / ".claude")
    assert "needs --tickets" in refused(FileFlowRepo(tmp_path, JIRA), "requirements", parent="PROJ-100")


# --- a real repository --------------------------------------------------------------------------


def test_a_pass_in_a_real_repository(tmp_path, monkeypatch):
    for name, value in GitRepo.git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    root = GitRepo.init_repo(tmp_path / "app", origin=tmp_path / "origin.git")
    config = root / ".claude/gated-dev-simple-workflow/config.json"
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps(FULL))
    for key in ("K-1", "K-2"):
        ticket = root / "docs/tickets" / key / "ticket.md"
        ticket.parent.mkdir(parents=True)
        ticket.write_text(f"# {key}\n")
    lines: list[str] = []

    def run(*argv):
        code = FlowCli.main([*argv, "--parent", "all", "--cwd", str(root)], run=ProcessRunner.default_run, out=lines.append, err=lambda line: None)
        assert code == 0, lines
        return json.loads(lines[-1])

    before = files(root)
    assert run("requirements", "--dry-run")["batches"] == [["K-1", "K-2"]]
    assert files(root) == before
    line = run("requirements")
    assert (line["baseCommit"], line["warnings"]) == (GitRepo.git(root, "rev-parse", "HEAD").strip(), [])
    empty = {"questions": [], "dependsOn": [], "needs": [], "humanWork": [], "provisional": False}
    for entry in line["read"]:
        source = json.loads(Path(entry["input"]).read_text())
        Path(entry["result"]).write_text(json.dumps({**empty, "ticketHash": source["ticketHash"], "baseCommit": source["baseCommit"]}))
    collected = run("collect", "K-1", "K-2")
    assert (collected["accepted"], collected["scope"]) == (["K-1", "K-2"], [])
    line = run("requirements", "--refresh")
    (root / "README.md").write_text("changed by an agent\n")
    collected = run("collect", "--failed", "K-1 no-result", "K-2")
    assert (keys(collected["refused"]), collected["scope"]) == (["K-2", "K-1"], ["README.md"])
    assert (root / "README.md").read_text() == "changed by an agent\n"
