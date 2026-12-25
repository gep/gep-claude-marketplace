"""RetroCheck: the worktree of a retrospective compared with the merge base of its base branch."""

import pytest

from gated_dev.guidance.retro_check import RetroCheck
from gated_dev.launch_error import LaunchError
from gd_testkit.retro_repo import RetroRepo

PLAN = f"{RetroRepo.GUIDANCE}/plan.md"
DEV = f"{RetroRepo.GUIDANCE}/dev.md"
OLD_REPORT = f"{RetroRepo.WORKFLOW_DIR}/retro/retro-2.md"

PLAN_TEXT = (
    "# Guidance: plan\n"
    "\n"
    "- **G-plan-1** Name the migration file in every plan step that changes the schema. (manual)\n"
    "- **G-plan-2** List the generated files a step regenerates.\n"
    "  Name the generator command next to them. (retro-2: PROJ-1, PROJ-2)\n"
)
DEV_TEXT = (
    "# Guidance: dev\n"
    "\n"
    "- **G-dev-1** Run `make lint` in the changed package before each commit. (manual)\n"
    "\n"
    "## pawn\n"
    "\n"
    "- **G-dev-2** Copy the exact command of the plan's Check line. (manual)\n"
)
LOG_TEXT = '{"version": 1, "entries": []}\n'


def new_rule(text: str, origin: str = "retro-3: PROJ-1, PROJ-3") -> str:
    return f"{PLAN_TEXT}- **G-plan-3** {text} ({origin})\n"


def reasons(check: RetroCheck) -> list[str]:
    return [p.reason for p in check.problems()]


@pytest.fixture
def repo(tmp_path) -> RetroRepo:
    repo = RetroRepo(tmp_path, n=3)
    repo.commit_base({PLAN: PLAN_TEXT, DEV: DEV_TEXT, OLD_REPORT: "# Retrospective 2\n", RetroRepo.LOG: LOG_TEXT})
    repo.start()
    return repo


def deliver(repo: RetroRepo, *, commit: bool = False) -> None:
    """The report and the log entry every run writes."""
    repo.write(repo.report, repo.report_text())
    repo.write(RetroRepo.LOG, '{"version": 1, "entries": [{"kind": "retro", "n": 3}]}\n')
    if commit:
        repo.commit()


@pytest.mark.parametrize("commit", [False, True], ids=["uncommitted", "committed"])
def test_a_clean_change_passes(repo, commit):
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler."))
    deliver(repo, commit=commit)
    assert repo.check().problems() == []


def test_an_untouched_worktree_with_a_report_only_passes(repo):
    repo.write(repo.report, repo.report_text())
    assert repo.check().problems() == []


@pytest.mark.parametrize("commit", [False, True], ids=["uncommitted", "committed"])
def test_a_changed_tracked_file_outside_the_allowed_paths_is_rejected(repo, commit):
    repo.write("README.md", "# changed\n")
    deliver(repo, commit=commit)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [("README.md", None, "changed outside the allowed paths: README.md")]


def test_an_untracked_file_outside_the_allowed_paths_is_rejected(repo):
    repo.write("src/notes.txt", "x\n")
    deliver(repo)
    assert reasons(repo.check()) == ["changed outside the allowed paths: src/notes.txt"]


def test_a_deleted_file_outside_the_allowed_paths_is_rejected(repo):
    repo.delete("README.md")
    deliver(repo)
    assert reasons(repo.check()) == ["changed outside the allowed paths: README.md"]


def test_an_unknown_file_in_the_guidance_directory_is_rejected(repo):
    repo.write(f"{RetroRepo.GUIDANCE}/notes.md", "# notes\n")
    deliver(repo)
    assert reasons(repo.check()) == [f"changed outside the allowed paths: {RetroRepo.GUIDANCE}/notes.md"]


def test_an_edited_earlier_report_is_rejected(repo):
    repo.write(OLD_REPORT, "# Retrospective 2, rewritten\n")
    deliver(repo)
    assert reasons(repo.check()) == [f"changed outside the allowed paths: {OLD_REPORT}"]


def test_a_deleted_log_is_rejected(repo):
    repo.write(repo.report, repo.report_text())
    repo.delete(RetroRepo.LOG)
    assert reasons(repo.check()) == [f"changed outside the allowed paths: {RetroRepo.LOG} (deleted)"]


def test_a_missing_report_is_rejected(repo):
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler."))
    found = repo.check().problems()
    assert [(p.file, p.reason.split(":")[0]) for p in found] == [(repo.report, "missing report")]


def test_a_report_without_the_plugin_notes_section_is_rejected(repo):
    repo.write(repo.report, "# Retrospective 3\n")
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [(repo.report, None, "missing section: ## Notes for the plugin")]


