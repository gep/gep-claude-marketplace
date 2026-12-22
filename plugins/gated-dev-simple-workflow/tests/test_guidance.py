"""The project guidance layer (gated_dev.guidance): roles, file format, directory check, scaffold and CLI."""

import json

import pytest

from gated_dev.guidance.guidance_cli import GuidanceCli
from gated_dev.guidance.guidance_dir import GuidanceDir
from gated_dev.guidance.guidance_file import GuidanceFile
from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.guidance_scaffold import GuidanceScaffold
from gd_testkit.git_repo import GitRepo
from gd_testkit.guidance_cli_runner import GuidanceCliRunner

LABEL = "docs/workflow/guidance"


def problems(role, text, name=None):
    return GuidanceFile(f"{LABEL}/{name or role}.md", role, text).problems()


def reasons(role, text):
    return [p.reason.split(":")[0] for p in problems(role, text)]


def test_a_valid_file_has_no_problems():
    text = "# Guidance: plan\n\nFree text.\n<!-- a comment -->\n\n- **G-plan-1** First rule. (manual)\n- **G-plan-2** Second. (retro-2: PROJ-12)\n"
    assert problems("plan", text) == []


@pytest.mark.parametrize(
    ("role", "text", "reason", "line"),
    [
        ("plan", "- **G-plan-1** Rule. (manual)\n", "missing title", 1),
        ("plan", "# Guidance: dev\n\n- **G-plan-1** Rule. (manual)\n", "missing title", 1),
        ("plan", "\n\n# Guidance: plan \n- **G-plan-1** Rule. (manual)\n", None, None),
        ("plan", "# Guidance: plan\n\n- A rule without an id. (manual)\n", "rule without id", 3),
        ("plan", "# Guidance: plan\n\n- **G-dev-1** Rule of another role. (manual)\n", "rule without id", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-0** Rule. (manual)\n", "rule without id", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** No origin.\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (retro: PROJ-12)\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (retro-2:)\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (bootstrap)\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (bootstrap:)\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (bootstrap: )\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (bootstrap: #0)\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (bootstrap: #a)\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (bootstrap: my file)\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (bootstrap: Makefile,#12)\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (bootstrap: Makefile, )\n", "rule without origin", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (manual)\n- **G-plan-1** Again. (manual)\n", "duplicate id", 4),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (manual)\n\n## godzilla\n", "unexpected heading", 5),
        ("dev", "# Guidance: dev\n\n## other\n", "unexpected heading", 3),
        ("plan", "# Guidance: plan\n\n# Guidance: plan\n", "unexpected heading", 3),
        ("plan", "# Guidance: plan\n\n- **G-plan-1** Rule. (manual)\nstray text\n", "text outside a rule", 4),
        ("dev", "# Guidance: dev\n\n## pawn\nstray text\n", "text outside a rule", 4),
        ("dev", "# Guidance: dev\n\n## pawn\n  indented without a rule\n", "text outside a rule", 4),
    ],
)
def test_one_problem_per_kind(role, text, reason, line):
    found = problems(role, text)
    if reason is None:
        assert found == []
        return
    assert [(p.file, p.line) for p in found] == [(f"{LABEL}/{role}.md", line)]
    assert found[0].reason.startswith(reason)


def test_limits_are_inclusive():
    head = "# Guidance: plan\n"
    lines = head + "".join("<!-- x -->\n" for _ in range(GuidanceFile.MAX_LINES - 1))
    assert len(lines.splitlines()) == GuidanceFile.MAX_LINES
    assert problems("plan", lines) == []
    assert [p.reason.split(" (")[0] for p in problems("plan", lines + "<!-- x -->\n")] == [f"over {GuidanceFile.MAX_LINES} lines"]
    chars = head + "x" * (GuidanceFile.MAX_CHARS - len(head))
    assert len(chars) == GuidanceFile.MAX_CHARS
    assert problems("plan", chars) == []
    assert [p.reason.split(" (")[0] for p in problems("plan", chars + "x")] == [f"over {GuidanceFile.MAX_CHARS} characters"]


