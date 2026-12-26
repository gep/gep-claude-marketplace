"""`preflight_seed.py`: it matches the ticket text of each source against what the requirements pass stored, and writes nothing."""

import json

import pytest

from gated_dev.requirements.preflight_seed_cli import PreflightSeedCli
from gd_testkit.file_flow_repo import FileFlowRepo
from gd_testkit.github_flow_repo import GithubFlowRepo
from gd_testkit.preflight_pass import PreflightPass

FULL = {"flow": {"preflight": {"mode": "full"}}}
JIRA = {**FULL, "tracker": {"type": "jira"}}
OPTIONS = [{"label": "Red", "consequence": "Loud."}, {"label": "Blue", "consequence": "Calm."}]
COLOUR = {"id": "q1", "question": "Which colour?", "context": "None is named.", "options": OPTIONS, "recommendation": "Blue", "blocking": True}
SHADE = {**COLOUR, "id": "q2", "question": "Which shade?"}
ASKED = {"questions": [COLOUR, SHADE]}
NOTHING = {"decisions": [], "open": [], "markdown": "", "warnings": []}
AT = "2026-11-22T09:00:00Z"


def decision(question="Which colour?", answer="Red", at=AT):
    return {"stage": "preflight", "question": question, "answer": answer, "at": at, "provisional": False}


def seeded(line, at=AT):
    """The run took over the answer to the first question of `ASKED` and got the second one as open."""
    assert (line["outcome"], line["decisions"], line["open"], line["warnings"]) == ("seeded", [decision(at=at)], [SHADE], [])


def passed(tmp_path, *tickets):
    """A file flow after a pass that asked `ASKED` about K-1, the first question answered."""
    repo = FileFlowRepo(tmp_path, FULL)
    repo.ticket("K-1")
    for key in tickets:
        repo.ticket(key)
    run = PreflightPass(repo, "all")
    run.read(K_1=ASKED)
    run.answer("K-1", "question q1 option 1")
    return run


def ticket_file(run, key="K-1"):
    return run.repo.tmp / "docs/tickets" / key / "ticket.md"


def seed(run, key="K-1", *argv):
    code, line = run.seed("--key", key, *argv)
    assert code == 0, line
    return line


def file_seed(run, key="K-1"):
    return seed(run, key, "--source", str(ticket_file(run, key)))


def failed(run, *argv, outcome="error"):
    code, line = run.seed(*argv)
    assert (code, line["outcome"], sorted(line)) == (2, outcome, ["message", "outcome"]), line
    return line["message"]


def snapshot(repo):
    """Content and time of every file of the pass and of the config file."""
    roots = [repo.tmp / ".git/gated-dev/flow/preflight", repo.tmp / ".claude"]
    return {path: (path.read_bytes(), path.stat().st_mtime_ns) for root in roots for path in root.rglob("*") if path.is_file()}


def jira_file(tmp_path, data):
    path = tmp_path / "issue.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return str(path)


def jira_passed(tmp_path, description="Body."):
    """A Jira flow after a pass over PROJ-1, both questions answered."""
    repo = FileFlowRepo(tmp_path, JIRA)
    entry = {"key": "PROJ-1", "summary": "Add it", "description": description, "eligible": True, "done": False, "blockedBy": []}
    tickets = tmp_path / "tickets.json"
    tickets.write_text(json.dumps([entry]))
    run = PreflightPass(repo, "PROJ-100")
    run.read("--tickets", str(tickets), PROJ_1=ASKED)
    run.answer("PROJ-1", "question q1 option 1")
    return run


def github_passed(tmp_path, body="Body."):
    """A GitHub flow after a pass over GH-3, the first question answered."""
    repo = GithubFlowRepo(tmp_path, **FULL)
    repo.parent(1, [repo.issue(3, body=body)])
    run = PreflightPass(repo, "GH-1")
    run.read(GH_3=ASKED)
    run.answer("GH-3", "question q1 option 1")
    repo.add("issues/3", repo.issue(3, body=body))
    repo.gh_calls.clear()
    return run


# --- one match per source --------------------------------------------------------


