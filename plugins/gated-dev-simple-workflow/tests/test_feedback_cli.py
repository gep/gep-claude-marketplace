"""`feedback.py`: what is offered, what is sent, and what keeps a note from being sent."""

import json
import subprocess

import pytest

from gated_dev.feedback.feedback_cli import FeedbackCli
from gated_dev.feedback.feedback_issue import FeedbackIssue
from gated_dev.locked_state_file import LockedStateFile
from gd_testkit import GD
from gd_testkit.entrypoints import Entrypoints
from gd_testkit.fake_bin import FakeBin
from gd_testkit.feedback_repo_fixture import FeedbackRepoFixture
from gd_testkit.git_repo import GitRepo
from gd_testkit.isolated_env import IsolatedEnv
from gd_testkit.retro_repo import RetroRepo

SLUG = "plan/known-flag"
TITLE = "[plugin-feedback] plan: known-flag"
ISSUES = FeedbackRepoFixture.ISSUES
VERSION = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
NUMBERS = FeedbackRepoFixture.ITEMS["Numbers"]
OFF = [None, {}, {"enabled": False, "repo": "acme/web"}]


@pytest.fixture
def project(tmp_path):
    """The project; after each test every recorded `gh` call is checked: one of the four, without a name of the scrub list."""
    fixture = FeedbackRepoFixture(tmp_path)
    fixture.write_report(fixture.note())
    yield fixture
    if not fixture.calls:
        return
    entries = fixture.scrub_list()
    assert {"storefront", "shop", "billing", "Test Author", "jdoe", "buildbox"} <= {entry.text for entry in entries}
    for kind, args in fixture.calls:
        assert kind in ("user", "list", "create", "comment")
        assert [entry for entry in entries for arg in args if entry.matches(arg)] == []


def offered(project) -> dict:
    """The one offered note of the report."""
    [line] = project.offer()
    assert line["state"] == "offer", line
    return line


def sends(project, digest: str, slug: str = SLUG) -> str:
    """The outcome of a `send` that exits 0 without a warning."""
    code, doc, err = project.send(slug, digest)
    assert (code, err) == (0, []), doc
    return doc["outcome"]


# --- feedback off -------------------------------------------------------------


@pytest.mark.parametrize("section", OFF)
@pytest.mark.parametrize(
    "argv", [("offer", "--report", "missing.md"), ("offer", "--pending"), ("send", "--slug", SLUG, "--digest", "0" * 64, "--report", "missing.md")]
)
def test_with_feedback_off_nothing_is_called_read_or_written(project, section, argv):
    project.configure(**({} if section is None else {"pluginFeedback": section}))
    project.log.parent.mkdir(parents=True)
    project.log.write_text("{not json")
    project.gh_allowed = False
    before = project.files()
    assert project.cli(*argv) == (0, [{"command": argv[0], "outcome": "disabled"}], [])
    assert project.files() == before


def test_off_turns_only_the_switch_and_the_next_send_is_disabled(project):
    project.write_report(project.note(), project.note("dev/test-first"))
    first, second = project.offer()
    assert sends(project, first["digest"]) == "sent"
    before = json.loads(project.config_file.read_text())
    code, docs, _ = project.cli("off")
    assert (code, docs) == (0, [{"command": "off", "outcome": "ok"}])
    after = json.loads(project.config_file.read_text())
    assert after["pluginFeedback"] == {"enabled": False, "repo": "acme/web"}
    assert {name: after[name] for name in before if name != "pluginFeedback"} == {"workflowDir": RetroRepo.WORKFLOW_DIR}
    project.gh_allowed = False
    assert sends(project, second["digest"], "dev/test-first") == "disabled"
    assert [record["slug"] for record in project.records()] == [SLUG]


@pytest.mark.parametrize("section", [None, {}, {"enabled": True}])
def test_off_of_a_short_section(project, section):
    project.configure(pluginFeedback=section)
    assert project.cli("off")[0] == 0
    assert json.loads(project.config_file.read_text())["pluginFeedback"]["enabled"] is False


def test_off_without_a_config_file_creates_it(project):
    project.config_file.unlink()
    assert project.cli("off")[0] == 0
    assert json.loads(project.config_file.read_text())["pluginFeedback"] == {"enabled": False, "repo": None}


