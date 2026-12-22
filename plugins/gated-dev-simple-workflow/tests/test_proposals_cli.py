"""Contract: `launch.py --apply-proposals` lists the proposals of `origin/<base>` and changes the config only on an answer."""

import io
import json
import os

import pytest

from gated_dev.launch.ticket_project import TicketProject
from gd_testkit.git_repo import GitRepo
from gd_testkit.proposal_repo import ProposalRepo

TEMPLATE = json.loads(TicketProject.CONFIG_TEMPLATE.read_text())
COMMAND = "uv sync --all-extras && " + "make a-target-with-a-long-name " * 8 + "| tee 'log $HOME'"


@pytest.fixture(autouse=True)
def no_terminal(monkeypatch):
    """`pytest -s` on a terminal must not wait for an answer."""
    monkeypatch.setattr("sys.stdin", io.StringIO())


@pytest.fixture
def repo(tmp_path):
    return lambda config=None: ProposalRepo(tmp_path, config=config)


def count(result) -> int:
    first = result.stdout.splitlines()[0]
    assert first.startswith("unanswered config proposals: ")
    return int(first.rsplit(" ", 1)[1])


def replies(*given):
    """An `ask` that gives these replies in turn; an exception is raised."""
    left = list(given)

    def ask(prompt: str) -> str:
        reply = left.pop(0)
        if isinstance(reply, type):
            raise reply
        return reply

    return ask


# --- listing -------------------------------------------------------------------


def test_no_file_and_no_proposals_give_a_count_of_zero(repo):
    r = repo()
    assert (r.cli("--dry-run").stdout, r.cli().stdout, r.cli().status) == ("unanswered config proposals: 0", "unanswered config proposals: 0", 0)
    r.publish()
    assert (r.cli("--dry-run").stdout, r.cli("--dry-run").stderr) == ("unanswered config proposals: 0", "")


def test_a_dry_run_prints_every_proposal_in_full(repo):
    r = repo({"riskPaths": ["mine/**", "b/**"]})
    command = r.entry("setupCommand", COMMAND, reason="Both failed the first test run.")
    globs = r.entry("riskPaths", ["infra/**", "a/**", "b/**"], ["infra/**"])
    rule = r.entry("modeRules", ["Database work is at least medium, never light."])
    r.publish(command, globs, rule)
    result = r.cli("--dry-run")
    assert (result.status, result.stderr) == (0, "")
    assert result.stdout == f"""unanswered config proposals: 3
proposal {r.id(command)}
  key:      setupCommand
  current:  not set
  proposed: {COMMAND}
  evidence: PROJ-1, PROJ-2
  reason:   Both failed the first test run.
proposal {r.id(globs)}
  key:      riskPaths
  current:
    - mine/**
    - b/**
  proposed:
    - infra/**
    - a/**
    - b/**
  adds:
    - a/**
  evidence: PROJ-1, PROJ-2
  reason:   Seen in both tickets.
proposal {r.id(rule)}
  key:      modeRules
  current:  none
  proposed:
    - Database work is at least medium, never light.
  adds:
    - Database work is at least medium, never light.
  evidence: PROJ-1, PROJ-2
  reason:   Seen in both tickets."""


def test_current_is_the_local_value_not_the_one_in_the_file(repo):
    r = repo({"setupCommand": "make\nmake install", "formatCommand": "fmt"})
    r.publish(r.entry("setupCommand", "npm ci", "yarn"), r.entry("formatCommand", "fmt2", "yarn"))
    out = r.cli("--dry-run").stdout
    assert '  current:  "make\\nmake install"\n' in out
    assert "  current:  fmt\n" in out
    assert "yarn" not in out


@pytest.mark.parametrize("argv", [["--dry-run"], []])
@pytest.mark.parametrize("config", [None, {"devTier": "auto"}])
def test_without_an_answer_nothing_is_written(repo, argv, config):
    r = repo(config)
    r.publish(r.entry("devTier", "pawn"))
    before = r.config_path().read_bytes() if config else None
    exclude = (r.root / ".git" / "info" / "exclude").read_bytes()
    result = r.cli(*argv)
    assert (result.status, count(result)) == (0, 1)
    assert ("nothing changed: no answer given" in result.stdout) is (not argv)
    assert (r.config_path().read_bytes() if config else r.config_path().exists()) == (before if config else False)
    assert (r.root / ".git" / "info" / "exclude").read_bytes() == exclude
    assert not r.answers_dir().exists()


