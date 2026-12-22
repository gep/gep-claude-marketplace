"""The review fence of the workflow directory: which paths are fenced, and that git reports exactly them."""

import re

import pytest

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.maint.maint_log import MaintLog
from gated_dev.proposals.proposals_file import ProposalsFile
from gd_testkit import GD, HISTORY
from gd_testkit.git_repo import GitRepo

# The guidance files and the outputs of the maintenance sessions; `retro`, `claude-md` and `bootstrap` have no constant in the code.
FENCED = (GuidanceRoles.DIRECTORY, MaintLog.RELATIVE_PATH.split("/")[0], "retro", "claude-md", "bootstrap")
# The one fenced file: only a retrospective writes it.
FENCED_FILE = ProposalsFile.NAME
FENCE_COMMAND = re.compile(r"diff --name-only --no-renames \S+ -- ((?:<(?:workflowDir|dir)>/[a-z-]+(?:\.json)? ?)+)")
UNFENCED_COMMAND = re.compile(r"-- <(?:workflowDir|dir)>(?![/\w])")

SKILL = (GD / "skills" / "ticket" / "SKILL.md").read_text(encoding="utf-8")
SKILL_SECTION_8 = re.search(r"^## 8\. .*?(?=^## )", SKILL, re.DOTALL | re.MULTILINE).group(0)
REVIEWER = (GD / "agents" / "ticket-reviewer.md").read_text(encoding="utf-8")
REVIEWER_TASK = REVIEWER.split("## Your task")[1]
REFERENCES = GD / "skills" / "ticket" / "references"
GUIDANCE = (REFERENCES / "guidance.md").read_text(encoding="utf-8")
README = (GD / "README.md").read_text(encoding="utf-8")
HISTORY_TEXT = HISTORY.read_text(encoding="utf-8")
# The passages outside the fence command that have to name every fenced path.
PASSAGES = {
    "config": re.search(r"^\| `workflowDir` \|.*$", (REFERENCES / "config.md").read_text(encoding="utf-8"), re.MULTILINE),
    "pipeline-spec": re.search(
        r"^Project guidance \(.*?(?=\n\n)",
        (REFERENCES / "pipeline-spec.md").read_text(encoding="utf-8"),
        re.DOTALL | re.MULTILINE,
    ),
    "readme section": re.search(r"^### Project guidance\n.*?(?=\n## |\n### )", README, re.DOTALL | re.MULTILINE),
    "readme history": re.search(
        r"^- \*\*Stage agents never write there\.\*\*.*?(?=\n- |\n\n)", HISTORY_TEXT, re.DOTALL | re.MULTILINE
    ),
    "guidance": re.search(r"^The fence covers .*?(?=\n\n)", GUIDANCE, re.DOTALL | re.MULTILINE),
    "reviewer contract": re.search(r"^- `WORKFLOW_DIR=<dir>` \(optional\).*$", REVIEWER, re.MULTILINE),
}

WORKFLOW_DIR = "docs/workflow"
PROPOSALS = f"{WORKFLOW_DIR}/{FENCED_FILE}"
BEFORE = "before\n"


@pytest.mark.parametrize(
    "text, directory", [(SKILL_SECTION_8, "<workflowDir>"), (REVIEWER_TASK, "<dir>")], ids=["skill", "reviewer"]
)
def test_fence_command_names_exactly_the_fenced_paths(text, directory):
    commands = FENCE_COMMAND.findall(text)
    assert len(commands) == 1
    assert sorted(commands[0].split()) == sorted(f"{directory}/{name}" for name in (*FENCED, FENCED_FILE))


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
    "on_base, changes, reported",
    [
        pytest.param({}, {f"{WORKFLOW_DIR}/dogfood-1.md": "report\n"}, [], id="report only"),
        pytest.param({}, {f"{WORKFLOW_DIR}/retro-notes.md": "notes\n"}, [], id="name starting like a fenced directory"),
        pytest.param({}, {f"{PROPOSALS}.md": "notes\n"}, [], id="name starting like the proposals file"),
        pytest.param({}, {f"{WORKFLOW_DIR}/old/{FENCED_FILE}": "{}\n"}, [], id="proposals file name elsewhere"),
        *[
            pytest.param({}, {path: content}, [path], id=f"{verb} in {name}")
            for name in FENCED
            for verb, path, content in (
                ("added", f"{WORKFLOW_DIR}/{name}/new.md", "new\n"),
                ("changed", f"{WORKFLOW_DIR}/{name}/dev.md", "after\n"),
                ("deleted", f"{WORKFLOW_DIR}/{name}/dev.md", None),
            )
        ],
        pytest.param({}, {PROPOSALS: "{}\n"}, [PROPOSALS], id="proposals file added"),
        pytest.param({PROPOSALS: BEFORE}, {PROPOSALS: "after\n"}, [PROPOSALS], id="proposals file changed"),
        pytest.param({PROPOSALS: BEFORE}, {PROPOSALS: None}, [PROPOSALS], id="proposals file deleted"),
        pytest.param(
            {PROPOSALS: BEFORE},
            {PROPOSALS: None, f"{WORKFLOW_DIR}/proposals.json": BEFORE},
            [PROPOSALS],
            id="proposals file renamed",
        ),
        pytest.param(
            {},
            {f"{WORKFLOW_DIR}/guidance/dev.md": None, f"{WORKFLOW_DIR}/dev.md": BEFORE},
            [f"{WORKFLOW_DIR}/guidance/dev.md"],
            id="moved out",
        ),
        pytest.param(
            {},
            {f"{WORKFLOW_DIR}/dogfood-1.md": "report\n", f"{WORKFLOW_DIR}/guidance/dev.md": "after\n"},
            [f"{WORKFLOW_DIR}/guidance/dev.md"],
            id="report and guidance",
        ),
    ],
)
def test_fence_command_reports_only_fenced_paths(tmp_path, on_base, changes, reported):
    """`on_base` adds files to the base branch; `changes` maps a path to its content on the branch, None deletes it."""
    repo = GitRepo.init_repo(tmp_path / "repo")
    for path, content in {**{f"{WORKFLOW_DIR}/{name}/dev.md": BEFORE for name in FENCED}, **on_base}.items():
        file = repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    GitRepo.git(repo, "add", "-A")
    GitRepo.git(repo, "commit", "-q", "-m", "workflow files")
    GitRepo.git(repo, "switch", "-q", "-c", "ticket")
    for path, content in changes.items():
        file = repo / path
        if content is None:
            file.unlink()
        else:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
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
    assert sorted(commands[0].split()) == sorted(f"<workflowDir>/{name}" for name in (*FENCED, FENCED_FILE))
    assert not UNFENCED_COMMAND.search(words)
    assert "A report that is a ticket's deliverable" in words


@pytest.mark.parametrize("passage", sorted(PASSAGES))
def test_passage_names_every_fenced_path(passage):
    text = PASSAGES[passage].group(0)
    for name in FENCED:
        assert f"`{name}/`" in text, name
    assert f"`{FENCED_FILE}`" in text


def test_readme_history_of_the_proposals_names_the_fence():
    part = re.search(r"^### Config proposals \(.*?(?=^### |\Z)", HISTORY_TEXT, re.DOTALL | re.MULTILINE)
    assert "review fence" in " ".join(part.group(0).split())