@pytest.mark.parametrize("text", ["{not json", '{"pluginFeedback": {"enabled": "yes"}}'])
def test_off_leaves_an_invalid_config_alone(project, text):
    project.config_file.write_text(text)
    code, [doc], _ = project.cli("off")
    assert (code, doc["outcome"]) == (1, "error")
    assert project.config_file.read_text() == text


# --- what offer prints --------------------------------------------------------


def test_an_offer_holds_the_whole_text_and_writes_nothing(project):
    before = project.files()
    line = offered(project)
    assert project.files() == before
    assert (line["slug"], line["report"], line["repo"], line["action"]) == (SLUG, project.report, "acme/web", "new")
    assert (line["issue"], line["account"], line["title"]) == (None, "octo-dev", TITLE)
    assert f"### Plugin version\n\n{VERSION}\n" in line["body"]
    assert "Evidence" not in line["shown"]
    assert "PROJ-" not in line["shown"]
    assert project.read_back(line["shown"]) == (line["title"], line["body"])
    assert [kind for kind, _ in project.calls] == ["user", "list"]


def test_a_note_with_project_text_is_blocked_and_every_hit_is_named(project):
    text = "In storefront, PROJ-1 broke src/billing/run.py and billing/ for author@example.com."
    project.write_report(project.note(what=text))
    project.gh_allowed = False
    [line] = project.offer()
    assert line["state"] == "blocked"
    hits = {(hit["category"], hit["text"]) for hit in line["hits"]}
    expected = {("repository", "storefront"), ("ticket-key", "PROJ-1"), ("directory", "billing"), ("person", "author@example.com")}
    assert expected <= hits
    assert {hit["field"] for hit in line["hits"]} == {"What happened"}
    assert "body" not in line
    code, doc, _ = project.send(SLUG, "0" * 64)
    assert (code, doc["outcome"], doc["hits"]) == (0, "blocked", line["hits"])
    assert project.records() == []


def test_only_the_notes_the_local_checks_leave_reach_github(project):
    project.write_report(
        "### plan/half\n\n- Numbers: 3\n",
        project.note("dev/blocked", suggested="Read tests/ first."),
        project.note(),
        project.note(numbers="9 tickets."),
        project.note("dev/test-first"),
    )
    lines = project.offer()
    assert [(line["slug"], line["state"]) for line in lines] == [
        ("plan/half", "incomplete"),
        ("dev/blocked", "blocked"),
        (SLUG, "offer"),
        (SLUG, "repeated"),
        ("dev/test-first", "offer"),
    ]
    assert [kind for kind, _ in project.calls] == ["user", "list"]


def test_a_report_without_notes_asks_nothing(project):
    project.write_report("None")
    project.gh_allowed = False
    assert project.offer() == []


def test_pending_offers_the_committed_notes_newest_first(project):
    old = project.commit_report(1, project.note(numbers="1 ticket."), project.note("dev/test-first"))
    new = project.commit_report(2, project.note())
    code, docs, err = project.cli("offer", "--pending", cwd=project.root)
    assert (code, err) == (0, [])
    assert [(line["slug"], line["report"], line["state"]) for line in docs[:-1]] == [(SLUG, new, "offer"), ("dev/test-first", old, "offer")]
    assert NUMBERS in docs[0]["body"]


def test_a_pending_note_is_sent_from_a_feedback_worktree(project):
    path = project.commit_report(1, project.note())
    _, [line, _], _ = project.cli("offer", "--pending", cwd=project.root)
    worktree = project.root.parent / "feedback"
    project.maint.git("worktree", "add", "-q", "-b", "maint/feedback-2026-12-25", str(worktree), "origin/main")
    code, [doc], _ = project.cli("send", "--slug", SLUG, "--digest", line["digest"], "--report", path, cwd=worktree)
    assert (code, doc["outcome"]) == (0, "sent")
    assert json.loads((worktree / RetroRepo.LOG).read_text())["pluginFeedback"][0]["slug"] == SLUG
    assert not project.log.exists()


def test_the_default_target_is_the_marketplace_of_the_plugin(project, tmp_path):
    project.configure(pluginFeedback={"enabled": True})
    plugins = tmp_path / "claude" / "plugins"
    plugins.mkdir(parents=True)
    name = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["name"]
    installed = {"plugins": {f"{name}@market": [{"installPath": str(GD.resolve().parent / "1.0.0")}]}}
    (plugins / "installed_plugins.json").write_text(json.dumps(installed))
    (plugins / "known_marketplaces.json").write_text(json.dumps({"market": {"source": {"source": "github", "repo": "acme/web"}}}))
    project.env = {"CLAUDE_CONFIG_DIR": str(tmp_path / "claude")}
    assert offered(project)["repo"] == "acme/web"


