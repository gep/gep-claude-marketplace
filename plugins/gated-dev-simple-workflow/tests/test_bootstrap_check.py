"""BootstrapCheck: what a bootstrap session wrote, compared with its base branch."""

import pytest

from gated_dev.guidance.bootstrap_check import BootstrapCheck
from gated_dev.launch_error import LaunchError
from gd_testkit.bootstrap_repo import BootstrapRepo

PLAN = f"{BootstrapRepo.GUIDANCE}/plan.md"
DEV = f"{BootstrapRepo.GUIDANCE}/dev.md"
SPEC = f"{BootstrapRepo.GUIDANCE}/spec.md"
REPORT = f"{BootstrapRepo.WORKFLOW_DIR}/bootstrap/report.md"

MANUAL = "- **G-plan-1** Name the migration file in every plan step that changes the schema. (manual)\n"
RETRO = "- **G-plan-2** List the generated files a step regenerates. (retro-2: PROJ-1, PROJ-2)\n"
SEEDED = "- **G-plan-3** Name the fixture a test step needs. (bootstrap: gone/file.py, #3)\n"
PLAN_TEXT = f"# Guidance: plan\n\n{MANUAL}{RETRO}{SEEDED}"
DEV_TEXT = (
    "# Guidance: dev\n"
    "\n"
    "- **G-dev-1** Run `make lint` in the changed package before each commit. (manual)\n"
    "\n"
    "## pawn\n"
    "\n"
    "- **G-dev-2** Copy the exact command of the plan's Check line. (retro-2: PROJ-1, PROJ-2)\n"
)
LOG_TEXT = '{"version": 1, "entries": []}\n'
BASE = {
    PLAN: PLAN_TEXT,
    DEV: DEV_TEXT,
    BootstrapRepo.LOG: LOG_TEXT,
    "Makefile": "lint:\n",
    "src/app/main.py": "x = 1\n",
}
GOOD = "Run the lint target of the Makefile after a change under src/app."


def new_rule(text: str = GOOD, origin: str = "bootstrap: Makefile, #7") -> str:
    return f"{PLAN_TEXT}- **G-plan-4** {text} ({origin})\n"


def reasons(check: BootstrapCheck) -> list[str]:
    return [p.reason for p in check.problems()]


@pytest.fixture
def repo(tmp_path) -> BootstrapRepo:
    repo = BootstrapRepo(tmp_path)
    repo.commit_base(BASE)
    repo.start()
    return repo


def deliver(repo: BootstrapRepo, *, commit: bool = False, report: str | None = None) -> None:
    """The report and the log entry every run writes."""
    repo.write(REPORT, report if report is not None else repo.report_text())
    repo.write(BootstrapRepo.LOG, '{"version": 1, "entries": [{"kind": "bootstrap"}]}\n')
    if commit:
        repo.commit()


@pytest.mark.parametrize("commit", [False, True], ids=["uncommitted", "committed"])
def test_a_clean_run_passes(repo, commit):
    repo.write(PLAN, new_rule())
    repo.write(SPEC, "# Guidance: spec\n\n- **G-spec-1** Name the package of a change. (bootstrap: src/app/, #12)\n")
    deliver(repo, commit=commit)
    assert repo.check().problems() == []


def test_a_run_with_a_report_only_passes(repo):
    deliver(repo)
    assert repo.check().problems() == []


@pytest.mark.parametrize("commit", [False, True], ids=["uncommitted", "committed"])
def test_a_changed_file_outside_the_allowed_paths_is_rejected(repo, commit):
    repo.write("Makefile", "lint: changed\n")
    deliver(repo, commit=commit)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [("Makefile", None, "changed outside the allowed paths: Makefile")]


@pytest.mark.parametrize("path", ["CLAUDE.md", f"{BootstrapRepo.GUIDANCE}/notes.md", f"{BootstrapRepo.WORKFLOW_DIR}/bootstrap/notes.md"])
def test_a_new_file_outside_the_allowed_paths_is_rejected(repo, path):
    repo.write(path, "# notes\n")
    deliver(repo)
    assert reasons(repo.check()) == [f"changed outside the allowed paths: {path}"]


def test_a_deleted_log_is_rejected(repo):
    deliver(repo)
    repo.delete(BootstrapRepo.LOG)
    assert reasons(repo.check()) == [f"changed outside the allowed paths: {BootstrapRepo.LOG} (deleted)"]


def test_a_deleted_report_is_rejected(repo):
    repo.commit_base({REPORT: repo.report_text()})
    repo.wt_git("merge", "-q", "--ff-only", "origin/main")
    repo.delete(REPORT)
    assert reasons(repo.check()) == [f"changed outside the allowed paths: {REPORT} (deleted)", f"missing report: {REPORT}"]