def test_dev_sections_and_headings():
    ok = "# Guidance: dev\n\n- **G-dev-1** All tiers. (manual)\n\n## godzilla\n- **G-dev-2** One. (manual)\n## workhorse\n## pawn\n"
    assert problems("dev", ok) == []
    assert reasons("plan", "# Guidance: plan\n\n## godzilla\n") == ["unexpected heading"]
    assert reasons("dev", "# Guidance: dev\n\n## other\n") == ["unexpected heading"]


def test_continuation_lines_belong_to_the_rule():
    text = "# Guidance: spec\n\n- **G-spec-1** A long rule\n  that goes on\n  (retro-3: PROJ-12, PROJ-17)\n\n- **G-spec-2** Another one. (manual)\n"
    assert problems("spec", text) == []
    missing = "# Guidance: spec\n\n- **G-spec-1** A long rule\n  that goes on. (manual)\n  and more\n"
    assert reasons("spec", missing) == ["rule without origin"]


@pytest.mark.parametrize(
    "origin",
    [
        "(manual)",
        "(retro-2: PROJ-12)",
        "(retro-2: PROJ-12, PROJ-17)",
        "(bootstrap: Makefile)",
        "(bootstrap: #12)",
        "(bootstrap: src/app/, #12, .github/workflows/ci.yml)",
    ],
)
def test_valid_origins(origin):
    assert problems("review", f"# Guidance: review\n\n- **G-review-1** Rule. {origin}\n") == []


def test_the_missing_origin_problem_names_every_origin():
    (found,) = problems("plan", "# Guidance: plan\n\n- **G-plan-1** No origin.\n")
    assert found.reason == "rule without origin: end it with (manual), (retro-<n>: KEY) or (bootstrap: <path or #PR>)"


@pytest.mark.parametrize("text", ["", "\n", "  \n\t\n"])
def test_empty_files_have_no_problems_and_are_empty(text):
    file = GuidanceFile("x", "plan", text)
    assert file.empty
    assert file.problems() == []


def test_problem_json_is_one_line():
    line = GuidanceProblem("docs/workflow/guidance/plan.md", "missing title", 1).json()
    assert line == '{"file": "docs/workflow/guidance/plan.md", "line": 1, "reason": "missing title"}'
    assert GuidanceProblem("f", "r").json() == '{"file": "f", "line": null, "reason": "r"}'


def write(directory, name, text):
    (directory / name).parent.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(text, encoding="utf-8")


def test_a_valid_or_missing_directory_has_no_problems(tmp_path):
    assert GuidanceDir(tmp_path / "missing", LABEL).problems() == []
    for role in GuidanceRoles.ROLES:
        write(tmp_path, f"{role}.md", f"# Guidance: {role}\n\n- **G-{role}-1** Rule. (manual)\n")
    assert GuidanceDir(tmp_path, LABEL).problems() == []


def test_unknown_names_come_first_then_files_in_name_order(tmp_path):
    write(tmp_path, "spec.md", "# Guidance: spec\n\n- no id (manual)\n")
    write(tmp_path, "plan.md", "# Guidance: plan\n\n- no id (manual)\n")
    write(tmp_path, "notes.md", "# notes\n")
    write(tmp_path, "ideas.md", "# ideas\n")
    write(tmp_path, "sub/plan.md", "# Guidance: plan\n")
    found = GuidanceDir(tmp_path, LABEL).problems()
    assert [(p.file.removeprefix(f"{LABEL}/"), p.reason.split(":")[0]) for p in found] == [
        ("ideas.md", "unknown file name"),
        ("notes.md", "unknown file name"),
        ("sub", "unknown file name"),
        ("plan.md", "rule without id"),
        ("spec.md", "rule without id"),
    ]


def test_an_unreadable_file_is_a_problem_and_not_usable(tmp_path):
    (tmp_path / "plan.md").write_bytes(b"\xff\xfe\x00")
    directory = GuidanceDir(tmp_path, LABEL)
    assert [p.reason for p in directory.problems()] == ["unreadable file"]
    assert not directory.usable("plan")


def test_usable_needs_an_existing_non_empty_file_without_problems(tmp_path):
    write(tmp_path, "spec.md", "")
    write(tmp_path, "plan.md", "# Guidance: plan\n\n- **G-plan-1** Rule. (manual)\n")
    write(tmp_path, "dev.md", "# Guidance: dev\n\n- broken\n")
    write(tmp_path, "notes.md", "x")
    directory = GuidanceDir(tmp_path, LABEL)
    assert [directory.usable(role) for role in GuidanceRoles.ROLES] == [False, False, True, False, False]
    assert not GuidanceDir(tmp_path / "missing", LABEL).usable("plan")