# --- sending ------------------------------------------------------------------


def test_a_new_issue_gets_exactly_the_shown_text_and_a_record(project):
    project.write_report(project.note(what="It says `x` and \"y\".\n  ~~~~\n  @file $(z)\n  ~~~~"))
    line = offered(project)
    code, doc, err = project.send(SLUG, line["digest"])
    assert (code, err) == (0, [])
    assert doc == {"command": "send", "outcome": "sent", "slug": SLUG, "url": f"{ISSUES}/7", "action": "new"}
    [(kind, fields)] = project.writes()
    assert kind == "create"
    assert (fields["title"], fields["body"]) == project.read_back(line["shown"])
    assert fields["labels[]"] == "plugin-feedback"
    assert project.records() == [{"slug": SLUG, "url": f"{ISSUES}/7", "at": LockedStateFile.iso(project.clock.now())}]


@pytest.mark.parametrize("labels", [[], ["plugin-feedback"]])
def test_an_open_issue_of_the_title_gets_one_comment(project, labels):
    project.add_issue(TITLE, labels=labels)
    line = offered(project)
    assert (line["action"], line["issue"]["number"], line["issue"]["url"]) == ("comment", 7, f"{ISSUES}/7")
    assert f"{ISSUES}/7" in line["shown"]
    code, doc, _ = project.send(SLUG, line["digest"])
    assert (code, doc["outcome"], doc["action"], doc["url"]) == (0, "sent", "comment", f"{ISSUES}/7")
    [(kind, fields)] = project.writes()
    assert kind == "comment"
    assert fields == {"body": project.read_back(line["shown"])[1]}
    assert fields["body"] == f"### Plugin version\n\n{VERSION}\n\n### Numbers\n\n{NUMBERS}"
    assert project.records()[0]["url"] == f"{ISSUES}/7"


def test_a_closed_issue_of_the_title_is_named_and_nothing_is_written(project):
    project.add_issue(TITLE, "closed")
    assert project.offer() == [{"slug": SLUG, "report": project.report, "state": "closed", "url": f"{ISSUES}/7"}]
    code, doc, _ = project.send(SLUG, "0" * 64)
    assert (code, doc) == (0, {"command": "send", "outcome": "closed", "slug": SLUG, "url": f"{ISSUES}/7"})
    assert (project.writes(), project.records()) == ([], [])


@pytest.mark.parametrize("title", [f"{TITLE} again", "known-flag", TITLE.replace("plan", "Plan")])
def test_a_similar_title_is_another_issue(project, title):
    project.add_issue(title)
    assert offered(project)["action"] == "new"


def test_a_sent_note_is_not_offered_or_sent_again(project):
    digest = offered(project)["digest"]
    assert sends(project, digest) == "sent"
    calls = len(project.calls)
    assert project.offer() == [{"slug": SLUG, "report": project.report, "state": "recorded", "url": f"{ISSUES}/7"}]
    assert sends(project, digest) == "recorded"
    assert len(project.calls) == calls
    assert len(project.records()) == 1


def test_a_record_keeps_the_other_entries_of_the_log(project):
    entry = {"n": 1, "at": "2026-11-01T09:00:00Z", "baseCommit": "abc1234", "tickets": ["PROJ-1"], "report": "docs/workflow/retro/retro-1.md"}
    project.retro.write(RetroRepo.LOG, json.dumps({"version": 1, "retro": [entry], "later": {"kept": True}}))
    assert sends(project, offered(project)["digest"]) == "sent"
    log = json.loads(project.log.read_text())
    assert (log["retro"], log["later"], len(log["pluginFeedback"])) == ([entry], {"kept": True}, 1)


# --- another text than the one that was shown ---------------------------------


def edit_the_report(project):
    project.write_report(project.note(numbers="4 tickets of the window, plan stage."))


def open_an_issue(project):
    project.add_issue(TITLE)


def change_the_account(project):
    project.account = "someone-else"


@pytest.mark.parametrize("change", [edit_the_report, open_an_issue, change_the_account])
def test_a_change_after_the_offer_sends_nothing(project, change):
    digest = offered(project)["digest"]
    change(project)
    assert sends(project, digest) == "changed"
    assert (project.writes(), project.records()) == ([], [])
    assert sends(project, offered(project)["digest"]) == "sent"