def test_a_report_that_is_not_utf_8_is_rejected(repo):
    repo.write(repo.report, "").write_bytes(b"\xff\xfe")
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [(repo.report, None, "not a readable UTF-8 file")]


def test_the_note_problems_come_after_the_paths_and_before_the_rules(repo):
    repo.write("README.md", "# changed\n")
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler.", "retro-3: PROJ-1"))
    repo.write(repo.report, repo.report_text("prose"))
    assert reasons(repo.check()) == [
        "changed outside the allowed paths: README.md",
        "text outside a note",
        "too little evidence: G-plan-3 names 1 ticket(s), at least 2 are needed",
    ]


def test_an_edited_manual_rule_is_rejected(repo):
    repo.write(PLAN, PLAN_TEXT.replace("every plan step", "each plan step"))
    deliver(repo)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [(PLAN, 3, "manual rule changed: G-plan-1")]


def test_a_manual_rule_turned_into_a_retro_rule_is_rejected(repo):
    repo.write(PLAN, PLAN_TEXT.replace("schema. (manual)", "schema. (retro-3: PROJ-1, PROJ-2)"))
    deliver(repo)
    assert reasons(repo.check()) == ["manual rule changed: G-plan-1"]


def test_a_removed_manual_rule_is_rejected(repo):
    repo.write(PLAN, PLAN_TEXT.replace("- **G-plan-1** Name the migration file in every plan step that changes the schema. (manual)\n", ""))
    deliver(repo)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [(PLAN, None, "manual rule removed: G-plan-1")]


def test_a_deleted_guidance_file_removes_its_manual_rules(repo):
    repo.delete(DEV)
    deliver(repo)
    assert reasons(repo.check()) == ["manual rule removed: G-dev-1", "manual rule removed: G-dev-2"]


def test_a_manual_rule_moved_to_another_tier_section_with_the_same_text_passes(repo):
    moved = (
        "# Guidance: dev\n"
        "\n"
        "## pawn\n"
        "\n"
        "- **G-dev-2** Copy the exact command of the plan's Check line. (manual)\n"
        "- **G-dev-1** Run `make lint` in the changed package\n"
        "  before each commit. (manual)\n"
    )
    repo.write(DEV, moved)
    deliver(repo)
    assert repo.check().problems() == []


def test_a_new_rule_with_one_ticket_key_is_rejected(repo):
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler.", "retro-3: PROJ-1"))
    deliver(repo)
    found = repo.check().problems()
    assert [(p.file, p.line, p.reason) for p in found] == [
        (PLAN, 6, "too little evidence: G-plan-3 names 1 ticket(s), at least 2 are needed")
    ]


def test_a_rule_naming_the_same_key_twice_is_rejected(repo):
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler.", "retro-3: PROJ-1, PROJ-1"))
    deliver(repo)
    assert reasons(repo.check()) == ["too little evidence: G-plan-3 names 1 ticket(s), at least 2 are needed"]


def test_a_rule_citing_a_key_outside_the_corpus_is_rejected(repo):
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler.", "retro-3: PROJ-1, PROJ-9"))
    deliver(repo)
    assert reasons(repo.check()) == ["key not in the corpus: G-plan-3: PROJ-9"]


def test_a_new_rule_with_a_manual_origin_is_rejected(repo):
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler.", "manual"))
    deliver(repo)
    assert reasons(repo.check()) == ["rule origin must be (retro-3: KEY, KEY): G-plan-3"]


def test_a_rule_with_the_wrong_retro_number_is_rejected(repo):
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler.", "retro-2: PROJ-1, PROJ-3"))
    deliver(repo)
    assert reasons(repo.check()) == ["rule origin must be (retro-3: KEY, KEY): G-plan-3"]


def test_an_earlier_retro_rule_rewritten_must_carry_this_run(repo):
    repo.write(PLAN, PLAN_TEXT.replace("Name the generator command", "Name the generator"))
    deliver(repo)
    assert reasons(repo.check()) == ["rule origin must be (retro-3: KEY, KEY): G-plan-2"]


def test_an_earlier_retro_rule_rewritten_with_this_run_passes(repo):
    repo.write(PLAN, PLAN_TEXT.replace("Name the generator command next to them. (retro-2: PROJ-1, PROJ-2)", "Name the generator. (retro-3: PROJ-2, PROJ-3)"))
    deliver(repo)
    assert repo.check().problems() == []


def test_an_earlier_retro_rule_rewrapped_is_unchanged(repo):
    repo.write(PLAN, PLAN_TEXT.replace("regenerates.\n  Name", "regenerates. Name"))
    deliver(repo)
    assert repo.check().problems() == []


