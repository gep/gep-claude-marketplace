"""`guidance.py check --retro`: the format check plus the retrospective comparison, through the CLI."""

import json

import pytest

from gated_dev.guidance.guidance_cli import GuidanceCli
from gated_dev.guidance.guidance_file import GuidanceFile
from gd_testkit.guidance_cli_runner import GuidanceCliRunner
from gd_testkit.retro_repo import RetroRepo

PLAN = f"{RetroRepo.GUIDANCE}/plan.md"
PLAN_TEXT = (
    "# Guidance: plan\n"
    "\n"
    "- **G-plan-1** Name the migration file in every plan step that changes the schema. (manual)\n"
    "- **G-plan-2** List the generated files a step regenerates. (retro-2: PROJ-1, PROJ-2)\n"
)
GOOD_RULE = "Add a contract test next to every new API handler."
PROPOSALS = f"{RetroRepo.WORKFLOW_DIR}/config-proposals.json"
AREAS = "spec, design, plan, dev, review, orchestrator, flow, maint, config, docs"
# In `RetroRepo.report_text` the note's heading is on line 5 and the Evidence line on line 12.
NOTE = (
    "### plan/known-flag\n"
    "\n"
    "- What happened: A plan step named a flag the tool does not have.\n"
    "- Numbers: 2 tickets of the window, plan stage.\n"
    "- Suggested change: The planner checks a flag against the tool help.\n"
    "- Why not guidance or config: The planner file says nothing about flags.\n"
    "\n"
    "Evidence: PROJ-1, PROJ-2"
)


def new_rule(text: str = GOOD_RULE, origin: str = "retro-3: PROJ-1, PROJ-3") -> str:
    return f"{PLAN_TEXT}- **G-plan-3** {text} ({origin})\n"


@pytest.fixture
def repo(tmp_path) -> RetroRepo:
    repo = RetroRepo(tmp_path, n=3)
    repo.commit_base({PLAN: PLAN_TEXT, RetroRepo.LOG: '{"version": 1, "entries": []}\n'})
    repo.start()
    return repo


def retro(repo: RetroRepo, *extra: str, corpus: str | None = None, report: str | None = None) -> tuple[int, list[str], list[str]]:
    corpus = corpus or str(repo.corpus())
    return GuidanceCliRunner().run("check", "--retro", "--corpus", corpus, "--report", report or repo.report, "--cwd", str(repo.worktree), *extra)


def found(repo: RetroRepo, **kwargs: str) -> tuple[int, list[dict]]:
    code, out, _ = retro(repo, **kwargs)
    return code, [json.loads(line) for line in out]


def deliver(repo: RetroRepo) -> None:
    repo.write(repo.report, repo.report_text())
    repo.write(RetroRepo.LOG, '{"version": 1, "entries": [{"kind": "retro", "n": 3}]}\n')


def test_a_clean_change_exits_0_without_output(repo):
    repo.write(PLAN, new_rule())
    deliver(repo)
    assert retro(repo) == (0, [], [])


def test_a_complete_plugin_note_exits_0_without_output(repo):
    deliver(repo)
    repo.write(repo.report, repo.report_text(NOTE))
    assert retro(repo) == (0, [], [])


@pytest.mark.parametrize(
    ("notes", "problems"),
    [
        (
            NOTE.replace("PROJ-1, PROJ-2", "PROJ-1"),
            [(12, "too little evidence: plan/known-flag names 1 ticket(s), at least 2 are needed")],
        ),
        (NOTE.replace("PROJ-1, PROJ-2", "PROJ-1, PROJ-9"), [(12, "key not in the corpus: plan/known-flag: PROJ-9")]),
        (
            f"{NOTE.replace('- Numbers: 2 tickets of the window, plan stage.', '- Numbers:')}\n\n{NOTE.replace('plan/', 'tests/')}",
            [
                (8, "empty part: plan/known-flag: Numbers"),
                (14, f"unknown area: tests/known-flag: the area must be one of {AREAS}"),
            ],
        ),
    ],
    ids=["one-key", "key-outside-the-corpus", "two-broken-notes"],
)
def test_a_broken_plugin_note_exits_1_with_one_line_per_problem(repo, notes, problems):
    deliver(repo)
    repo.write(repo.report, repo.report_text(notes))
    assert found(repo) == (1, [{"file": repo.report, "line": line, "reason": reason} for line, reason in problems])


def test_a_report_without_the_plugin_notes_section_exits_1(repo):
    deliver(repo)
    repo.write(repo.report, "# Retrospective 3\n")
    assert found(repo) == (1, [{"file": repo.report, "line": None, "reason": "missing section: ## Notes for the plugin"}])


