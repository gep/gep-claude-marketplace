"""`flow.py preflight`: the list of checks, recording their results, and what `status` shows. The CLI runs no check."""

import json
from pathlib import Path

import pytest

from gated_dev.flow.flow_cli import FlowCli
from gated_dev.launch.ticket_launcher import TicketLauncher
from gated_dev.process_runner import ProcessRunner
from gd_testkit.file_flow_repo import FileFlowRepo
from gd_testkit.git_repo import GitRepo

LOGIN = "GitHub CLI login"
FETCH = "fetch origin"
PUSH = "push access to origin"
CLOUD = {"name": "cloud", "command": "cloudctl auth status", "fix": "cloudctl auth login"}
BUILT_IN = [
    {"name": LOGIN, "command": "gh auth status --hostname example.com", "fix": "gh auth login --hostname example.com"},
    {"name": FETCH, "command": "GIT_TERMINAL_PROMPT=0 git fetch origin main", "fix": None},
    {
        "name": PUSH,
        "command": "gh api --hostname example.com repos/acme/web --jq 'if .permissions.push then \"push access\" else error(\"no push access\") end'",
        "fix": None,
    },
]
PASSED = [f"0 {LOGIN}", f"0 {FETCH}", f"0 {PUSH}", "0 cloud"]


def preflight(**settings) -> dict:
    return {"flow": {"preflight": settings}}


def run(repo, *argv):
    return repo.cli("preflight", "--parent", "all", *argv)


def record(repo, *results):
    return run(repo, *[part for result in results for part in ("--result", result)])


def status(repo):
    code, line = repo.cli("status", "--parent", "all")
    assert code == 0
    return line


@pytest.mark.parametrize("config", [{}, {"flow": None}, {"flow": {"max": 2}}])
def test_without_a_config_the_list_is_the_three_built_in_checks(tmp_path, config):
    code, line = run(FileFlowRepo(tmp_path, config))
    assert code == 0
    assert line == {"command": "preflight", "parent": "all", "mode": "checks", "timeoutSeconds": 30, "checks": BUILT_IN}


def test_declared_checks_follow_in_config_order(tmp_path):
    second = {"name": "vault", "command": "blobctl whoami"}
    _, line = run(FileFlowRepo(tmp_path, preflight(timeoutSeconds=7, checks=[CLOUD, second])))
    assert line["checks"] == [*BUILT_IN, CLOUD, {**second, "fix": None}]
    assert line["timeoutSeconds"] == 7


def test_the_fetch_names_the_base_branch_of_the_config(tmp_path):
    _, line = run(FileFlowRepo(tmp_path, {"baseBranch": "release/next"}))
    assert line["checks"][1]["command"] == "GIT_TERMINAL_PROMPT=0 git fetch origin release/next"


def test_mode_off_lists_nothing_and_does_not_read_origin(tmp_path):
    repo = FileFlowRepo(tmp_path, preflight(mode="off", checks=[CLOUD]))
    code, line = run(repo)
    assert (code, line["mode"], line["checks"]) == (0, "off", [])
    assert not any("remote" in call for call in repo.calls)


def test_mode_full_lists_the_same_checks_as_checks(tmp_path):
    _, line = run(FileFlowRepo(tmp_path, preflight(mode="full", checks=[CLOUD])))
    assert (line["mode"], line["checks"]) == ("full", [*BUILT_IN, CLOUD])


def test_listing_writes_no_flow_state_and_fetches_nothing(tmp_path):
    repo = FileFlowRepo(tmp_path)
    run(repo)
    assert not repo.state().exists()
    assert not any("fetch" in call for call in repo.calls)


def test_an_origin_that_names_no_repository_is_an_error(tmp_path):
    code, line = run(FileFlowRepo(tmp_path, origin=False))
    assert (code, line["outcome"]) == (1, "error")
    assert "origin" in line["message"]
    assert '"flow": {"preflight": {"mode": "off"}} turns them off' in line["message"]


def test_mode_off_needs_no_origin(tmp_path):
    code, line = run(FileFlowRepo(tmp_path, preflight(mode="off"), origin=False))
    assert (code, line["checks"]) == (0, [])