def test_every_agent_reads_its_own_role_file(tmp_path):
    write(tmp_path, "docs/workflow/guidance/plan.md", "# Guidance: plan\n\n- **G-plan-1** Rule. (manual)\n")
    directory = GuidanceDir(tmp_path / "docs" / "workflow" / "guidance", LABEL)
    planner = GuidanceRoles("ticket-planner")
    assert planner.file(tmp_path, "docs/workflow") == tmp_path / "docs" / "workflow" / "guidance" / "plan.md"
    assert directory.usable(planner.role)
    others = ("ticket-spec", "ticket-designer", "ticket-dev-godzilla", "ticket-dev-workhorse", "ticket-dev-pawn", "ticket-reviewer")
    assert not any(directory.usable(GuidanceRoles(agent).role) for agent in others)


def test_roles_map_agents_and_reject_unknown_ones():
    assert {agent: GuidanceRoles(agent).role for agent in GuidanceRoles.AGENTS} == {
        "ticket-spec": "spec",
        "ticket-designer": "design",
        "ticket-planner": "plan",
        "ticket-dev-godzilla": "dev",
        "ticket-dev-workhorse": "dev",
        "ticket-dev-pawn": "dev",
        "ticket-reviewer": "review",
    }
    assert GuidanceRoles("gated-dev-simple-workflow:ticket-reviewer").role == "review"
    assert set(GuidanceRoles.AGENTS.values()) == set(GuidanceRoles.ROLES)
    assert all(GuidanceRoles(f"ticket-dev-{tier}").role == "dev" for tier in GuidanceRoles.TIERS)
    with pytest.raises(ValueError, match="unknown stage agent"):
        GuidanceRoles("ticket-unknown")


# --- scaffold and command line --------------------------------------------------------------------------------------

GUIDANCE = "docs/workflow/guidance"
SCAFFOLDED = [f"{GUIDANCE}/{role}.md" for role in GuidanceRoles.ROLES]


@pytest.fixture
def repo(tmp_path):
    return GitRepo.init_repo(tmp_path / "repo")


def guidance_dir(repo, directory=GUIDANCE):
    return repo / directory


def test_scaffold_creates_one_valid_file_per_role_and_never_overwrites(tmp_path):
    directory = tmp_path / "a" / "guidance"
    scaffold = GuidanceScaffold(directory, LABEL)
    assert scaffold.create() == [f"{LABEL}/{role}.md" for role in GuidanceRoles.ROLES]
    assert sorted(p.name for p in directory.iterdir()) == sorted(f"{role}.md" for role in GuidanceRoles.ROLES)
    assert GuidanceDir(directory, LABEL).problems() == []
    for role in GuidanceRoles.ROLES:
        text = (directory / f"{role}.md").read_text(encoding="utf-8")
        assert text.startswith(f"# Guidance: {role}\n")
        assert text.count("<!--") == 1
    (directory / "plan.md").write_text("mine\n", encoding="utf-8")
    (directory / "dev.md").unlink()
    assert scaffold.create() == [f"{LABEL}/dev.md"]
    assert (directory / "plan.md").read_text(encoding="utf-8") == "mine\n"


def test_check_without_the_directory_prints_nothing(repo):
    assert GuidanceCliRunner().run("check", "--cwd", str(repo)) == (0, [], [])


def test_check_uses_the_current_directory_by_default(repo, monkeypatch):
    monkeypatch.chdir(repo)
    assert GuidanceCliRunner().run("init")[0] == 0
    assert GuidanceCliRunner().run("check") == (0, [], [])


def test_check_accepts_a_directory_inside_the_checkout(repo):
    write(guidance_dir(repo), "plan.md", "# Guidance: plan\n\n- broken\n")
    inside = repo / "sub"
    inside.mkdir()
    code, found = GuidanceCliRunner().lines("check", "--cwd", str(inside))
    assert code == 1
    assert [p["file"] for p in found] == [f"{GUIDANCE}/plan.md"] * 2


