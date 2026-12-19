"""Units of the project guidance layer (gated_dev.guidance): roles, file format and directory check."""

import pytest

from gated_dev.guidance.guidance_dir import GuidanceDir
from gated_dev.guidance.guidance_file import GuidanceFile
from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.guidance_roles import GuidanceRoles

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


@pytest.mark.parametrize("origin", ["(manual)", "(retro-2: PROJ-12)", "(retro-2: PROJ-12, PROJ-17)"])
def test_valid_origins(origin):
    assert problems("review", f"# Guidance: review\n\n- **G-review-1** Rule. {origin}\n") == []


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
    write(tmp_path, "design.md", "# design\n")
    write(tmp_path, "sub/plan.md", "# Guidance: plan\n")
    found = GuidanceDir(tmp_path, LABEL).problems()
    assert [(p.file.removeprefix(f"{LABEL}/"), p.reason.split(":")[0]) for p in found] == [
        ("design.md", "unknown file name"),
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
    assert [directory.usable(role) for role in GuidanceRoles.ROLES] == [False, True, False, False]
    assert not GuidanceDir(tmp_path / "missing", LABEL).usable("plan")


def test_every_agent_reads_its_own_role_file(tmp_path):
    write(tmp_path, "docs/workflow/guidance/plan.md", "# Guidance: plan\n\n- **G-plan-1** Rule. (manual)\n")
    directory = GuidanceDir(tmp_path / "docs" / "workflow" / "guidance", LABEL)
    planner = GuidanceRoles("ticket-planner")
    assert planner.file(tmp_path, "docs/workflow") == tmp_path / "docs" / "workflow" / "guidance" / "plan.md"
    assert directory.usable(planner.role)
    others = ("ticket-spec", "ticket-dev-godzilla", "ticket-dev-workhorse", "ticket-dev-pawn", "ticket-reviewer")
    assert not any(directory.usable(GuidanceRoles(agent).role) for agent in others)


def test_roles_map_agents_and_reject_unknown_ones():
    assert {agent: GuidanceRoles(agent).role for agent in GuidanceRoles.AGENTS} == {
        "ticket-spec": "spec",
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
        GuidanceRoles("ticket-designer")