def test_recording_gives_the_stored_entries_and_the_failed_checks(tmp_path):
    repo = FileFlowRepo(tmp_path, preflight(timeoutSeconds=7, checks=[CLOUD]))
    code, line = record(repo, f"0 {LOGIN}", f"1 {FETCH}", f"timeout {PUSH}", "denied cloud")
    assert (code, line["command"], line["parent"], line["ok"]) == (0, "preflight", "all", False)
    assert [(check["name"], check["ok"], check["exitCode"]) for check in line["checks"]] == [
        (LOGIN, True, 0),
        (FETCH, False, 1),
        (PUSH, False, None),
        ("cloud", False, None),
    ]
    assert line["failed"] == [
        {**BUILT_IN[1], "reason": "exit code 1"},
        {**BUILT_IN[2], "reason": "timed out after 7s"},
        {**CLOUD, "reason": "denied"},
    ]
    assert line["stops"] == [FETCH, PUSH, "cloud"]
    state = repo.state()
    assert state.load() is True
    saved = json.loads(state.path.read_text())["preflight"]
    assert saved == {"checks": line["checks"]}
    assert all(set(check) == {"name", "ok", "exitCode", "at"} for check in saved["checks"])


def test_a_clean_pass_is_ok_and_the_order_is_that_of_the_list(tmp_path):
    repo = FileFlowRepo(tmp_path, preflight(checks=[CLOUD]))
    code, line = record(repo, *reversed(PASSED))
    assert (code, line["ok"], line["failed"]) == (0, True, [])
    assert [check["name"] for check in line["checks"]] == [LOGIN, FETCH, PUSH, "cloud"]


def test_a_check_name_with_spaces_is_everything_after_the_outcome(tmp_path):
    name = "the cloud  login"
    repo = FileFlowRepo(tmp_path, preflight(checks=[{"name": name, "command": "cloudctl auth status"}]))
    _, line = record(repo, *PASSED[:3], f"255 {name}")
    assert line["failed"] == [{"name": name, "command": "cloudctl auth status", "fix": None, "reason": "exit code 255"}]


@pytest.mark.parametrize(
    "results",
    [
        PASSED[:3],
        [*PASSED[:3], "0 nope"],
        [*PASSED, "0 nope"],
        [*PASSED, "0 cloud"],
        [*PASSED[:3], f"0 {LOGIN}"],
        [*PASSED[:3], "0  cloud"],
    ],
    ids=["missing", "unknown", "extra", "twice", "twice-instead", "two-spaces"],
)
def test_results_that_do_not_match_the_list_record_nothing(tmp_path, results):
    repo = FileFlowRepo(tmp_path, preflight(checks=[CLOUD]))
    code, line = record(repo, *results)
    assert (code, line["outcome"]) == (1, "error")
    assert line["message"].endswith("list the checks again")
    assert not repo.state().exists()


@pytest.mark.parametrize("bad", ["256 cloud", "-1 cloud", "ok cloud", "timeout", "\u0661 cloud", "0\tcloud", "0 "])
def test_an_outcome_of_another_form_records_nothing(tmp_path, bad):
    repo = FileFlowRepo(tmp_path, preflight(checks=[CLOUD]))
    code, line = record(repo, *PASSED[:3], bad)
    assert (code, line["outcome"]) == (1, "error")
    assert "<exit code|timeout|denied> <name>" in line["message"]
    assert not repo.state().exists()


def test_a_refused_call_keeps_the_earlier_results(tmp_path):
    repo = FileFlowRepo(tmp_path, preflight(checks=[CLOUD]))
    record(repo, *PASSED)
    before = repo.state().path.read_text()
    assert record(repo, *PASSED[:3])[0] == 1
    assert repo.state().path.read_text() == before


def test_status_carries_the_stored_results(tmp_path):
    repo = FileFlowRepo(tmp_path, preflight(checks=[CLOUD]))
    assert status(repo)["preflight"] == {"checks": []}
    _, recorded = record(repo, *PASSED[:3], "2 cloud")
    assert status(repo)["preflight"] == {"checks": recorded["checks"]}


def test_launch_skip_pass_and_retry_keep_the_stored_results(tmp_path, monkeypatch):
    repo = FileFlowRepo(tmp_path, preflight(checks=[CLOUD]))
    monkeypatch.setattr(TicketLauncher, "launch_ticket", staticmethod(lambda **kwargs: {"launched": True, "mode": "orca-worktree", "worktree": None}))
    _, recorded = record(repo, *PASSED)
    for argv in (
        ("launch", "--parent", "all", "PROJ-1"),
        ("skip", "--parent", "all", "PROJ-2"),
        ("pass", "--parent", "all", "PROJ-3"),
        ("retry", "--parent", "all", "PROJ-3"),
    ):
        assert repo.cli(*argv)[0] == 0, argv
        state = repo.state()
        state.load()
        assert state.preflight == recorded["checks"], argv