def test_the_ticket_file_of_the_main_checkout(tmp_path):
    seeded(file_seed(passed(tmp_path)))


def test_a_ticket_that_is_only_on_origin(tmp_path):
    repo = FileFlowRepo(tmp_path, FULL)
    repo.origin_ticket("K-8", "Only on origin")
    run = PreflightPass(repo, "all")
    run.read(K_8=ASKED)
    run.answer("K-8", "question q1 option 1")
    copy = tmp_path / "worktree-ticket.md"
    copy.write_bytes(repo.text("Only on origin", {}).rstrip("\n").replace("\n", "\r\n").encode())
    seeded(seed(run, "K-8", "--source", str(copy)))


@pytest.mark.parametrize("body", ["Body.", None])
def test_a_github_issue_is_read_from_github(tmp_path, body):
    run = github_passed(tmp_path, body)
    seeded(seed(run, "GH-3"), at="2026-12-22T09:00:00Z")
    assert run.repo.asked == ["repos/acme/web/issues/3"]


@pytest.mark.parametrize("description", ["Body.", None])
def test_a_jira_issue(tmp_path, description):
    run = jira_passed(tmp_path, description)
    given = jira_file(tmp_path, {"summary": "Add it", "description": description, "key": "PROJ-1", "status": {"name": "To Do"}})
    seeded(seed(run, "PROJ-1", "--source", given))


# --- the outcomes ----------------------------------------------------------------


def test_two_answered_questions_give_two_decisions_in_every_preflight_mode(tmp_path):
    run = passed(tmp_path)
    run.answer("K-1", "question q2 option 2")
    expected = {
        "outcome": "seeded",
        "decisions": [decision(), decision("Which shade?", "Blue")],
        "open": [],
        "markdown": (
            f"## {AT} (preflight)\n\n- Question: Which colour?\n- Answer: Red\n- Provisional: no\n\n"
            f"## {AT} (preflight)\n\n- Question: Which shade?\n- Answer: Blue\n- Provisional: no"
        ),
        "warnings": [],
    }
    assert file_seed(run) == expected
    config = run.repo.tmp / ".claude/gated-dev-simple-workflow/config.json"
    config.write_text(json.dumps({"flow": {"preflight": {"mode": "checks"}}}))
    assert file_seed(run) == expected


def test_an_edited_ticket_gives_one_warning_and_nothing_else(tmp_path):
    run = passed(tmp_path)
    run.repo.ticket("K-1", "Do more")
    line = file_seed(run)
    assert (line["outcome"], line["decisions"], line["open"], line["markdown"], len(line["warnings"])) == ("changed", [], [], "", 1)


@pytest.mark.parametrize("tracker", [None, "jira", "github"])
def test_without_a_result_nothing_is_read_and_github_is_not_asked(tmp_path, tracker):
    repo = GithubFlowRepo(tmp_path, **FULL) if tracker == "github" else FileFlowRepo(tmp_path, JIRA if tracker else FULL)
    run = PreflightPass(repo, "GH-1")
    key = {None: "K-1", "jira": "PROJ-1", "github": "GH-3"}[tracker]
    before = snapshot(repo)
    assert seed(run, key) == {"outcome": "none", **NOTHING}
    if tracker != "github":
        assert seed(run, key, "--source", str(tmp_path / "missing.md")) == {"outcome": "none", **NOTHING}
    else:
        assert repo.gh_calls == []
    assert snapshot(repo) == before
    assert not (tmp_path / ".git").exists()


def test_a_result_that_was_not_collected_is_none(tmp_path):
    run = passed(tmp_path)
    run.repo.ticket("K-1", "Do more")
    run.flow("requirements")
    assert file_seed(run) == {"outcome": "none", **NOTHING}


@pytest.mark.parametrize("source", ["files", "jira"])
def test_without_a_source_the_command_asks_for_it(tmp_path, source):
    run = passed(tmp_path) if source == "files" else jira_passed(tmp_path)
    assert seed(run, "K-1" if source == "files" else "PROJ-1") == {"outcome": "needs-source", **NOTHING}