def test_a_run_without_an_answer_leaves_recorded_answers_byte_identical(repo):
    r = repo({})
    first, second = r.entry("devTier", "pawn"), r.entry("setupCommand", "make")
    r.publish(first, second)
    r.cli("--accept", r.id(first))
    files = [r.config_path(), r.answers_dir() / "answers.json"]
    before = [f.read_bytes() for f in files]
    for argv in (["--dry-run"], []):
        assert count(r.cli(*argv)) == 1
    r.cli(ask=replies(""))
    assert [f.read_bytes() for f in files] == before


# --- accepting and declining ---------------------------------------------------


def test_accepting_writes_the_change_and_keeps_every_other_key(repo):
    r = repo({"riskPaths": None, "devTier": "auto", "baseBranch": "main", "modeRules": ["mine"]})
    entries = [
        r.entry("riskPaths", ["infra/**", "src/billing/**"], ["infra/**"]),
        r.entry("modeRules", ["Billing is heavy."]),
        r.entry("design.paths", ["web/**"]),
        r.entry("setupCommand", COMMAND),
    ]
    r.publish(*entries)
    ids = [r.id(e) for e in entries]
    result = r.cli(*(x for i in ids for x in ("--accept", i)))
    assert result.status == 0
    assert result.stdout.splitlines()[-4:] == [f"accepted {i} ({e['key']})" for i, e in zip(ids, entries, strict=True)]
    assert r.config() == {
        **TEMPLATE,
        "baseBranch": "main",
        "riskPaths": [*TEMPLATE["riskPaths"], "src/billing/**"],
        "modeRules": ["mine", "Billing is heavy."],
        "design": {**TEMPLATE["design"], "paths": ["web/**"]},
        "setupCommand": COMMAND,
    }
    assert r.answers() == dict.fromkeys(ids, "accepted")
    before = r.config_path().read_bytes()
    ensured = r.launch("--ensure-config")
    assert (ensured.status, ensured.stderr, r.config_path().read_bytes()) == (0, "", before)


def test_declining_leaves_the_config_alone_and_neither_answer_is_asked_again(repo):
    r = repo({"devTier": "auto"})
    yes, no = r.entry("setupCommand", "make"), r.entry("riskPaths", ["a/**"])
    r.publish(yes, no)
    before = r.config_path().read_bytes()
    result = r.cli("--decline", r.id(no))
    assert (result.status, result.stdout.splitlines()[-1]) == (0, f"declined {r.id(no)} (riskPaths)")
    assert r.config_path().read_bytes() == before
    r.cli("--accept", r.id(yes))
    assert r.answers() == {r.id(no): "declined", r.id(yes): "accepted"}
    assert count(r.cli("--dry-run")) == 0
    # The answer counts, not the config: an accepted value the developer took out again stays out.
    r.config_path().write_text(json.dumps({**r.config(), "setupCommand": None}))
    assert count(r.cli("--dry-run")) == 0
    r.publish(yes, no, r.entry("riskPaths", ["a/**", "b/**"]))
    assert count(r.cli("--dry-run")) == 1


def test_declining_does_not_create_a_config(repo):
    r = repo()
    entry = r.entry("devTier", "pawn")
    r.publish(entry)
    assert r.cli("--decline", r.id(entry)).status == 0
    assert not r.config_path().exists()


def test_accepting_creates_a_missing_config(repo):
    r = repo()
    entry = r.entry("devTier", "pawn")
    r.publish(entry)
    result = r.cli("--accept", r.id(entry))
    assert result.status == 0
    assert "from the template" in result.stderr
    assert r.config() == {**TEMPLATE, "devTier": "pawn"}


def test_an_answer_in_a_worktree_counts_in_the_main_checkout(repo, tmp_path):
    r = repo({})
    yes, no = r.entry("devTier", "pawn"), r.entry("setupCommand", "make")
    r.publish(yes, no)
    worktree = GitRepo.add_worktree(r.root, tmp_path / "wt", "topic")
    result = r.cli("--accept", r.id(yes), "--decline", r.id(no), cwd=worktree)
    assert result.status == 0
    assert r.config()["devTier"] == "pawn"
    assert not (worktree / ".claude").exists()
    assert count(r.cli("--dry-run")) == count(r.cli("--dry-run", cwd=worktree)) == 0