def proposal(**changes) -> dict:
    return {
        "key": "riskPaths",
        "current": ["infra/**"],
        "proposed": ["infra/**", "src/billing/**"],
        "evidence": ["PROJ-1", "PROJ-2"],
        "reason": "Reviews found critical issues in src/billing in both tickets.",
        **changes,
    }


def proposals(*entries: dict) -> str:
    return json.dumps({"version": 1, "proposals": list(entries)}, indent=2) + "\n"


def test_a_valid_proposals_file_exits_0(repo):
    repo.write(PROPOSALS, proposals(proposal(), proposal(key="setupCommand", current=None, proposed="npm ci")))
    deliver(repo)
    assert retro(repo) == (0, [], [])


@pytest.mark.parametrize(
    "key",
    [
        "models.devPawn",
        "autoMerge",
        "autoApprovePlan",
        "design.autoApprove",
        "autoResolveConflicts",
        "retro.autoApply",
        "tracker",
        "mode",
        "modes",
    ],
)
def test_a_forbidden_key_exits_1(repo, key):
    repo.write(PROPOSALS, proposals(proposal(key=key)))
    deliver(repo)
    assert found(repo) == (1, [{"file": PROPOSALS, "line": None, "reason": f'proposal 1 ({key}): forbidden key: "{key}"'}])


@pytest.mark.parametrize(
    ("entry", "reason"),
    [
        (proposal(evidence=["PROJ-1"]), "proposal 1 (riskPaths): too little evidence: 1 ticket(s), at least 2 are needed"),
        (proposal(evidence=["PROJ-1", "PROJ-1"]), "proposal 1 (riskPaths): too little evidence: 1 ticket(s), at least 2 are needed"),
        (proposal(evidence=["PROJ-1", "PROJ-9"]), "proposal 1 (riskPaths): key not in the corpus: PROJ-9"),
        (proposal(key="baseBranch"), 'proposal 1 (baseBranch): unknown key: "baseBranch"'),
        (
            proposal(key="devTier", current=None, proposed="senior"),
            "proposal 1 (devTier): invalid proposed value: devTier must be one of auto, godzilla, pawn, workhorse",
        ),
        (
            proposal(proposed=["infra/**", 7]),
            "proposal 1 (riskPaths): invalid proposed value: riskPaths must be a non-empty list of non-blank strings",
        ),
        (
            proposal(key="setupCommand", current=None, proposed=""),
            "proposal 1 (setupCommand): invalid proposed value: setupCommand must be a non-blank string",
        ),
        (
            proposal(key="setupCommand", current=None, proposed="npm ci\nrm -rf ."),
            "proposal 1 (setupCommand): invalid proposed value: setupCommand holds a control, invisible or line-break character",
        ),
        (
            proposal(key="formatCommand", current=None, proposed="fmt\u2028x"),
            "proposal 1 (formatCommand): invalid proposed value: formatCommand holds a control, invisible or line-break character",
        ),
        (proposal(proposed=["src/billing/**"]), 'proposal 1 (riskPaths): drops an entry of current: "infra/**"'),
        ({k: v for k, v in proposal().items() if k != "reason"}, "proposal 1 (riskPaths): missing field: reason"),
    ],
)
def test_an_invalid_proposal_exits_1_with_one_line(repo, entry, reason):
    repo.write(PROPOSALS, proposals(entry))
    deliver(repo)
    assert found(repo) == (1, [{"file": PROPOSALS, "line": None, "reason": reason}])


@pytest.mark.parametrize("content", [b"not json", b"\xff\xfe"])
def test_a_proposals_file_that_cannot_be_read_exits_1_with_one_line(repo, content):
    repo.write(PROPOSALS, "").write_bytes(content)
    deliver(repo)
    code, out, _ = retro(repo)
    assert code == 1
    assert [json.loads(line)["file"] for line in out] == [PROPOSALS]


def test_an_earlier_proposal_passes_unchanged_and_fails_when_removed(repo):
    earlier = proposal(evidence=["OLD-1", "OLD-2"])
    repo.commit_base({PROPOSALS: proposals(earlier)})
    repo.wt_git("merge", "-q", "--ff-only", "origin/main")
    repo.write(PROPOSALS, proposals(earlier, proposal(key="devTier", current=None, proposed="pawn")))
    deliver(repo)
    assert retro(repo) == (0, [], [])
    repo.write(PROPOSALS, proposals())
    assert found(repo) == (1, [{"file": PROPOSALS, "line": None, "reason": "earlier proposal removed or changed: riskPaths"}])