def test_a_digest_that_was_not_offered_sends_nothing(project):
    assert sends(project, "0" * 64) == "changed"
    assert (project.writes(), project.records()) == ([], [])


def test_the_digest_of_one_note_does_not_send_another(project):
    project.write_report(project.note(), project.note("dev/test-first"))
    first, _ = project.offer()
    assert sends(project, first["digest"], "dev/test-first") == "changed"
    assert project.writes() == []


# --- failures -----------------------------------------------------------------

MISSING = "[Errno 2] No such file or directory: 'gh'"
LOGGED_OUT = "To get started with GitHub CLI, please run:\n  gh auth login"


@pytest.mark.parametrize("failure", [{"user": MISSING}, {"user": LOGGED_OUT}, {"list": "gh: Not Found (HTTP 404)"}])
def test_an_unusable_gh_gives_one_warning_and_pending_notes(project, failure):
    project.write_report(project.note(), project.note("dev/test-first"), project.note("dev/blocked", what="It broke billing."))
    project.failures = failure
    code, docs, err = project.cli("offer", "--report", project.report)
    assert code == 0
    assert [line["state"] for line in docs[:-1]] == ["pending", "pending", "blocked"]
    assert (docs[-1]["command"], docs[-1]["outcome"]) == ("offer", "unavailable")
    assert err == [f"warning: plugin feedback not offered (still pending): {docs[-1]['reason']}"]
    assert "\n" not in err[0]


def test_an_unknown_target_gives_one_warning(project, tmp_path):
    project.configure(pluginFeedback={"enabled": True})
    project.env = {"CLAUDE_CONFIG_DIR": str(tmp_path / "nothing")}
    project.gh_allowed = False
    code, docs, err = project.cli("offer", "--report", project.report)
    assert (code, docs[0]["state"], docs[-1]["outcome"], len(err)) == (0, "pending", "unavailable", 1)
    assert "pluginFeedback.repo" in err[0]


@pytest.mark.parametrize("failure", [{"user": MISSING}, {"list": LOGGED_OUT}, {"create": "gh: Forbidden (HTTP 403)"}])
def test_a_failed_send_gives_one_warning_and_no_record(project, failure):
    digest = offered(project)["digest"]
    project.failures = failure
    code, doc, err = project.send(SLUG, digest)
    assert (code, doc["outcome"], doc["slug"]) == (0, "failed", SLUG)
    assert err == [f"warning: plugin feedback not sent (still pending): {doc['reason']}"]
    assert NUMBERS not in err[0]
    assert not project.log.exists()
    project.failures = {}
    assert offered(project)["digest"] == digest


def test_a_sent_note_that_cannot_be_recorded_is_an_error_that_says_so(project):
    digest = offered(project)["digest"]
    project.log.parent.write_text("a file where the directory of the log belongs")
    code, doc, _ = project.send(SLUG, digest)
    assert (code, doc["outcome"]) == (1, "error")
    assert f"{ISSUES}/7" in doc["message"]
    assert "do not send it again" in doc["message"]
    assert len(project.writes()) == 1


def test_send_outside_a_maintenance_branch_is_refused(project):
    path = project.commit_report(1, project.note())
    project.gh_allowed = False
    code, [doc], _ = project.cli("send", "--slug", SLUG, "--digest", "0" * 64, "--report", path, cwd=project.root)
    assert (code, doc["outcome"]) == (1, "error")
    assert "this one is on main" in doc["message"]
    project.maint.git("checkout", "-q", "--detach")
    code, [doc], _ = project.cli("send", "--slug", SLUG, "--digest", "0" * 64, "--report", path, cwd=project.root)
    assert (code, "this one is on no branch" in doc["message"]) == (1, True)


@pytest.mark.parametrize("slug", ["dev/other", "plan/half"])
def test_send_needs_a_complete_note_of_the_report(project, slug):
    project.write_report(project.note(), "### plan/half\n\n- Numbers: 3\n")
    project.gh_allowed = False
    code, doc, _ = project.send(slug, "0" * 64)
    assert (code, doc["outcome"]) == (1, "error")
    assert f"no complete note {slug}" in doc["message"]