CLI_PROBLEMS = [
    ("plan.md", "- **G-plan-1** Rule. (manual)\n", "missing title"),
    ("plan.md", "# Guidance: plan\n\n- A rule. (manual)\n", "rule without id"),
    ("plan.md", "# Guidance: plan\n\n- **G-plan-1** A rule.\n", "rule without origin"),
    ("plan.md", "# Guidance: plan\n\n- **G-plan-1** A. (manual)\n- **G-plan-1** B. (manual)\n", "duplicate id"),
    ("plan.md", "# Guidance: plan\n" + "<!-- x -->\n" * GuidanceFile.MAX_LINES, "over"),
    ("plan.md", "# Guidance: plan\n" + "x" * GuidanceFile.MAX_CHARS, "over"),
    ("notes.md", "# notes\n", "unknown file name"),
]


@pytest.mark.parametrize(("name", "text", "reason"), CLI_PROBLEMS)
def test_check_prints_one_json_line_per_problem_and_exits_1(repo, name, text, reason):
    write(guidance_dir(repo), name, text)
    code, out, _ = GuidanceCliRunner().run("check", "--cwd", str(repo))
    assert code == 1
    assert out
    found = [json.loads(line) for line in out]
    assert all(set(p) == {"file", "line", "reason"} for p in found)
    assert found[0]["file"] == f"{GUIDANCE}/{name}"
    assert found[0]["reason"].startswith(reason)


def test_check_reports_the_line_of_a_problem(repo):
    write(guidance_dir(repo), "plan.md", "# Guidance: plan\n\n- A rule. (manual)\n")
    _, found = GuidanceCliRunner().lines("check", "--cwd", str(repo))
    assert (found[0]["file"], found[0]["line"]) == (f"{GUIDANCE}/plan.md", 3)


def test_check_of_a_valid_directory_prints_nothing(repo):
    for role in GuidanceRoles.ROLES:
        write(guidance_dir(repo), f"{role}.md", f"# Guidance: {role}\n\n- **G-{role}-1** Rule. (manual)\n")
    assert GuidanceCliRunner().run("check", "--cwd", str(repo)) == (0, [], [])


def test_init_creates_one_file_per_role_and_they_pass_check(repo):
    code, created = GuidanceCliRunner().lines("init", "--cwd", str(repo))
    assert code == 0
    assert created == [{"created": name} for name in SCAFFOLDED]
    assert sorted(p.name for p in guidance_dir(repo).iterdir()) == ["design.md", "dev.md", "plan.md", "review.md", "spec.md"]
    assert GuidanceCliRunner().run("check", "--cwd", str(repo)) == (0, [], [])


def test_a_second_init_prints_nothing_and_changes_nothing(repo):
    GuidanceCliRunner().run("init", "--cwd", str(repo))
    before = {p.name: p.read_bytes() for p in guidance_dir(repo).iterdir()}
    assert GuidanceCliRunner().run("init", "--cwd", str(repo)) == (0, [], [])
    assert {p.name: p.read_bytes() for p in guidance_dir(repo).iterdir()} == before


def test_init_names_the_next_step_on_stderr(repo):
    code, out, err = GuidanceCliRunner().run("init", "--cwd", str(repo))
    assert code == 0
    assert [list(json.loads(line)) for line in out] == [["created"]] * len(GuidanceRoles.ROLES)
    assert err == [GuidanceCli.INIT_NEXT]


def test_init_that_creates_only_some_files_names_the_next_step_once(repo):
    write(guidance_dir(repo), "plan.md", "# Guidance: plan\n")
    code, out, err = GuidanceCliRunner().run("init", "--cwd", str(repo))
    assert code == 0
    assert len(out) == len(GuidanceRoles.ROLES) - 1
    assert err == [GuidanceCli.INIT_NEXT]


@pytest.mark.parametrize("words", ["base branch", "PR", "references/guidance.md"])
def test_the_next_step_of_init_says_where_the_files_go(words):
    assert words in GuidanceCli.INIT_NEXT


def test_usage_of_init_names_every_role_file():
    lines = [line for line in GuidanceCli.USAGE.splitlines() if line.strip().startswith("init ")]
    assert len(lines) == 1
    for role in GuidanceRoles.ROLES:
        assert f"{role}.md" in lines[0], role


