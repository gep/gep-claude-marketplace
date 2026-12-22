"""The review fence of the workflow directory: which directories are fenced, and that git reports exactly them."""

import re

import pytest

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.maint.maint_log import MaintLog
from gd_testkit import GD
from gd_testkit.git_repo import GitRepo

# The guidance files and the outputs of the maintenance sessions; `retro`, `claude-md` and `bootstrap` have no constant in the code.
FENCED = (GuidanceRoles.DIRECTORY, MaintLog.RELATIVE_PATH.split("/")[0], "retro", "claude-md", "bootstrap")
FENCE_COMMAND = re.compile(r"diff --name-only --no-renames \S+ -- ((?:<(?:workflowDir|dir)>/[a-z-]+ ?)+)")
UNFENCED_COMMAND = re.compile(r"-- <(?:workflowDir|dir)>(?![/\w])")

SKILL = (GD / "skills" / "ticket" / "SKILL.md").read_text(encoding="utf-8")
SKILL_SECTION_8 = re.search(r"^## 8\. .*?(?=^## )", SKILL, re.DOTALL | re.MULTILINE).group(0)
REVIEWER = (GD / "agents" / "ticket-reviewer.md").read_text(encoding="utf-8")
REVIEWER_TASK = REVIEWER.split("## Your task")[1]
REFERENCES = GD / "skills" / "ticket" / "references"
GUIDANCE = (REFERENCES / "guidance.md").read_text(encoding="utf-8")
README = (GD / "README.md").read_text(encoding="utf-8")
# The passages outside the fence command that have to name every fenced directory.
PASSAGES = {
    "config": re.search(r"^\| `workflowDir` \|.*$", (REFERENCES / "config.md").read_text(encoding="utf-8"), re.MULTILINE),
    "pipeline-spec": re.search(
        r"^Project guidance \(.*?(?=\n\n)",
        (REFERENCES / "pipeline-spec.md").read_text(encoding="utf-8"),
        re.DOTALL | re.MULTILINE,
    ),
    "readme section": re.search(r"^### Project guidance\n.*?(?=\n## |\n### )", README, re.DOTALL | re.MULTILINE),
    "readme history": re.search(
        r"^- \*\*Stage agents never write there\.\*\*.*?(?=\n- |\n\n)", README, re.DOTALL | re.MULTILINE
    ),
}

WORKFLOW_DIR = "docs/workflow"
BEFORE = "before\n"


@pytest.mark.parametrize(
    "text, directory", [(SKILL_SECTION_8, "<workflowDir>"), (REVIEWER_TASK, "<dir>")], ids=["skill", "reviewer"]
)
def test_fence_command_names_exactly_the_fenced_directories(text, directory):
    commands = FENCE_COMMAND.findall(text)
    assert len(commands) == 1
    assert sorted(commands[0].split()) == sorted(f"{directory}/{name}" for name in FENCED)


@pytest.mark.parametrize("text", [SKILL, REVIEWER], ids=["skill", "reviewer"])
def test_the_whole_directory_is_not_fenced_any_more(text):
    assert "every changed path under `<dir>` is a" not in text
    assert not UNFENCED_COMMAND.search(text)


def test_reviewer_reviews_other_paths_like_any_other_file():
    rules = [line for line in REVIEWER_TASK.splitlines() if line.startswith("- with `WORKFLOW_DIR=<dir>`")]
    assert len(rules) == 1
    assert "Any other changed path under `<dir>`" in rules[0]
    assert "is reviewed like any other file" in rules[0]


@pytest.mark.parametrize(
    "changes, reported",
    [
        pytest.param({f"{WORKFLOW_DIR}/dogfood-1.md": "report\n"}, [], id="report only"),
        pytest.param({f"{WORKFLOW_DIR}/retro-notes.md": "notes\n"}, [], id="name starting like a fenced directory"),
        *[
            pytest.param({path: content}, [path], id=f"{verb} in {name}")
            for name in FENCED
            for verb, path, content in (
                ("added", f"{WORKFLOW_DIR}/{name}/new.md", "new\n"),
                ("changed", f"{WORKFLOW_DIR}/{name}/dev.md", "after\n"),
                ("deleted", f"{WORKFLOW_DIR}/{name}/dev.md", None),
            )
        ],
        pytest.param(
            {f"{WORKFLOW_DIR}/guidance/dev.md": None, f"{WORKFLOW_DIR}/dev.md": BEFORE},
            [f"{WORKFLOW_DIR}/guidance/dev.md"],
            id="moved out",
        ),
        pytest.param(
            {f"{WORKFLOW_DIR}/dogfood-1.md": "report\n", f"{WORKFLOW_DIR}/guidance/dev.md": "after\n"},
            [f"{WORKFLOW_DIR}/guidance/dev.md"],
            id="report and guidance",
        ),
    ],
)
def test_fence_command_reports_only_fenced_paths(tmp_path, changes, reported):
    """`changes` maps a path to its content on the branch; None deletes it."""
    repo = GitRepo.init_repo(tmp_path / "repo")
    for name in FENCED:
        file = repo / WORKFLOW_DIR / name / "dev.md"
        file.parent.mkdir(parents=True)
        file.write_text(BEFORE)
    GitRepo.git(repo, "add", "-A")
    GitRepo.git(repo, "commit", "-q", "-m", "workflow files")
    GitRepo.git(repo, "switch", "-q", "-c", "ticket")
    for path, content in changes.items():
        if content is None:
            (repo / path).unlink()
        else:
            (repo / path).write_text(content)
    GitRepo.git(repo, "add", "-A")
    GitRepo.git(repo, "commit", "-q", "-m", "ticket work")

    pathspecs = FENCE_COMMAND.findall(SKILL_SECTION_8)[0].replace("<workflowDir>", WORKFLOW_DIR).split()
    output = GitRepo.git(repo, "diff", "--name-only", "--no-renames", "main...HEAD", "--", *pathspecs)
    assert output.splitlines() == reported


def test_guidance_reference_has_the_same_fence():
    section = re.search(r"^## Stage agents never write guidance\n.*?(?=^## )", GUIDANCE, re.DOTALL | re.MULTILINE)
    words = " ".join(section.group(0).split())
    commands = FENCE_COMMAND.findall(words)
    assert len(commands) == 1
    assert sorted(commands[0].split()) == sorted(f"<workflowDir>/{name}" for name in FENCED)
    assert not UNFENCED_COMMAND.search(words)
    assert "A report that is a ticket's deliverable" in words


@pytest.mark.parametrize("passage", sorted(PASSAGES))
def test_passage_names_every_fenced_directory(passage):
    text = PASSAGES[passage].group(0)
    for name in FENCED:
        assert f"`{name}/`" in text, name