FAILED = [f"0 {LOGIN}", f"0 {FETCH}", f"0 {PUSH}", "1 cloud"]


def read_ticket(repo, needs, *, declared=(CLOUD,)):
    """K-1 with an accepted requirements result; `declared` are the checks of the config when it was read."""
    config = repo.tmp / ".claude/gated-dev-simple-workflow/config.json"
    now = config.read_text()
    config.write_text(json.dumps(preflight(mode="full", checks=list(declared))))
    repo.ticket("K-1")
    (ticket,) = repo.cli("requirements", "--parent", "all")[1]["read"]
    source = json.loads(Path(ticket["input"]).read_text())
    result = {"questions": [], "dependsOn": [], "needs": needs, "humanWork": [], "provisional": False}
    Path(ticket["result"]).write_text(json.dumps({**result, "ticketHash": source["ticketHash"], "baseCommit": source["baseCommit"]}))
    assert repo.cli("collect", "--parent", "all", "K-1")[1]["accepted"] == ["K-1"]
    config.write_text(now)


@pytest.mark.parametrize(
    ("needs", "declared", "stops"),
    [([], [CLOUD], []), (["vpn"], [CLOUD], []), (["CLOUD "], [CLOUD], ["cloud"]), ([], [], ["cloud"])],
    ids=["not-needed", "other-need", "needed", "declared-after-the-reading"],
)
def test_in_mode_full_a_declared_check_stops_only_a_ticket_that_needs_it(tmp_path, needs, declared, stops):
    repo = FileFlowRepo(tmp_path, preflight(mode="full", checks=[CLOUD]))
    read_ticket(repo, needs, declared=declared)
    _, line = record(repo, *FAILED)
    assert (line["ok"], line["stops"]) == (False, ["cloud"])
    _, line = run(repo, *[part for result in FAILED for part in ("--result", result)], "--for", "K-1")
    assert (line["ok"], [check["name"] for check in line["failed"]], line["stops"]) == (False, ["cloud"], stops)


def test_in_mode_full_a_built_in_check_stops_every_ticket(tmp_path):
    repo = FileFlowRepo(tmp_path, preflight(mode="full", checks=[CLOUD]))
    read_ticket(repo, [])
    results = [f"0 {LOGIN}", f"1 {FETCH}", f"0 {PUSH}", "1 cloud"]
    assert run(repo, *[part for result in results for part in ("--result", result)], "--for", "K-1")[1]["stops"] == [FETCH]


@pytest.mark.parametrize("mode", ["checks", "full"])
def test_a_ticket_without_a_result_and_mode_checks_need_every_check(tmp_path, mode):
    repo = FileFlowRepo(tmp_path, preflight(mode=mode, checks=[CLOUD]))
    read_ticket(repo, [])
    key = "K-1" if mode == "checks" else "K-2"
    assert run(repo, *[part for result in FAILED for part in ("--result", result)], "--for", key)[1]["stops"] == ["cloud"]


def test_no_command_and_no_fix_is_executed(tmp_path, monkeypatch):
    for name, value in GitRepo.git_env(tmp_path).items():
        monkeypatch.setenv(name, value)
    repo = GitRepo.init_repo(tmp_path / "repo")
    GitRepo.git(repo, "remote", "add", "origin", "git@github.com:acme/web.git")
    command_marker, fix_marker = tmp_path / "command-ran", tmp_path / "fix-ran"
    config = repo / ".claude" / "gated-dev-simple-workflow" / "config.json"
    config.parent.mkdir(parents=True)
    check = {"name": "cloud", "command": f"touch '{command_marker}'", "fix": f"touch '{fix_marker}'"}
    config.write_text(json.dumps(preflight(checks=[check])))
    lines: list[str] = []

    def flow(*argv) -> dict:
        code = FlowCli.main([*argv, "--parent", "all", "--cwd", str(repo)], run=ProcessRunner.default_run, out=lines.append, err=lambda line: None)
        assert code == 0, lines
        return json.loads(lines[-1])

    assert flow("preflight")["checks"][-1] == check
    results = [part for result in (f"0 {LOGIN}", f"0 {FETCH}", f"0 {PUSH}", "1 cloud") for part in ("--result", result)]
    assert flow("preflight", *results)["failed"] == [{**check, "reason": "exit code 1"}]
    assert flow("status")["preflight"]["checks"][-1]["ok"] is False
    assert not command_marker.exists()
    assert not fix_marker.exists()