def test_init_keeps_a_hand_written_file_and_creates_the_others(repo):
    mine = "# Guidance: plan\n\n- **G-plan-1** Mine. (manual)\n"
    write(guidance_dir(repo), "plan.md", mine)
    code, created = GuidanceCliRunner().lines("init", "--cwd", str(repo))
    assert code == 0
    assert [c["created"] for c in created] == [f"{GUIDANCE}/{role}.md" for role in ("spec", "design", "dev", "review")]
    assert (guidance_dir(repo) / "plan.md").read_bytes() == mine.encode()


def test_workflow_dir_comes_from_the_config_of_the_main_checkout(repo):
    write(repo, ".claude/gated-dev-simple-workflow/config.json", json.dumps({"workflowDir": "wf"}))
    code, created = GuidanceCliRunner().lines("init", "--cwd", str(repo))
    assert code == 0
    assert created[0] == {"created": "wf/guidance/spec.md"}
    assert not (repo / "docs").exists()
    write(repo, "wf/guidance/plan.md", "# Guidance: plan\n\n- broken\n")
    code, found = GuidanceCliRunner().lines("check", "--cwd", str(repo))
    assert code == 1
    assert {p["file"] for p in found} == {"wf/guidance/plan.md"}


def test_a_worktree_reads_its_own_files_and_the_config_of_the_main_checkout(repo, tmp_path):
    write(repo, ".claude/gated-dev-simple-workflow/config.json", json.dumps({"workflowDir": "wf"}))
    write(repo, "wf/guidance/plan.md", "# Guidance: plan\n\n- **G-plan-1** Fine. (manual)\n")
    worktree = GitRepo.add_worktree(repo, tmp_path / "wt", "feature")
    assert GuidanceCliRunner().run("check", "--cwd", str(worktree)) == (0, [], [])
    write(worktree, "wf/guidance/plan.md", "# Guidance: plan\n\n- broken\n")
    code, found = GuidanceCliRunner().lines("check", "--cwd", str(worktree))
    assert code == 1
    assert {p["file"] for p in found} == {"wf/guidance/plan.md"}
    assert GuidanceCliRunner().run("check", "--cwd", str(repo)) == (0, [], [])
    code, created = GuidanceCliRunner().lines("init", "--cwd", str(worktree))
    assert code == 0
    assert (worktree / "wf/guidance/spec.md").is_file()
    assert not (repo / "wf/guidance/spec.md").exists()
    assert [c["created"] for c in created] == [f"wf/guidance/{role}.md" for role in ("spec", "design", "dev", "review")]


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["bogus"],
        ["check", "--bogus"],
        ["check", "--cwd"],
        ["init", "--cwd", "--help-me"],
        ["check", "extra"],
    ],
)
def test_usage_errors_exit_2_with_a_usage_outcome(argv):
    code, out, err = GuidanceCliRunner().run(*argv)
    assert code == 2
    assert [json.loads(line)["outcome"] for line in out] == ["usage"]
    assert "Usage: guidance.py " in "\n".join(err)


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_exits_0_and_prints_the_usage(flag):
    code, out, _ = GuidanceCliRunner().run(flag)
    assert code == 0
    assert "\n".join(out) == GuidanceCli.USAGE
    assert out[0].startswith("Usage: guidance.py ")


@pytest.mark.parametrize("value", ['"/abs"', '"../x"', '""', "3", '".claude/gated-dev-simple-workflow/wf"', '"docs/tickets"'])
def test_an_invalid_workflow_dir_is_an_error_outcome(repo, value):
    write(repo, ".claude/gated-dev-simple-workflow/config.json", f'{{"workflowDir": {value}}}')
    for command in ("check", "init"):
        code, found = GuidanceCliRunner().lines(command, "--cwd", str(repo))
        assert code == 2
        assert [(p["outcome"], "workflowDir" in p["message"]) for p in found] == [("error", True)]


def test_outside_a_git_repository_is_an_error_outcome(tmp_path):
    code, found = GuidanceCliRunner().lines("check", "--cwd", str(tmp_path))
    assert code == 2
    assert [p["outcome"] for p in found] == ["error"]