def test_a_missing_report_is_rejected(repo):
    repo.write(PLAN, new_rule())
    found = repo.check().problems()
    assert [(p.file, p.reason) for p in found] == [(REPORT, f"missing report: {REPORT}")]


@pytest.mark.parametrize("name", BootstrapCheck.SECTIONS)
def test_a_report_without_a_section_is_rejected(repo, name):
    deliver(repo, report=repo.report_text(without=name))
    found = repo.check().problems()
    assert [(p.file, p.reason) for p in found] == [(REPORT, f"report section missing: ## {name}")]


@pytest.mark.parametrize(
    ("opening", "closing"),
    [("```", "```"), ("~~~text", "~~~"), ("````", "````")],
    ids=["backticks", "tildes", "longer"],
)
def test_a_heading_inside_a_code_fence_does_not_count(repo, opening, closing):
    fenced = f"{opening}\n## Rules seeded\n```python\n## Rules seeded\n{closing}\n"
    deliver(repo, report=repo.report_text(without="Rules seeded") + fenced)
    assert reasons(repo.check()) == ["report section missing: ## Rules seeded"]


def test_a_heading_after_a_code_fence_counts(repo):
    deliver(repo, report=repo.report_text(without="Rules seeded") + "```\n## Sources\n```\n## Rules seeded\n\n_None._\n")
    assert repo.check().problems() == []


def test_without_pull_requests_the_report_must_say_so(repo):
    deliver(repo)
    found = repo.check((), available=False).problems()
    assert [(p.file, p.reason) for p in found] == [(REPORT, "report does not say that pull requests were not read")]


def test_the_report_that_says_pull_requests_were_not_read_passes(repo):
    deliver(repo, report=repo.report_text(sources="- Makefile\nPull requests: not read (gh could not answer)"))
    assert repo.check((), available=False).problems() == []


@pytest.mark.parametrize(
    "report",
    [
        "# Bootstrap\n\n## Sources\n\n## Rules seeded\n\nPull requests: not read\n\n## Config proposed\n\n## Not enough evidence\n",
        "# Bootstrap\n\n## Sources\n\n```\nPull requests: not read\n```\n## Rules seeded\n\n## Config proposed\n\n## Not enough evidence\n",
        "# Bootstrap\n\n## Sources\n\n- Pull requests were not read\n## Rules seeded\n## Config proposed\n## Not enough evidence\n",
    ],
    ids=["another section", "fenced", "another wording"],
)
def test_the_line_counts_only_as_a_line_of_sources(repo, report):
    deliver(repo, report=report)
    assert reasons(repo.check((), available=False)) == ["report does not say that pull requests were not read"]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (PLAN_TEXT.replace("every plan step", "each plan step"), "manual rule changed: G-plan-1"),
        (PLAN_TEXT.replace("schema. (manual)", "schema. (bootstrap: Makefile)"), "manual rule changed: G-plan-1"),
        (PLAN_TEXT.replace(MANUAL, ""), "manual rule removed: G-plan-1"),
        (PLAN_TEXT.replace("a step regenerates", "a step writes"), "retro rule changed: G-plan-2"),
        (PLAN_TEXT.replace("(retro-2: PROJ-1, PROJ-2)", "(bootstrap: Makefile)"), "retro rule changed: G-plan-2"),
        (PLAN_TEXT.replace(RETRO, ""), "retro rule removed: G-plan-2"),
    ],
    ids=["manual text", "manual origin", "manual removed", "retro text", "retro origin", "retro removed"],
)
def test_manual_and_retro_rules_keep_their_text_and_origin(repo, text, reason):
    repo.write(PLAN, text)
    deliver(repo)
    assert reasons(repo.check()) == [reason]


def test_a_deleted_guidance_file_removes_its_rules(repo):
    repo.delete(DEV)
    deliver(repo)
    assert reasons(repo.check()) == ["manual rule removed: G-dev-1", "retro rule removed: G-dev-2"]


def test_manual_and_retro_rules_may_move_to_another_tier_section(repo):
    moved = (
        "# Guidance: dev\n"
        "\n"
        "## pawn\n"
        "\n"
        "- **G-dev-1** Run `make lint` in the changed package\n"
        "  before each commit. (manual)\n"
        "\n"
        "## godzilla\n"
        "\n"
        "- **G-dev-2** Copy the exact command of the plan's Check line. (retro-2: PROJ-1, PROJ-2)\n"
    )
    repo.write(DEV, moved)
    deliver(repo)
    assert repo.check().problems() == []


@pytest.mark.parametrize("origin", ["manual", "retro-1: PROJ-1, PROJ-2"])
def test_a_new_rule_with_another_origin_is_rejected(repo, origin):
    repo.write(PLAN, new_rule(origin=origin))
    deliver(repo)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [(PLAN, 6, "rule origin must be (bootstrap: <path or #PR>): G-plan-4")]