def test_an_invalid_log_stops_before_anything_is_sent(project):
    project.retro.write(RetroRepo.LOG, "{not json")
    project.gh_allowed = False
    for argv in (("offer", "--report", project.report), ("send", "--slug", SLUG, "--digest", "0" * 64, "--report", project.report)):
        code, [doc], _ = project.cli(*argv)
        assert (code, doc["outcome"]) == (1, "error")
        assert "not valid JSON" in doc["message"]


# --- no answer but a person's -------------------------------------------------


def test_the_approvals_of_the_pipeline_change_nothing(project):
    plain = project.offer()
    project.configure(pluginFeedback={"enabled": True, "repo": "acme/web"}, autoApprovePlan=True, autoMerge=True)
    assert project.offer() == plain
    assert project.writes() == []
    assert sends(project, "0" * 64) == "changed"


@pytest.mark.parametrize(
    "argv",
    [
        (),
        ("nope",),
        ("offer",),
        ("offer", "--pending", "--report", "a.md"),
        ("offer", "--pending", "--yes"),
        ("offer", "--pending", "--digest", "0" * 64),
        ("offer", "--report", "../a.md"),
        ("offer", "--report", "/a.md"),
        ("offer", "extra", "--pending"),
        ("send", "--slug", SLUG, "--report", "a.md"),
        ("send", "--digest", "0" * 64, "--report", "a.md"),
        ("send", "--slug", SLUG, "--digest", "0" * 64),
        ("send", "--slug", SLUG, "--digest", "abc", "--report", "a.md"),
        ("send", "--slug", SLUG, "--digest", "--report", "a.md"),
        ("send", "--slug", SLUG, "--slug", "dev/other", "--digest", "0" * 64, "--report", "a.md"),
        ("send", "--all", "--digest", "0" * 64, "--report", "a.md"),
        ("send", "--slug", SLUG, "--digest", "0" * 64, "--report", "a.md", "--auto-approve"),
        ("send", "--slug", SLUG, "--digest", "0" * 64, "--report", "a.md", "--yes"),
        ("send", "--slug", SLUG, "--digest", "0" * 64, "--report", "a.md", "--body", "text"),
        ("off", "--pending"),
    ],
)
def test_usage_errors(argv):
    def forbidden(*args: object, **more: object) -> None:
        raise AssertionError(f"a process was started: {args}")

    out: list[str] = []
    err: list[str] = []
    assert FeedbackCli.main(argv, run=forbidden, gh_run=forbidden, out=out.append, err=err.append) == 2
    assert [json.loads(line)["outcome"] for line in out] == ["usage"]
    assert err == [FeedbackCli.USAGE]


def test_the_options_are_only_these():
    options = {*FeedbackCli.VALUE_OPTIONS, *FeedbackCli.BOOLEAN_OPTIONS}
    assert options == {"--report", "--slug", "--digest", "--cwd", "--pending"}
    assert FeedbackCli.COMMANDS == ("offer", "send", "off")


# --- the real script ----------------------------------------------------------


def test_the_script_sends_what_it_offered(project, tmp_path):
    fake = FakeBin(tmp_path / "fake")
    fake.link("git")
    issues = f"repos/{project.TARGET}/issues"
    answers = [(["user"], "octo-dev\n"), ([*project.POST, issues], '{"number": 7}'), ([f"{issues}?state=all&per_page=100"], "")]
    routes = [{"match": [*project.API, *args], "stdout": stdout, "stderr": "", "status": 0} for args, stdout in answers]
    fake.add("gh", status=1, stderr="unexpected call", routes=routes)
    env = IsolatedEnv.clean(GitRepo.git_env(tmp_path), Entrypoints.env(), {"PATH": str(fake.path)})

    def script(*argv: str) -> list[dict]:
        proc = subprocess.run([*Entrypoints.feedback(), *argv], capture_output=True, text=True, env=env, cwd=project.worktree, check=False)
        assert (proc.returncode, proc.stderr) == (0, "")
        return [json.loads(line) for line in proc.stdout.splitlines()]

    line, _ = script("offer", "--report", project.report)
    [sent] = script("send", "--slug", SLUG, "--digest", line["digest"], "--report", project.report)
    assert (sent["outcome"], sent["url"]) == ("sent", f"{ISSUES}/7")
    fields = project.fields(fake.calls("gh")[-1]["argv"])
    assert (fields["title"], fields["body"]) == project.read_back(line["shown"])
    assert fields["labels[]"] == FeedbackIssue.LABEL
    assert project.records()[0]["slug"] == SLUG