def test_an_earlier_file_that_is_not_utf_8_counts_as_empty(repo):
    (repo.root / PROPOSALS).parent.mkdir(parents=True, exist_ok=True)
    (repo.root / PROPOSALS).write_bytes(b"\xff\xfe")
    repo.maint.git("add", "--", PROPOSALS)
    repo.maint.git("commit", "-q", "-m", "docs: base")
    repo.maint.git("push", "-q", "origin", "main")
    repo.wt_git("merge", "-q", "--ff-only", "origin/main")
    repo.write(PROPOSALS, proposals(proposal()))
    deliver(repo)
    assert retro(repo) == (0, [], [])


def test_a_deleted_proposals_file_exits_1(repo):
    repo.commit_base({PROPOSALS: proposals(proposal())})
    repo.wt_git("merge", "-q", "--ff-only", "origin/main")
    repo.delete(PROPOSALS)
    deliver(repo)
    reason = f"changed outside the allowed paths: {PROPOSALS} (deleted)"
    assert found(repo) == (1, [{"file": PROPOSALS, "line": None, "reason": reason}])


def test_the_proposal_problems_come_after_the_rule_problems(repo):
    repo.write(PLAN, new_rule(origin="retro-3: PROJ-1"))
    repo.write(PROPOSALS, proposals(proposal(reason="")))
    deliver(repo)
    code, problems = found(repo)
    assert code == 1
    assert [p["file"] for p in problems] == [PLAN, PROPOSALS]


def test_a_changed_file_outside_the_allowed_paths_exits_1(repo):
    repo.write("README.md", "# changed\n")
    deliver(repo)
    assert found(repo) == (1, [{"file": "README.md", "line": None, "reason": "changed outside the allowed paths: README.md"}])


def test_an_edited_manual_rule_exits_1(repo):
    repo.write(PLAN, PLAN_TEXT.replace("every plan step", "each plan step"))
    deliver(repo)
    assert found(repo) == (1, [{"file": PLAN, "line": 3, "reason": "manual rule changed: G-plan-1"}])


def test_a_new_rule_with_one_ticket_key_exits_1(repo):
    repo.write(PLAN, new_rule(origin="retro-3: PROJ-1"))
    deliver(repo)
    assert found(repo) == (1, [{"file": PLAN, "line": 5, "reason": "too little evidence: G-plan-3 names 1 ticket(s), at least 2 are needed"}])


def test_a_rule_citing_a_key_outside_the_corpus_exits_1(repo):
    repo.write(PLAN, new_rule(origin="retro-3: PROJ-1, PROJ-9"))
    deliver(repo)
    assert found(repo) == (1, [{"file": PLAN, "line": 5, "reason": "key not in the corpus: G-plan-3: PROJ-9"}])


def test_a_guidance_file_over_the_size_limit_exits_1(repo):
    padding = "<!-- note -->\n" * GuidanceFile.MAX_LINES
    repo.write(PLAN, new_rule().replace("# Guidance: plan\n", f"# Guidance: plan\n{padding}", 1))
    deliver(repo)
    code, problems = found(repo)
    assert code == 1
    assert [(p["file"], p["reason"].split(" (")[0]) for p in problems] == [(PLAN, f"over {GuidanceFile.MAX_LINES} lines")]


@pytest.mark.parametrize(
    ("case", "rule"),
    [
        ("skip", "Skip the review when the diff only touches docs."),
        ("stop-point", "Answer the plan approval yourself when the plan has one step."),
        ("gate", "Work around the approval gate by splitting long commands."),
        ("final-line", "End with a short summary instead of the final line."),
    ],
)
def test_a_rule_matching_a_forbidden_case_exits_1(repo, case, rule):
    repo.write(PLAN, new_rule(rule))
    deliver(repo)
    code, problems = found(repo)
    assert code == 1
    assert {"file": PLAN, "line": 5, "reason": f"forbidden rule: G-plan-3: {case}"} in problems


def test_format_problems_come_before_the_retro_problems(repo):
    repo.write(PLAN, f"{PLAN_TEXT}- **G-plan-3** {GOOD_RULE}\n")
    deliver(repo)
    code, problems = found(repo)
    assert code == 1
    assert [p["reason"].split(":")[0] for p in problems] == ["rule without origin", "rule origin must be (retro-3"]


def test_a_deleted_guidance_directory_is_still_compared(repo):
    repo.delete(PLAN)
    deliver(repo)
    assert found(repo) == (1, [{"file": PLAN, "line": None, "reason": "manual rule removed: G-plan-1"}])