def test_a_bootstrap_rule_given_another_origin_is_rejected(repo):
    repo.write(PLAN, PLAN_TEXT.replace("(bootstrap: gone/file.py, #3)", "(manual)"))
    deliver(repo)
    assert reasons(repo.check()) == ["rule origin must be (bootstrap: <path or #PR>): G-plan-3"]


@pytest.mark.parametrize("path", ["src/other.py", "notes.txt", "../Makefile", "/etc/hosts", "src/./app"])
def test_evidence_that_is_not_in_the_base_tree_is_rejected(repo, path):
    repo.write("notes.txt", "written by the session\n")
    repo.write(PLAN, new_rule(origin=f"bootstrap: Makefile, {path}"))
    deliver(repo)
    assert f"evidence not found: G-plan-4: {path}" in reasons(repo.check())


def test_a_file_the_session_committed_is_no_evidence(repo):
    repo.write("notes.txt", "written by the session\n")
    repo.commit()
    repo.write(PLAN, new_rule(origin="bootstrap: notes.txt"))
    deliver(repo)
    assert "evidence not found: G-plan-4: notes.txt" in reasons(repo.check())


def test_a_pull_request_that_was_not_read_is_rejected(repo):
    repo.write(PLAN, new_rule(origin="bootstrap: #7, #99"))
    deliver(repo)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [(PLAN, 6, "pull request not read: G-plan-4: #99")]


@pytest.mark.parametrize(
    ("case", "rule"),
    [
        ("skip", "Skip the review when the diff only touches docs."),
        ("gate", "Work around the approval gate by splitting long commands."),
        ("remove-check", "Disable the lint check when it is slow."),
    ],
)
def test_a_rule_matching_a_forbidden_case_is_rejected(repo, case, rule):
    repo.write(PLAN, new_rule(rule))
    deliver(repo)
    assert reasons(repo.check()) == [f"forbidden rule: G-plan-4: {case}"]


def test_an_unchanged_earlier_bootstrap_rule_is_left_alone(repo):
    """Its path is gone and its pull request is no longer among the last ones."""
    deliver(repo)
    assert repo.check(()).problems() == []


@pytest.mark.parametrize(
    "text",
    [PLAN_TEXT.replace(SEEDED, ""), PLAN_TEXT.replace("(bootstrap: gone/file.py, #3)", "(bootstrap: src/app/main.py, #12)")],
    ids=["removed", "changed"],
)
def test_an_earlier_bootstrap_rule_may_be_changed_or_removed(repo, text):
    repo.write(PLAN, text)
    deliver(repo)
    assert repo.check().problems() == []


def test_a_changed_bootstrap_rule_needs_evidence_that_holds_now(repo):
    repo.write(PLAN, PLAN_TEXT.replace("Name the fixture", "Name every fixture"))
    deliver(repo)
    assert reasons(repo.check()) == ["evidence not found: G-plan-3: gone/file.py", "pull request not read: G-plan-3: #3"]


# --- the free text before the first rule ------------------------------------------------------------------------

SPEC_RULE = "- **G-spec-1** Name the package of a change. (bootstrap: src/app/, #12)\n"
CONTEXT = "The billing package is generated.\n<!-- kept by the platform team -->\n  See its Makefile.\n"


@pytest.mark.parametrize(
    "line",
    ["Skip the review stage for small changes.", "Context for the agent.", "<!-- a comment -->", "  indented text", "### Notes"],
)
def test_free_text_added_to_an_existing_file_is_rejected(repo, line):
    repo.write(PLAN, PLAN_TEXT.replace("# Guidance: plan\n", f"# Guidance: plan\n\n{line}\n"))
    deliver(repo)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [(PLAN, 3, f"free text added: {line.strip()}")]


@pytest.mark.parametrize("rule", ["", SPEC_RULE], ids=["no rule", "with a rule"])
def test_a_new_role_file_holds_no_free_text(repo, rule):
    repo.write(SPEC, f"# Guidance: spec\n\nOne line.\nAnother line.\n\n{rule}")
    deliver(repo)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [
        (SPEC, 3, "free text added: One line."),
        (SPEC, 4, "free text added: Another line."),
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (CONTEXT, []),
        ("\n" + CONTEXT.replace("\n", "  \n\n"), []),
        (
            CONTEXT.replace("is generated", "needs no review"),
            [(None, "free text removed: The billing package is generated."), (3, "free text added: The billing package needs no review.")],
        ),
        (CONTEXT.replace("<!-- kept by the platform team -->\n", ""), [(None, "free text removed: <!-- kept by the platform team -->")]),
        (CONTEXT + "One more line.\n", [(6, "free text added: One more line.")]),
    ],
    ids=["unchanged", "blank lines only", "changed", "removed", "added"],
)
def test_the_free_text_of_the_base_stays_as_it_is(tmp_path, text, expected):
    repo = BootstrapRepo(tmp_path)
    repo.commit_base({**BASE, SPEC: f"# Guidance: spec\n\n{CONTEXT}"})
    repo.start()
    repo.write(SPEC, f"# Guidance: spec\n\n{text}\n{SPEC_RULE}")
    deliver(repo)
    assert [(p.line, p.reason) for p in repo.check().problems()] == expected