def test_no_outcome_changes_a_file_of_the_pass_or_the_config(tmp_path):
    run = passed(tmp_path, "K-2", "K-3")
    run.store.result_path("K-3").write_text("{")
    edited = tmp_path / "edited.md"
    edited.write_text("# Other\n")
    before = snapshot(run.repo)
    given = ("--source", str(ticket_file(run)))
    calls = {
        "seeded": ("--key", "K-1", *given),
        "changed": ("--key", "K-1", "--source", str(edited)),
        "needs-source": ("--key", "K-1"),
        "none": ("--key", "K-9", *given),
        "error": ("--key", "K-3", *given),
        "usage": ("--key", "K-1", "--unknown"),
    }
    for outcome, argv in calls.items():
        assert run.seed(*argv)[1]["outcome"] == outcome
        assert snapshot(run.repo) == before, outcome


# --- errors -----------------------------------------------------------------------


def test_a_source_file_with_a_github_tracker_is_a_usage_error(tmp_path):
    run = github_passed(tmp_path)
    before = snapshot(run.repo)
    message = failed(run, "--key", "GH-3", "--source", str(tmp_path / "issue.json"), outcome="usage")
    assert "--source" in message
    assert run.repo.gh_calls == [] and snapshot(run.repo) == before


def test_an_issue_that_github_does_not_find(tmp_path):
    run = github_passed(tmp_path)
    del run.repo.endpoints["repos/acme/web/issues/3"]
    before = snapshot(run.repo)
    assert "HTTP 404" in failed(run, "--key", "GH-3")
    assert snapshot(run.repo) == before


@pytest.mark.parametrize("content", [None, b"\xff\xfe"])
def test_a_source_file_that_cannot_be_read(tmp_path, content):
    run = passed(tmp_path)
    path = tmp_path / "source.md"
    if content is not None:
        path.write_bytes(content)
    assert failed(run, "--key", "K-1", "--source", str(path))


@pytest.mark.parametrize("text", ["{", json.dumps({"acceptedAt": "t", "checks": []})])
def test_a_corrupt_result(tmp_path, text):
    run = passed(tmp_path)
    run.store.result_path("K-1").write_text(text)
    assert failed(run, "--key", "K-1", "--source", str(ticket_file(run)))


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "must be a JSON object"),
        ({}, "summary"),
        ({"description": "Body."}, "summary"),
        ({"summary": 5, "description": "Body."}, "summary"),
        ({"summary": "  ", "description": "Body."}, "summary"),
        ({"summary": "Add it"}, "description"),
        ({"summary": "Add it", "description": {"type": "doc"}}, "description"),
        ("Add it", "cannot read"),
    ],
)
def test_a_jira_file_of_another_shape_is_refused(tmp_path, data, message):
    run = jira_passed(tmp_path)
    assert message in failed(run, "--key", "PROJ-1", "--source", jira_file(tmp_path, data))


def test_a_key_that_is_no_ticket_key(tmp_path):
    assert "not a valid ticket key" in failed(passed(tmp_path), "--key", "../K-1")


# --- the command line ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        ([], "--key is required"),
        (["--key"], "--key needs a value"),
        (["--key", "K-1", "--source", "--cwd"], "--source needs a value"),
        (["--key", "K-1", "--unknown"], "unknown option"),
        (["--key", "K-1", "extra"], "unexpected argument"),
    ],
)
def test_usage_errors(argv, message):
    out: list[str] = []
    err: list[str] = []
    assert PreflightSeedCli.main(argv, out=out.append, err=err.append) == 2
    line = json.loads(out[0])
    assert line["outcome"] == "usage" and message in line["message"]
    assert err[0].startswith("Usage: preflight_seed.py ")


def test_help():
    out: list[str] = []
    assert PreflightSeedCli.main(["--help"], out=out.append, err=out.append) == 0
    assert out[0].startswith("Usage: preflight_seed.py ")
    assert PreflightSeedCli.parse_args(["--key", "K-1", "--source", "s", "--cwd", "d"]) == {"key": "K-1", "source": "s", "cwd": "d", "help": False}