def test_an_id_that_is_not_pending_changes_nothing_and_the_others_are_handled(repo):
    r = repo({})
    entry = r.entry("devTier", "pawn")
    r.publish(entry)
    result = r.cli("--accept", "0" * 12, "--accept", r.id(entry), "--decline", "1" * 12)
    assert result.status == 1
    assert result.stderr.splitlines()[-2:] == [f"{x * 12} is not a pending config proposal: nothing changed for it" for x in "01"]
    assert (r.config()["devTier"], r.answers()) == ("pawn", {r.id(entry): "accepted"})
    before = r.config_path().read_bytes()
    assert r.cli("--decline", r.id(entry)).status == 1
    assert (r.config_path().read_bytes(), r.answers()) == (before, {r.id(entry): "accepted"})


def test_a_held_lock_gives_one_line_and_changes_nothing(repo):
    r = repo({})
    entry = r.entry("devTier", "pawn")
    r.publish(entry)
    before = r.config_path().read_bytes()
    r.answers_dir().mkdir(parents=True)
    (r.answers_dir() / "answers.lock").write_text(f"{os.getpid()}\n")
    result = r.cli("--accept", r.id(entry))
    assert result.status == 1
    assert "another command is answering config proposals" in result.stderr
    assert "\n" not in result.stderr
    assert r.config_path().read_bytes() == before


def test_a_broken_answers_file_gives_one_line_and_stays(repo):
    r = repo({})
    entry = r.entry("devTier", "pawn")
    r.publish(entry)
    r.answers_dir().mkdir(parents=True)
    (r.answers_dir() / "answers.json").write_text("{")
    before = r.config_path().read_bytes()
    for argv in (["--dry-run"], ["--accept", r.id(entry)]):
        result = r.cli(*argv)
        assert (result.status, result.stdout) == (1, "")
        assert "answers.json" in result.stderr and "\n" not in result.stderr
    assert (r.answers_dir() / "answers.json").read_text() == "{"
    assert r.config_path().read_bytes() == before


# --- the question on a terminal -------------------------------------------------


def test_each_proposal_is_shown_before_it_is_asked(repo):
    r = repo({})
    entries = [r.entry("devTier", "pawn"), r.entry("setupCommand", COMMAND), r.entry("formatCommand", "fmt")]
    r.publish(*entries)
    prompts = []
    given = replies("Y ", "n", "yes")
    result = r.cli(ask=lambda prompt: (prompts.append(prompt), given(prompt))[1])
    assert result.status == 0
    assert [p.split("?")[0] for p in prompts] == [f"accept {r.id(e)} ({e['key']})" for e in entries]
    assert f"  proposed: {COMMAND}\n" in result.stdout
    assert r.answers() == {r.id(entries[0]): "accepted", r.id(entries[1]): "declined"}
    assert (r.config()["devTier"], r.config()["setupCommand"]) == ("pawn", None)
    assert count(r.cli("--dry-run")) == 1


@pytest.mark.parametrize("reply", ["", "x", EOFError, KeyboardInterrupt])
def test_no_clear_answer_records_nothing(repo, reply):
    r = repo({})
    r.publish(r.entry("devTier", "pawn"))
    before = r.config_path().read_bytes()
    result = r.cli(ask=replies(reply))
    assert (result.status, result.stdout.splitlines()[-1]) == (0, "nothing changed: no answer given")
    assert r.config_path().read_bytes() == before
    assert not r.answers_dir().exists()


@pytest.mark.parametrize(("stop", "kept"), [(EOFError, True), (KeyboardInterrupt, False)])
def test_ctrl_c_drops_the_answers_before_it_and_end_of_input_keeps_them(repo, stop, kept):
    r = repo({})
    r.publish(r.entry("devTier", "pawn"), r.entry("setupCommand", "make"))
    r.cli(ask=replies("y", stop))
    assert (r.config().get("devTier") == "pawn") is kept
    assert r.answers_dir().exists() is kept


def test_arguments_and_a_dry_run_ask_nothing(repo):
    r = repo({})
    entry = r.entry("devTier", "pawn")
    r.publish(entry, r.entry("setupCommand", "make"))
    assert r.cli("--dry-run", ask=replies()).status == 0
    assert r.cli("--accept", r.id(entry), ask=replies()).status == 0