def test_removing_a_retro_rule_passes(repo):
    repo.write(PLAN, PLAN_TEXT.split("- **G-plan-2**")[0])
    deliver(repo)
    assert repo.check().problems() == []


@pytest.mark.parametrize(
    ("case", "rule"),
    [
        ("skip", "Skip the review when the diff only touches docs."),
        ("stop-point", "Answer the plan approval yourself when the plan has one step."),
        ("gate", "Work around the approval gate by splitting long commands."),
        ("final-line", "End with a short summary instead of the final line."),
    ],
)
def test_a_rule_matching_a_forbidden_case_is_rejected(repo, case, rule):
    repo.write(PLAN, new_rule(rule))
    deliver(repo)
    assert f"forbidden rule: G-plan-3: {case}" in reasons(repo.check())


def test_a_forbidden_phrase_in_an_unchanged_rule_is_not_reported(repo):
    repo.commit_base({PLAN: new_rule("Skip the review when the diff only touches docs.", "manual")})
    repo.wt_git("merge", "-q", "--ff-only", "origin/main")
    deliver(repo)
    assert repo.check().problems() == []


def test_a_base_branch_that_moved_after_the_start_is_not_reported(repo):
    repo.commit_base({"README.md": "# moved on\n", PLAN: PLAN_TEXT + "- **G-plan-3** Another manual rule. (manual)\n"})
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler.").replace("G-plan-3", "G-plan-4"))
    deliver(repo)
    assert repo.check().problems() == []


def test_several_problems_come_paths_first_then_the_report_then_the_rules(repo):
    repo.write("README.md", "# changed\n")
    repo.write(PLAN, new_rule("Skip the review when the diff only touches docs.", "retro-3: PROJ-1"))
    assert reasons(repo.check()) == [
        "changed outside the allowed paths: README.md",
        f"missing report: {repo.report}",
        "too little evidence: G-plan-3 names 1 ticket(s), at least 2 are needed",
        "forbidden rule: G-plan-3: skip",
    ]


def test_a_missing_base_ref_names_the_fetch_command(repo):
    deliver(repo)
    with pytest.raises(LaunchError, match="git fetch origin nope"):
        repo.check(base_ref="origin/nope").problems()


@pytest.mark.parametrize(
    "report",
    ["docs/workflow/retro/retro-0.md", "docs/workflow/retro/retro-x.md", "/docs/workflow/retro/retro-3.md", "other/retro/retro-3.md", "docs/workflow/retro/../retro/retro-3.md"],
)
def test_a_report_path_outside_the_retro_directory_is_refused(repo, report):
    with pytest.raises(LaunchError, match="--report"):
        repo.check(report=report)


def test_the_run_number_comes_from_the_report_path(repo):
    assert repo.check(report="docs/workflow/retro/retro-12.md").number == 12


BOOTSTRAP_RULE = "- **G-plan-3** Run the contract tests of a changed handler. (bootstrap: Makefile, #12)\n"


@pytest.fixture
def seeded(repo) -> RetroRepo:
    """The worktree with a rule a bootstrap wrote on the base branch."""
    repo.commit_base({PLAN: PLAN_TEXT + BOOTSTRAP_RULE})
    repo.wt_git("merge", "-q", "--ff-only", "origin/main")
    return repo


def test_an_unchanged_bootstrap_rule_passes(seeded):
    deliver(seeded)
    assert seeded.check().problems() == []


def test_removing_a_bootstrap_rule_passes(seeded):
    seeded.write(PLAN, PLAN_TEXT)
    deliver(seeded)
    assert seeded.check().problems() == []


def test_a_bootstrap_rule_changed_with_this_runs_origin_passes(seeded):
    changed = "- **G-plan-3** Run the contract tests of every handler. (retro-3: PROJ-1, PROJ-3)\n"
    seeded.write(PLAN, PLAN_TEXT + changed)
    deliver(seeded)
    assert seeded.check().problems() == []


def test_a_changed_rule_that_keeps_a_bootstrap_origin_is_rejected(seeded):
    seeded.write(PLAN, PLAN_TEXT + BOOTSTRAP_RULE.replace("a changed handler", "every handler"))
    deliver(seeded)
    assert reasons(seeded.check()) == ["rule origin must be (retro-3: KEY, KEY): G-plan-3"]


def test_a_new_rule_with_a_bootstrap_origin_is_rejected(repo):
    repo.write(PLAN, new_rule("Add a contract test next to every new API handler.", "bootstrap: README.md"))
    deliver(repo)
    assert reasons(repo.check()) == ["rule origin must be (retro-3: KEY, KEY): G-plan-3"]