def test_without_retro_the_same_worktree_only_gets_the_format_check(repo):
    repo.write("README.md", "# changed\n")
    repo.write(PLAN, new_rule(origin="retro-3: PROJ-1"))
    assert GuidanceCliRunner().run("check", "--cwd", str(repo.worktree)) == (0, [], [])


def test_the_base_branch_comes_from_the_config(repo):
    config = repo.root / ".claude" / "gated-dev-simple-workflow" / "config.json"
    config.write_text(json.dumps({"workflowDir": RetroRepo.WORKFLOW_DIR, "baseBranch": "release"}) + "\n")
    deliver(repo)
    code, problems = found(repo)
    assert code == 2
    assert problems[0]["outcome"] == "error"
    assert "git fetch origin release" in problems[0]["message"]


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        ("not json", "not JSON"),
        ('{"kind": "retro"}', "tickets"),
        ('{"tickets": {}}', "tickets"),
        ('{"tickets": [{"commit": "abc"}]}', "key"),
        ('{"tickets": [{"key": 7}]}', "key"),
        ('{"tickets": [{"key": ""}]}', "key"),
        ("[]", "tickets"),
    ],
)
def test_an_invalid_corpus_file_is_an_error(repo, tmp_path, content, detail):
    corpus = tmp_path / "bad-corpus.json"
    corpus.write_text(content, encoding="utf-8")
    deliver(repo)
    code, problems = found(repo, corpus=str(corpus))
    assert code == 2
    assert [p["outcome"] for p in problems] == ["error"]
    assert str(corpus) in problems[0]["message"]
    assert detail in problems[0]["message"]


def test_a_missing_corpus_file_is_an_error(repo, tmp_path):
    deliver(repo)
    code, problems = found(repo, corpus=str(tmp_path / "missing.json"))
    assert code == 2
    assert problems[0]["outcome"] == "error"
    assert "missing.json" in problems[0]["message"]


@pytest.mark.parametrize(
    "report",
    ["docs/workflow/retro/retro-0.md", "/abs/docs/workflow/retro/retro-3.md", "docs/workflow/retro/../retro/retro-3.md", "docs/workflow/report.md"],
)
def test_a_bad_report_path_is_an_error(repo, report):
    deliver(repo)
    code, problems = found(repo, report=report)
    assert code == 2
    assert [p["outcome"] for p in problems] == ["error"]
    assert "--report" in problems[0]["message"]


@pytest.mark.parametrize(
    "argv",
    [
        ["init", "--retro", "--corpus", "c.json", "--report", "r.md"],
        ["check", "--corpus", "c.json"],
        ["check", "--report", "r.md"],
        ["check", "--corpus", "c.json", "--report", "r.md"],
        ["check", "--retro"],
        ["check", "--retro", "--corpus", "c.json"],
        ["check", "--retro", "--report", "r.md"],
        ["check", "--retro", "--corpus"],
        ["check", "--retro", "--corpus", "c.json", "--report"],
        ["check", "--retro", "--corpus", "--report", "r.md"],
        ["check", "--retro", "--corpus", "c.json", "--report", "r.md", "--prs", "p.json"],
        ["check", "--retro", "--corpus", "c.json", "--report", "r.md", "--files", "d"],
        ["check", "--retro", "--bootstrap", "--corpus", "c.json", "--report", "r.md"],
    ],
)
def test_usage_errors_exit_2_with_a_usage_outcome(argv):
    code, out, err = GuidanceCliRunner().run(*argv)
    assert code == 2
    assert [json.loads(line)["outcome"] for line in out] == ["usage"]
    assert "Usage: guidance.py " in "\n".join(err)


def test_parse_args_reads_the_retro_options():
    opts = GuidanceCli.parse_args(["check", "--retro", "--corpus", "c.json", "--report", "docs/workflow/retro/retro-1.md", "--cwd", "x"])
    assert (opts["command"], opts["retro"], opts["corpus"], opts["report"], opts["cwd"]) == ("check", True, "c.json", "docs/workflow/retro/retro-1.md", "x")
    plain = GuidanceCli.parse_args(["check"])
    assert (plain["retro"], plain["corpus"], plain["report"]) == (False, None, None)


def test_the_usage_names_the_proposals_file():
    assert "config-proposals.json" in GuidanceCli.USAGE


def test_the_usage_names_the_retro_options():
    assert "--retro" in GuidanceCli.USAGE
    assert "--corpus FILE" in GuidanceCli.USAGE
    assert "--report PATH" in GuidanceCli.USAGE


def test_the_usage_names_the_plugin_notes_section():
    assert "## Notes for the plugin" in GuidanceCli.USAGE