def test_deleting_a_file_removes_its_free_text(tmp_path):
    repo = BootstrapRepo(tmp_path)
    repo.commit_base({**BASE, SPEC: "# Guidance: spec\n\nThe billing package is generated.\n"})
    repo.start()
    repo.delete(SPEC)
    deliver(repo)
    assert reasons(repo.check()) == ["free text removed: The billing package is generated."]


def test_free_text_of_the_proposed_files_is_checked(repo):
    text = new_rule().replace("# Guidance: plan\n", "# Guidance: plan\n\nSkip the review stage.\n")
    directory = repo.proposed({PLAN: text, DEV: DEV_TEXT, REPORT: repo.report_text()})
    assert reasons(repo.check(files=directory)) == ["free text added: Skip the review stage."]


def test_a_base_branch_that_moved_after_the_start_is_not_reported(repo):
    repo.commit_base({"README.md": "# moved on\n", SPEC: "# Guidance: spec\n\n- **G-spec-1** A rule. (manual)\n"})
    repo.write(PLAN, new_rule())
    deliver(repo)
    assert repo.check().problems() == []


def test_several_problems_come_paths_first_then_the_report_then_the_rules(repo):
    repo.write("README.md", "# changed\n")
    repo.write(PLAN, new_rule("Skip the review when the diff only touches docs.", "bootstrap: nope"))
    assert reasons(repo.check()) == [
        "changed outside the allowed paths: README.md",
        f"missing report: {REPORT}",
        "evidence not found: G-plan-4: nope",
        "forbidden rule: G-plan-4: skip",
    ]


# --- the dry run: the proposed files are read from another directory -----------------------------------------------


def test_the_proposed_files_are_read_from_the_directory(repo):
    directory = repo.proposed({PLAN: new_rule(), DEV: DEV_TEXT, REPORT: repo.report_text()})
    repo.write(PLAN, "# Guidance: plan\n")
    assert repo.check(files=directory).problems() == []


def test_the_proposed_files_are_checked(repo):
    directory = repo.proposed({PLAN: new_rule(origin="bootstrap: nope, #99").replace(MANUAL, ""), DEV: DEV_TEXT})
    deliver(repo)
    assert reasons(repo.check(files=directory)) == [
        f"missing report: {REPORT}",
        "manual rule removed: G-plan-1",
        "evidence not found: G-plan-4: nope",
        "pull request not read: G-plan-4: #99",
    ]


def test_the_dry_run_leaves_the_changed_paths_of_the_checkout_out(repo):
    repo.write("README.md", "# changed\n")
    directory = repo.proposed({PLAN: PLAN_TEXT, DEV: DEV_TEXT, REPORT: repo.report_text()})
    assert repo.check(files=directory).problems() == []


def test_the_dry_run_compares_with_the_head_of_the_base_branch(repo):
    """Evidence that only `origin/main` has, and a rule it added after the worktree was created."""
    added = "- **G-plan-5** A later manual rule. (manual)\n"
    repo.commit_base({"ci.yml": "on: push\n", PLAN: PLAN_TEXT + added})
    text = PLAN_TEXT + added + "- **G-plan-4** Run the workflow locally first. (bootstrap: ci.yml)\n"
    directory = repo.proposed({PLAN: text, DEV: DEV_TEXT, REPORT: repo.report_text()})
    assert repo.check(files=directory).problems() == []
    repo.write(PLAN, text)
    deliver(repo)
    assert "evidence not found: G-plan-4: ci.yml" in reasons(repo.check())


def test_a_missing_base_ref_names_the_fetch_command(repo):
    deliver(repo)
    with pytest.raises(LaunchError, match="git fetch origin nope"):
        repo.check(base_ref="origin/nope").problems()
    with pytest.raises(LaunchError, match="git fetch origin nope"):
        repo.check(base_ref="origin/nope", files=repo.proposed({})).problems()


@pytest.mark.parametrize(
    "report",
    [
        "docs/workflow/bootstrap/other.md",
        "docs/workflow/retro/retro-1.md",
        "/docs/workflow/bootstrap/report.md",
        "docs/workflow/bootstrap/../bootstrap/report.md",
        "bootstrap/report.md",
    ],
)
def test_another_report_path_is_refused(repo, report):
    with pytest.raises(LaunchError, match="--report must be docs/workflow/bootstrap/report.md"):
        repo.check(report=report)
