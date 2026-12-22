"""`guidance.py check --bootstrap`: the format check plus the bootstrap comparison, through the CLI."""

import json

import pytest

from gated_dev.guidance.guidance_cli import GuidanceCli
from gd_testkit.bootstrap_repo import BootstrapRepo
from gd_testkit.guidance_cli_runner import GuidanceCliRunner

PLAN = f"{BootstrapRepo.GUIDANCE}/plan.md"
PLAN_TEXT = "# Guidance: plan\n\n- **G-plan-1** Name the migration file in every plan step that changes the schema. (manual)\n"
GOOD_RULE = "Run the lint target after a change."


def new_rule(origin: str = "(bootstrap: Makefile, #7)") -> str:
    return f"{PLAN_TEXT}- **G-plan-2** {GOOD_RULE} {origin}\n"


@pytest.fixture
def repo(tmp_path) -> BootstrapRepo:
    repo = BootstrapRepo(tmp_path)
    repo.commit_base({PLAN: PLAN_TEXT, BootstrapRepo.LOG: '{"version": 1, "entries": []}\n', "Makefile": "lint:\n"})
    repo.start()
    return repo


def bootstrap(repo: BootstrapRepo, *extra: str, prs: str | None = None, report: str | None = None) -> tuple[int, list[str], list[str]]:
    prs = prs or str(repo.prs_file())
    argv = ("check", "--bootstrap", "--prs", prs, "--report", report or repo.report, "--cwd", str(repo.worktree), *extra)
    return GuidanceCliRunner().run(*argv)


def found(repo: BootstrapRepo, *extra: str, **kwargs: str) -> tuple[int, list[dict]]:
    code, out, _ = bootstrap(repo, *extra, **kwargs)
    return code, [json.loads(line) for line in out]


def deliver(repo: BootstrapRepo) -> None:
    repo.write(repo.report, repo.report_text())
    repo.write(BootstrapRepo.LOG, '{"version": 1, "entries": [{"kind": "bootstrap"}]}\n')


def test_an_accepted_run_exits_0_without_output(repo):
    repo.write(PLAN, new_rule())
    deliver(repo)
    assert bootstrap(repo) == (0, [], [])


def test_a_problem_is_one_json_line_and_exits_1(repo):
    repo.write(PLAN, new_rule("(bootstrap: #99)"))
    deliver(repo)
    assert found(repo) == (1, [{"file": PLAN, "line": 4, "reason": "pull request not read: G-plan-2: #99"}])


def test_without_pull_requests_the_report_must_say_so(repo):
    deliver(repo)
    code, problems = found(repo, prs=str(repo.prs_file((), available=False)))
    assert code == 1
    assert [p["reason"] for p in problems] == ["report does not say that pull requests were not read"]


def test_format_problems_come_before_the_bootstrap_problems(repo):
    repo.write(PLAN, f"{PLAN_TEXT}- **G-plan-2** {GOOD_RULE}\n")
    deliver(repo)
    code, problems = found(repo)
    assert code == 1
    assert [p["reason"].split(":")[0] for p in problems] == ["rule without origin", "rule origin must be (bootstrap"]


def test_files_reads_the_proposed_files_and_their_format(repo):
    repo.write(PLAN, "not a guidance file\n")
    directory = repo.proposed({PLAN: new_rule(), repo.report: repo.report_text()})
    assert bootstrap(repo, "--files", str(directory)) == (0, [], [])
    repo.proposed({PLAN: f"{PLAN_TEXT}- broken (manual)\n", f"{BootstrapRepo.GUIDANCE}/notes.md": "x\n"})
    code, problems = found(repo, "--files", str(directory))
    assert code == 1
    assert [(p["file"], p["reason"].split(":")[0]) for p in problems] == [
        (f"{BootstrapRepo.GUIDANCE}/notes.md", "unknown file name"),
        (PLAN, "rule without id"),
    ]


def test_files_needs_a_directory(repo, tmp_path):
    code, problems = found(repo, "--files", str(tmp_path / "nowhere"))
    assert code == 2
    assert [p["outcome"] for p in problems] == ["error"]
    assert "nowhere" in problems[0]["message"]


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        ("not json", "not JSON"),
        ("[]", "available"),
        ('{"prs": []}', "available"),
        ('{"available": "yes", "prs": []}', "available"),
        ('{"available": true}', "prs"),
        ('{"available": true, "prs": {}}', "prs"),
        ('{"available": true, "prs": [7]}', "number"),
        ('{"available": true, "prs": [{"title": "t"}]}', "number"),
        ('{"available": true, "prs": [{"number": "7"}]}', "number"),
        ('{"available": true, "prs": [{"number": true}]}', "number"),
    ],
)
def test_an_invalid_pull_request_file_is_an_error(repo, tmp_path, content, detail):
    prs = tmp_path / "bad-prs.json"
    prs.write_text(content, encoding="utf-8")
    deliver(repo)
    code, problems = found(repo, prs=str(prs))
    assert code == 2
    assert [p["outcome"] for p in problems] == ["error"]
    assert str(prs) in problems[0]["message"]
    assert detail in problems[0]["message"]


def test_a_missing_pull_request_file_is_an_error(repo, tmp_path):
    deliver(repo)
    code, problems = found(repo, prs=str(tmp_path / "missing.json"))
    assert code == 2
    assert "missing.json" in problems[0]["message"]


def test_another_report_path_is_an_error(repo):
    deliver(repo)
    code, problems = found(repo, report=f"{BootstrapRepo.WORKFLOW_DIR}/bootstrap/other.md")
    assert code == 2
    assert [p["outcome"] for p in problems] == ["error"]
    assert "--report" in problems[0]["message"]


@pytest.mark.parametrize(
    "argv",
    [
        ["init", "--bootstrap", "--prs", "p.json", "--report", "r.md"],
        ["check", "--bootstrap"],
        ["check", "--bootstrap", "--prs", "p.json"],
        ["check", "--bootstrap", "--report", "r.md"],
        ["check", "--bootstrap", "--prs"],
        ["check", "--bootstrap", "--prs", "p.json", "--report", "r.md", "--files"],
        ["check", "--bootstrap", "--retro", "--prs", "p.json", "--report", "r.md"],
        ["check", "--bootstrap", "--retro", "--prs", "p.json", "--corpus", "c.json", "--report", "r.md"],
        ["check", "--bootstrap", "--prs", "p.json", "--report", "r.md", "--corpus", "c.json"],
        ["check", "--prs", "p.json"],
        ["check", "--files", "d"],
        ["check", "--report", "r.md"],
        ["init", "--prs", "p.json"],
    ],
)
def test_usage_errors_exit_2_with_a_usage_outcome(argv):
    code, out, err = GuidanceCliRunner().run(*argv)
    assert code == 2
    assert [json.loads(line)["outcome"] for line in out] == ["usage"]
    assert "Usage: guidance.py " in "\n".join(err)


def test_parse_args_reads_the_bootstrap_options():
    report = "docs/workflow/bootstrap/report.md"
    opts = GuidanceCli.parse_args(["check", "--bootstrap", "--prs", "p.json", "--report", report, "--files", "d"])
    assert (opts["bootstrap"], opts["retro"], opts["prs"], opts["report"], opts["files"]) == (True, False, "p.json", report, "d")
    plain = GuidanceCli.parse_args(["check"])
    assert (plain["bootstrap"], plain["prs"], plain["files"]) == (False, None, None)


def test_the_usage_names_the_bootstrap_options():
    for option in ("--bootstrap", "--prs FILE", "--files DIR", "--report PATH"):
        assert option in GuidanceCli.USAGE