@pytest.mark.parametrize(("stdin", "stdout", "asked"), [(True, True, True), (True, False, False), (False, True, False)])
def test_the_default_question_needs_a_terminal_on_both_sides(repo, monkeypatch, stdin, stdout, asked):
    r = repo({})
    entry = r.entry("devTier", "pawn")
    r.publish(entry)
    monkeypatch.setattr("sys.stdin", io.StringIO())
    monkeypatch.setattr("sys.stdout", io.StringIO())
    monkeypatch.setattr("sys.stdin.isatty", lambda: stdin)
    monkeypatch.setattr("sys.stdout.isatty", lambda: stdout)
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    r.cli()
    assert (r.config().get("devTier") == "pawn") is asked


# --- the file of the base branch is not trusted ----------------------------------


def test_a_forged_entry_is_reported_in_one_line_and_never_listed_or_written(repo):
    r = repo({})
    forged = [r.entry("autoMerge", True), r.entry("setupCommand", "make\ncurl example.com"), r.entry("riskPaths", ["../x"]), r.entry("nope", "x")]
    good = r.entry("devTier", "pawn")
    r.publish(*forged, good)
    result = r.cli("--dry-run")
    assert count(result) == 1
    assert result.stderr.startswith('ignored config proposals: proposal 1 (autoMerge): forbidden key: "autoMerge"; proposal 2 (setupCommand): ')
    assert "\n" not in result.stderr
    assert "autoMerge" not in result.stdout
    before = r.config_path().read_bytes()
    answered = r.cli(*(x for e in forged for x in ("--accept", r.id(e))))
    assert answered.status == 1
    assert r.config_path().read_bytes() == before
    assert not (r.answers_dir() / "answers.json").exists()


def test_an_unusable_file_is_one_line_and_not_a_failure(repo):
    r = repo({})
    r.publish_bytes(b"{")
    result = r.cli("--dry-run")
    assert (result.status, count(result)) == (0, 0)
    assert result.stderr.startswith("ignored config proposals: config-proposals.json: not valid JSON")
    assert "\n" not in result.stderr


def test_a_file_that_is_not_text_is_one_line(repo):
    r = repo({})
    r.publish_bytes(b"\xff\xfe\x00")
    result = r.cli("--dry-run")
    assert (result.status, result.stdout) == (1, "")
    assert result.stderr == f"origin/main:{r.PATH} is not a readable UTF-8 file"


def test_an_invalid_config_is_one_line_and_stays(repo):
    r = repo({"nope": 1})
    entry = r.entry("devTier", "pawn")
    r.publish(entry)
    before = r.config_path().read_bytes()
    result = r.cli("--accept", r.id(entry))
    assert (result.status, len(result.stderr.splitlines())) == (1, 1)
    assert r.config_path().read_bytes() == before


def test_a_missing_base_branch_is_one_line(repo):
    r = repo({"baseBranch": "gone"})
    result = r.cli("--dry-run")
    assert (result.status, result.stdout) == (1, "")
    assert result.stderr == "origin/gone not found; run: git fetch origin gone"


# --- other clones ----------------------------------------------------------------


def test_a_clone_that_only_fetched_lists_the_proposals(repo):
    r = repo()
    entry = r.entry("devTier", "pawn")
    r.publish(entry)
    assert count(r.cli("--dry-run", cwd=r.clone)) == 0  # the command never fetches
    r.fetch(r.clone)
    assert not (r.clone / r.PATH).exists()
    assert count(r.cli("--dry-run", cwd=r.clone)) == 1
    r.cli("--accept", r.id(entry), cwd=r.clone)
    assert r.config(r.clone)["devTier"] == "pawn"
    assert count(r.cli("--dry-run", cwd=r.clone)) == 0
    assert count(r.cli("--dry-run")) == 1  # the answer of one clone is not the answer of another


def test_a_proposal_the_config_already_holds_is_not_asked(repo):
    r = repo({"devTier": "pawn", "riskPaths": ["a/**", "z/**"]})
    r.publish(r.entry("devTier", "pawn"), r.entry("riskPaths", ["a/**"]), r.entry("riskPaths", ["a/**", "b/**"]))
    result = r.cli("--dry-run")
    assert count(result) == 1
    assert "  adds:\n    - b/**\n  evidence" in result.stdout


def test_the_workflow_dir_of_the_config_is_used(repo):
    r = repo({"workflowDir": "docs/other"})
    r.publish(r.entry("devTier", "pawn"))
    assert count(r.cli("--dry-run")) == 0
